"""
LangGraph workflow state per Section C.2.
Nodes read/write data through the database, not through large state payloads.
"""

from typing import TypedDict


class WorkflowState(TypedDict):
    project_id: int
    run_id: int | None
    stage: str
    error: str | None
