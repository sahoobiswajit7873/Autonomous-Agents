"""
Pydantic schemas for LLM input/output validation — Section C.6.
All post-parse validation is done in code, not by the LLM.
"""

from typing import Literal
from pydantic import BaseModel


class ExtractedRequirement(BaseModel):
    title: str
    text: str
    source_chunk_ids: list[str]
    source_quote: str


class ClarificationQ(BaseModel):
    req_title: str | None = None
    question: str


class ExtractionResult(BaseModel):
    requirements: list[ExtractedRequirement]
    clarifications: list[ClarificationQ]


class ExpectedItem(BaseModel):
    kind: Literal["expect_text", "expect_visible", "expect_url"]
    text: str | None = None
    target_description: str | None = None
    source_chunk_id: str
    source_quote: str


class TestCaseDraft(BaseModel):
    req_key: str
    title: str
    type: Literal["positive", "negative", "boundary", "state"]
    priority: Literal["P1", "P2", "P3"]
    preconditions: list[str]
    steps: list[str]
    expected: list[ExpectedItem]
    data: dict[str, str] | None = None


class DesignResult(BaseModel):
    test_cases: list[TestCaseDraft]


class Target(BaseModel):
    role: str
    name: str


class Action(BaseModel):
    op: Literal[
        "goto", "click", "fill", "select", "press",
        "expect_visible", "expect_text", "expect_url"
    ]
    target: Target | None = None
    value: str | None = None
    url: str | None = None
    pattern: str | None = None
    key: str | None = None


class TriageExplanation(BaseModel):
    explanation: str
