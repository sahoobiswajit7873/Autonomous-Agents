"""
Node: extract_requirements — LLM extraction with code-side citation validation per R7, R8.

Uses retrieve_chunks() for semantic search (R7.1: "sending retrieved chunks to the LLM").
Falls back to all chunks only when ChromaDB returns nothing (e.g. first run before index).
"""

import json
import logging
import re
from app.workflow.state import WorkflowState
from app.llm.schemas import ClarificationQ

logger = logging.getLogger(__name__)


def _normalise_whitespace(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip()


def _quote_exists_in_chunk(quote: str, chunk_text: str) -> bool:
    """Return True if quote (whitespace-normalised) is a substring of chunk_text."""
    return _normalise_whitespace(quote) in _normalise_whitespace(chunk_text)


def extract_requirements(state: WorkflowState) -> WorkflowState:
    from app.db.session import SessionLocal
    from app.db.models import Chunk, Requirement, Clarification, Project
    from app.llm.client import LLMClient
    from app.llm.schemas import ExtractionResult
    from app.ingest.indexer import retrieve_chunks
    from pathlib import Path

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            return {**state, "stage": "extract_requirements", "error": "Project not found"}

        project.stage = "extract_requirements"
        db.commit()

        # Build chunk_map from SQLite (used for citation validation)
        all_chunks = db.query(Chunk).filter(Chunk.project_id == project_id).all()
        if not all_chunks:
            return {**state, "stage": "extract_requirements",
                    "error": "No chunks found — ingestion may have failed."}

        chunk_map = {c.id: c.text for c in all_chunks}

        # Build doc_type_map: chunk_id → real doc_type (BRS/SRS/HLD/LLD/OTHER).
        # chunks.source_type is always "DOCUMENT" — the actual doc_type is on the
        # Document row. We need this for the SQLite fallback path below.
        from app.db.models import Document
        docs_for_project = db.query(Document).filter(Document.project_id == project_id).all()
        doc_type_by_doc_id = {d.id: d.doc_type for d in docs_for_project}
        chunk_doc_type_map = {
            c.id: doc_type_by_doc_id.get(c.document_id, "DOCUMENT")
            for c in all_chunks
        }

        # R7.1: "sending retrieved chunks to the LLM" — semantic search.
        # Also force-include all chunks so extraction sees the full document corpus.
        retrieved = retrieve_chunks(
            project_id,
            query="functional requirement system shall user must",
            n_results=min(50, len(all_chunks)),
            include_ids=list(chunk_map.keys()),   # always include all chunks for extraction
        )
        if retrieved:
            chunks_data = [
                {
                    "id": c["chunk_id"],
                    "doc_type": c["doc_type"] or "DOCUMENT",
                    "section": c["section"] or "",
                    "text": c["text"],
                }
                for c in retrieved
            ]
            logger.info(
                "extract_requirements: using %d retrieved chunks (of %d total) for project %d",
                len(chunks_data), len(all_chunks), project_id,
            )
        else:
            # Fallback: send all SQLite chunks when ChromaDB has nothing yet.
            # Use doc_type_by_doc_id for the real BRS/SRS/HLD/LLD type — NOT c.source_type
            # which is always "DOCUMENT".
            logger.warning(
                "extract_requirements: ChromaDB returned 0 results; falling back to all %d chunks",
                len(all_chunks),
            )
            chunks_data = [
                {
                    "id": c.id,
                    "doc_type": chunk_doc_type_map.get(c.id, "DOCUMENT"),
                    "section": c.section or "",
                    "text": c.text,
                }
                for c in all_chunks
            ]

        # Load prompt
        prompt_path = Path(__file__).parent.parent.parent / "prompts" / "extract_requirements.md"
        system = prompt_path.read_text()
        user = f"<<<DATA_START>>>\n{json.dumps(chunks_data, ensure_ascii=False)}\n<<<DATA_END>>>"

        client = LLMClient(db=db)
        result: ExtractionResult = client.call(
            task="extract_requirements",
            system=system,
            user=user,
            schema=ExtractionResult,
            project_id=project_id,
        )

        # Code-side citation validation per R7.2
        valid_requirements = []
        for req in result.requirements:
            # Verify source_quote exists (whitespace-normalised) in at least one cited chunk
            quote_valid = False
            for chunk_id in req.source_chunk_ids:
                chunk_text = chunk_map.get(chunk_id, "")
                if chunk_text and _quote_exists_in_chunk(req.source_quote, chunk_text):
                    quote_valid = True
                    break

            if not quote_valid:
                logger.warning(
                    "Rejected requirement '%s': source_quote not found in cited chunks.", req.title
                )
                # Add as clarification instead of silently dropping
                result.clarifications.append(ClarificationQ(
                    req_title=req.title,
                    question=(
                        f"Could not verify source citation for requirement '{req.title}'. "
                        "Please confirm the exact wording in your documents."
                    ),
                ))
                continue

            valid_requirements.append(req)

        # Store requirements — skip keys already stored (idempotent re-run)
        existing_keys = {
            r.req_key
            for r in db.query(Requirement).filter(Requirement.project_id == project_id).all()
        }
        req_counter = len(existing_keys) + 1

        for req in valid_requirements:
            req_key = f"REQ-{req_counter:03d}"
            while req_key in existing_keys:
                req_counter += 1
                req_key = f"REQ-{req_counter:03d}"
            existing_keys.add(req_key)
            req_counter += 1

            db.add(Requirement(
                project_id=project_id,
                req_key=req_key,
                title=req.title,
                text=req.text,
                source_chunk_ids=json.dumps(req.source_chunk_ids),
                source_quote=req.source_quote,
                status="ACTIVE",
            ))

        # Store clarification questions
        for q in result.clarifications:
            db.add(Clarification(
                project_id=project_id,
                req_key=None,
                question=q.question,
                answer=None,
            ))

        db.commit()
        logger.info(
            "Extracted %d requirements, %d clarifications for project %d",
            len(valid_requirements), len(result.clarifications), project_id,
        )
        return {**state, "stage": "extract_requirements", "error": None}
    finally:
        db.close()
