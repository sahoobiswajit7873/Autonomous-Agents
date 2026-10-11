"""
SQLAlchemy models — must match the schema in Section C.3 of the spec exactly.
"""

from datetime import datetime, timezone
from sqlalchemy import (
    Integer, String, Text, Boolean, ForeignKey,
    UniqueConstraint, Index, event
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def _utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


class Base(DeclarativeBase):
    pass


class User(Base):
    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String, unique=True, nullable=False)
    password_hash: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    projects: Mapped[list["Project"]] = relationship(back_populates="user")


class Project(Base):
    __tablename__ = "projects"
    __table_args__ = (Index("ix_projects_user_id", "user_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    user_id: Mapped[int] = mapped_column(Integer, ForeignKey("users.id"), nullable=False)
    name: Mapped[str] = mapped_column(String, nullable=False)
    base_url: Mapped[str] = mapped_column(String, nullable=False)
    # status: CREATED|INGESTING|AWAITING_CLARIFICATION|EXPLORING|DESIGNING|
    #         AWAITING_TEST_REVIEW|GENERATING|VERIFYING|RUNNING|COMPLETED|FAILED
    status: Mapped[str] = mapped_column(String, nullable=False, default="CREATED")
    stage: Mapped[str | None] = mapped_column(String, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    user: Mapped["User"] = relationship(back_populates="projects")
    documents: Mapped[list["Document"]] = relationship(back_populates="project")
    credentials: Mapped["ProjectCredentials | None"] = relationship(
        back_populates="project", uselist=False
    )
    jobs: Mapped[list["Job"]] = relationship(back_populates="project")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="project")
    requirements: Mapped[list["Requirement"]] = relationship(back_populates="project")
    clarifications: Mapped[list["Clarification"]] = relationship(back_populates="project")
    app_pages: Mapped[list["AppPage"]] = relationship(back_populates="project")
    test_cases: Mapped[list["TestCase"]] = relationship(back_populates="project")
    runs: Mapped[list["Run"]] = relationship(back_populates="project")


class ProjectCredentials(Base):
    __tablename__ = "project_credentials"

    project_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("projects.id"), primary_key=True
    )
    username_enc: Mapped[bytes | None] = mapped_column(nullable=True)
    password_enc: Mapped[bytes | None] = mapped_column(nullable=True)

    project: Mapped["Project"] = relationship(back_populates="credentials")


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (Index("ix_documents_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    filename: Mapped[str] = mapped_column(String, nullable=False)
    stored_path: Mapped[str] = mapped_column(String, nullable=False)
    # doc_type: BRS|SRS|HLD|LLD|OTHER
    doc_type: Mapped[str] = mapped_column(String, nullable=False)
    # status: UPLOADED|PARSED|FAILED
    status: Mapped[str] = mapped_column(String, nullable=False, default="UPLOADED")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="documents")
    chunks: Mapped[list["Chunk"]] = relationship(back_populates="document")


class Chunk(Base):
    __tablename__ = "chunks"
    __table_args__ = (Index("ix_chunks_project_id", "project_id"),)

    # format: d<doc_id>-c<ordinal>
    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    document_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("documents.id"), nullable=True)
    # source_type: DOCUMENT|USER_ANSWER
    source_type: Mapped[str] = mapped_column(String, nullable=False)
    section: Mapped[str | None] = mapped_column(String, nullable=True)
    ordinal: Mapped[int] = mapped_column(Integer, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="chunks")
    document: Mapped["Document | None"] = relationship(back_populates="chunks")


class Requirement(Base):
    __tablename__ = "requirements"
    __table_args__ = (Index("ix_requirements_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    req_key: Mapped[str] = mapped_column(String, nullable=False)  # REQ-001
    title: Mapped[str] = mapped_column(String, nullable=False)
    text: Mapped[str] = mapped_column(Text, nullable=False)
    source_chunk_ids: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list
    source_quote: Mapped[str] = mapped_column(Text, nullable=False)
    # status: ACTIVE|SUPERSEDED
    status: Mapped[str] = mapped_column(String, nullable=False, default="ACTIVE")

    project: Mapped["Project"] = relationship(back_populates="requirements")
    test_cases: Mapped[list["TestCase"]] = relationship(back_populates="requirement")


class Clarification(Base):
    __tablename__ = "clarifications"
    __table_args__ = (Index("ix_clarifications_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    req_key: Mapped[str | None] = mapped_column(String, nullable=True)
    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="clarifications")


class AppPage(Base):
    __tablename__ = "app_pages"
    __table_args__ = (Index("ix_app_pages_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    url: Mapped[str] = mapped_column(String, nullable=False)
    title: Mapped[str | None] = mapped_column(String, nullable=True)
    depth: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snapshot: Mapped[str] = mapped_column(Text, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="app_pages")


class TestCase(Base):
    __tablename__ = "test_cases"
    __table_args__ = (Index("ix_test_cases_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    tc_key: Mapped[str] = mapped_column(String, nullable=False)  # TC-001
    req_key: Mapped[str] = mapped_column(String, nullable=False)
    req_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("requirements.id"), nullable=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)  # positive|negative|boundary|state
    priority: Mapped[str] = mapped_column(String, nullable=False)  # P1|P2|P3
    preconditions: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list
    steps: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list
    expected: Mapped[str] = mapped_column(Text, nullable=False)  # JSON list of ExpectedItem
    data: Mapped[str | None] = mapped_column(Text, nullable=True)  # JSON dict
    # status: DRAFT|APPROVED|REJECTED
    status: Mapped[str] = mapped_column(String, nullable=False, default="DRAFT")

    project: Mapped["Project"] = relationship(back_populates="test_cases")
    requirement: Mapped["Requirement | None"] = relationship(back_populates="test_cases")
    scripts: Mapped[list["Script"]] = relationship(back_populates="test_case")


class Script(Base):
    __tablename__ = "scripts"
    __table_args__ = (Index("ix_scripts_test_case_id", "test_case_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    test_case_id: Mapped[int] = mapped_column(Integer, ForeignKey("test_cases.id"), nullable=False)
    path: Mapped[str | None] = mapped_column(String, nullable=True)
    actions_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    # gate_status: PENDING|PASSED|FAILED_STABILITY|BLOCKED|REJECTED_LINT
    gate_status: Mapped[str] = mapped_column(String, nullable=False, default="PENDING")
    block_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    test_case: Mapped["TestCase"] = relationship(back_populates="scripts")
    run_results: Mapped[list["RunResult"]] = relationship(back_populates="script")


class Run(Base):
    __tablename__ = "runs"
    __table_args__ = (Index("ix_runs_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    kind: Mapped[str] = mapped_column(String, nullable=False)  # VERIFY|EXECUTE
    status: Mapped[str] = mapped_column(String, nullable=False, default="PENDING")
    started_at: Mapped[str | None] = mapped_column(String, nullable=True)
    finished_at: Mapped[str | None] = mapped_column(String, nullable=True)

    project: Mapped["Project"] = relationship(back_populates="runs")
    results: Mapped[list["RunResult"]] = relationship(back_populates="run")


class RunResult(Base):
    __tablename__ = "run_results"
    __table_args__ = (Index("ix_run_results_run_id", "run_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    run_id: Mapped[int] = mapped_column(Integer, ForeignKey("runs.id"), nullable=False)
    script_id: Mapped[int] = mapped_column(Integer, ForeignKey("scripts.id"), nullable=False)
    # outcome: PASSED|FAILED|ERROR|SKIPPED
    outcome: Mapped[str] = mapped_column(String, nullable=False)
    duration_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    error: Mapped[str | None] = mapped_column(Text, nullable=True)
    trace_path: Mapped[str | None] = mapped_column(String, nullable=True)
    screenshot_path: Mapped[str | None] = mapped_column(String, nullable=True)
    # classification: FLAKY|ENV_ISSUE|TEST_DRIFT|PRODUCT_BUG_CANDIDATE|UNKNOWN
    classification: Mapped[str | None] = mapped_column(String, nullable=True)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by_user: Mapped[int] = mapped_column(Integer, nullable=False, default=0)

    run: Mapped["Run"] = relationship(back_populates="results")
    script: Mapped["Script"] = relationship(back_populates="run_results")


class Job(Base):
    __tablename__ = "jobs"
    __table_args__ = (
        Index("ix_jobs_project_id", "project_id"),
        Index("ix_jobs_status", "status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(Integer, ForeignKey("projects.id"), nullable=False)
    type: Mapped[str] = mapped_column(String, nullable=False)
    # status: QUEUED|RUNNING|AWAITING_INPUT|DONE|FAILED
    status: Mapped[str] = mapped_column(String, nullable=False, default="QUEUED")
    stage: Mapped[str | None] = mapped_column(String, nullable=True)
    message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)
    updated_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)

    project: Mapped["Project"] = relationship(back_populates="jobs")


class LLMCache(Base):
    __tablename__ = "llm_cache"

    key: Mapped[str] = mapped_column(String, primary_key=True)
    response: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)


class LLMCall(Base):
    __tablename__ = "llm_calls"
    __table_args__ = (Index("ix_llm_calls_project_id", "project_id"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int | None] = mapped_column(Integer, ForeignKey("projects.id"), nullable=True)
    task: Mapped[str] = mapped_column(String, nullable=False)
    model: Mapped[str] = mapped_column(String, nullable=False)
    tokens_in: Mapped[int | None] = mapped_column(Integer, nullable=True)
    tokens_out: Mapped[int | None] = mapped_column(Integer, nullable=True)
    cached: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    valid: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[str] = mapped_column(String, nullable=False, default=_utcnow)
