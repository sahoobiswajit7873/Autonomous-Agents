"""
Node: ingest_documents — parse documents, chunk, index per R6.
"""

import logging
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def ingest_documents(state: WorkflowState) -> WorkflowState:
    """Parse, chunk, and index all UPLOADED documents for the project."""
    from app.db.session import SessionLocal
    from app.db.models import Document, Project
    from app.ingest.parsers import parse_document
    from app.ingest.chunker import chunk_document
    from app.ingest.indexer import index_document

    project_id = state["project_id"]
    db = SessionLocal()
    try:
        project = db.get(Project, project_id)
        if not project:
            return {**state, "stage": "ingest_documents", "error": "Project not found"}

        project.status = "INGESTING"
        project.stage = "ingest_documents"
        db.commit()

        docs = db.query(Document).filter(Document.project_id == project_id).all()
        any_failed = False

        for doc in docs:
            if doc.status == "PARSED":
                continue
            try:
                sections = parse_document(doc.stored_path)
                all_chunks = chunk_document(sections, doc.id)

                index_document(db, project_id, doc.id, doc.doc_type, all_chunks)
                doc.status = "PARSED"
                doc.error = None
                db.commit()
                logger.info("Parsed doc %d (%s)", doc.id, doc.filename)
            except Exception as exc:
                logger.exception("Failed to parse doc %d", doc.id)
                doc.status = "FAILED"
                doc.error = str(exc)
                db.commit()
                any_failed = True

        return {**state, "stage": "ingest_documents", "error": None}
    finally:
        db.close()
