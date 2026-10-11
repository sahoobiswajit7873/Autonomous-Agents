"""
Node: design_tests — draft test cases with LLM, validate citations in code per R10.

One LLM call per requirement (avoids max_tokens truncation).
Uses retrieve_chunks() per requirement for semantically relevant context (R10.1).
"""

import json
import logging
import re
from pathlib import Path
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def _normalise_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def design_tests(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import Requirement, Chunk, AppPage, TestCase, Project
    from app.llm.client import LLMClient
    from app.llm.schemas import DesignResult
    from app.ingest.indexer import retrieve_chunks

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            return {**state, "stage": "design_tests", "error": "Project not found"}

        project.status = "DESIGNING"
        project.stage = "design_tests"
        db.commit()

        requirements = db.query(Requirement).filter(
            Requirement.project_id == project_id,
            Requirement.status == "ACTIVE",
        ).all()

        if not requirements:
            return {**state, "stage": "design_tests", "error": "No active requirements found."}

        # Build chunk_map from SQLite for citation validation
        all_chunks = db.query(Chunk).filter(Chunk.project_id == project_id).all()
        chunk_map = {c.id: c.text for c in all_chunks}

        # doc_type_map: chunk_id → real BRS/SRS/HLD/LLD/OTHER type.
        # chunks.source_type is always "DOCUMENT" — the real type is on the Document row.
        # Used only in the ChromaDB-miss fallback path; the ChromaDB path already carries
        # the correct doc_type in its metadata.
        from app.db.models import Document
        docs_for_project = db.query(Document).filter(Document.project_id == project_id).all()
        doc_type_by_doc_id = {d.id: d.doc_type for d in docs_for_project}
        chunk_doc_type_map = {
            c.id: doc_type_by_doc_id.get(c.document_id, "DOCUMENT")
            for c in all_chunks
        }

        pages = db.query(AppPage).filter(AppPage.project_id == project_id).all()
        pages_data = [
            {"url": p.url, "title": p.title, "snapshot": p.snapshot[:2000]}
            for p in pages
        ]

        prompt_path = Path(__file__).parent.parent.parent / "prompts" / "design_tests.md"
        system = prompt_path.read_text()

        valid_req_keys = {r.req_key for r in requirements}
        req_id_map = {r.req_key: r.id for r in requirements}
        tc_counter = db.query(TestCase).filter(TestCase.project_id == project_id).count() + 1

        client = LLMClient(db=db)

        # One LLM call per requirement with semantically retrieved chunks (R10.1)
        for req in requirements:
            # R10.1: semantic search + always include the directly cited chunks
            cited_ids = json.loads(req.source_chunk_ids)
            retrieved = retrieve_chunks(
                project_id,
                query=f"{req.title} {req.text}",
                n_results=8,
                include_ids=cited_ids,   # cited chunks appear first
            )

            if retrieved:
                relevant_chunks = [
                    {
                        "id": c["chunk_id"],
                        "doc_type": c["doc_type"],
                        "section": c["section"],
                        "text": c["text"],
                    }
                    for c in retrieved
                ]
            else:
                # Fallback: use only the cited chunks from SQLite.
                # Use chunk_doc_type_map — NOT c.source_type — for the real doc type.
                relevant_chunks = [
                    {
                        "id": cid,
                        "doc_type": chunk_doc_type_map.get(cid, "DOCUMENT"),
                        "section": "",
                        "text": chunk_map[cid],
                    }
                    for cid in cited_ids
                    if cid in chunk_map
                ]

            req_data = {
                "req_key": req.req_key,
                "title": req.title,
                "text": req.text,
                "source_chunk_ids": json.loads(req.source_chunk_ids),
                "source_quote": req.source_quote,
            }

            user = (
                f"<<<DATA_START>>>\n"
                f"Requirement: {json.dumps(req_data, ensure_ascii=False)}\n"
                f"Source chunks: {json.dumps(relevant_chunks, ensure_ascii=False)}\n"
                f"Pages: {json.dumps(pages_data, ensure_ascii=False)}\n"
                f"<<<DATA_END>>>"
            )

            try:
                result: DesignResult = client.call(
                    task="design_tests",
                    system=system,
                    user=user,
                    schema=DesignResult,
                    project_id=project_id,
                )
            except Exception as exc:
                logger.warning(
                    "design_tests LLM call failed for req %s: %s — skipping",
                    req.req_key, exc,
                )
                continue

            # Code-side citation validation per R10.2
            for tc in result.test_cases:
                if tc.req_key not in valid_req_keys:
                    logger.warning(
                        "Rejected test case '%s': unknown req_key %s", tc.title, tc.req_key
                    )
                    continue

                valid_expected = []
                for item in tc.expected:
                    chunk_text = chunk_map.get(item.source_chunk_id, "")
                    if not chunk_text:
                        logger.warning(
                            "Rejected expected item: chunk_id %s not found", item.source_chunk_id
                        )
                        continue
                    norm_quote = _normalise_whitespace(item.source_quote)
                    norm_chunk = _normalise_whitespace(chunk_text)
                    if norm_quote not in norm_chunk:
                        logger.warning(
                            "Rejected expected item: source_quote not in chunk %s",
                            item.source_chunk_id,
                        )
                        continue
                    valid_expected.append(item)

                if not valid_expected:
                    logger.warning("Skipping test case '%s': no valid expected items", tc.title)
                    continue

                tc_key = f"TC-{tc_counter:03d}"
                tc_counter += 1

                db.add(TestCase(
                    project_id=project_id,
                    tc_key=tc_key,
                    req_key=tc.req_key,
                    req_id=req_id_map.get(tc.req_key),
                    title=tc.title,
                    type=tc.type,
                    priority=tc.priority,
                    preconditions=json.dumps(tc.preconditions),
                    steps=json.dumps(tc.steps),
                    expected=json.dumps([e.model_dump() for e in valid_expected]),
                    data=json.dumps(tc.data) if tc.data else None,
                    status="DRAFT",
                ))

        db.commit()
        logger.info("Designed test cases for project %d", project_id)
        return {**state, "stage": "design_tests", "error": None}
    finally:
        db.close()
