"""
LangGraph workflow definition per C.2.
Nodes, edges, and checkpointer setup.
Import paths verified against installed LangGraph version (V7).
"""

import logging
import os
from app.workflow.state import WorkflowState

logger = logging.getLogger(__name__)


def build_graph():
    """Build and compile the LangGraph StateGraph."""
    from langgraph.graph import StateGraph, END
    from app.workflow.nodes.ingest_documents import ingest_documents
    from app.workflow.nodes.extract_requirements import extract_requirements
    from app.workflow.nodes.clarify import clarify
    from app.workflow.nodes.explore_app import explore_app
    from app.workflow.nodes.design_tests import design_tests
    from app.workflow.nodes.review_tests import review_tests
    from app.workflow.nodes.generate_scripts import generate_scripts
    from app.workflow.nodes.verify_scripts import verify_scripts
    from app.workflow.nodes.execute_run import execute_run
    from app.workflow.nodes.triage_node import triage_node
    from app.workflow.nodes.report_node import report_node

    builder = StateGraph(WorkflowState)

    # Add all nodes
    builder.add_node("ingest_documents", ingest_documents)
    builder.add_node("extract_requirements", extract_requirements)
    builder.add_node("clarify", clarify)
    builder.add_node("explore_app", explore_app)
    builder.add_node("design_tests", design_tests)
    builder.add_node("review_tests", review_tests)
    builder.add_node("generate_scripts", generate_scripts)
    builder.add_node("verify_scripts", verify_scripts)
    builder.add_node("execute_run", execute_run)
    builder.add_node("triage", triage_node)
    builder.add_node("report", report_node)

    # Set entry point
    builder.set_entry_point("ingest_documents")

    # Add edges
    builder.add_edge("ingest_documents", "extract_requirements")
    builder.add_edge("extract_requirements", "clarify")
    builder.add_edge("clarify", "explore_app")
    builder.add_edge("explore_app", "design_tests")
    builder.add_edge("design_tests", "review_tests")
    builder.add_edge("review_tests", "generate_scripts")
    builder.add_edge("generate_scripts", "verify_scripts")
    builder.add_edge("verify_scripts", "execute_run")
    builder.add_edge("execute_run", "triage")
    builder.add_edge("triage", "report")
    builder.add_edge("report", END)

    # Checkpointer
    checkpointer = _get_checkpointer()
    return builder.compile(checkpointer=checkpointer, interrupt_before=["clarify", "review_tests"])


def _get_checkpointer():
    """Get the SQLite checkpointer. Import path verified against installed version (V7)."""
    from app.config import get_settings
    settings = get_settings()
    os.makedirs(os.path.dirname(settings.checkpoint_db_path) if os.path.dirname(settings.checkpoint_db_path) else ".", exist_ok=True)

    # Try the langgraph-checkpoint-sqlite package first (newer), fallback to built-in
    try:
        from langgraph.checkpoint.sqlite import SqliteSaver
        conn = __import__("sqlite3").connect(settings.checkpoint_db_path, check_same_thread=False)
        return SqliteSaver(conn)
    except ImportError:
        pass

    try:
        from langgraph_checkpoint_sqlite import SqliteSaver
        conn = __import__("sqlite3").connect(settings.checkpoint_db_path, check_same_thread=False)
        return SqliteSaver(conn)
    except ImportError:
        logger.warning("No SQLite checkpointer available; using MemorySaver (no persistence)")
        from langgraph.checkpoint.memory import MemorySaver
        return MemorySaver()


def run_workflow(project_id: int, start_node: str = "ingest_documents") -> None:
    """Run the workflow for a project, starting from the given node."""
    graph = build_graph()
    thread_id = f"project-{project_id}"
    config = {"configurable": {"thread_id": thread_id}}

    initial_state = WorkflowState(
        project_id=project_id,
        run_id=None,
        stage=start_node,
        error=None,
    )

    for event in graph.stream(initial_state, config=config):
        logger.debug("Workflow event: %s", event)


def resume_workflow(project_id: int) -> None:
    """Resume an interrupted workflow from its checkpoint."""
    graph = build_graph()
    thread_id = f"project-{project_id}"
    config = {"configurable": {"thread_id": thread_id}}

    from langgraph.types import Command
    for event in graph.stream(Command(resume=None), config=config):
        logger.debug("Resume event: %s", event)
