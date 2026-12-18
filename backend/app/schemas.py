from datetime import datetime
from typing import Literal
from pydantic import BaseModel, Field


class RepositoryCreate(BaseModel):
    url: str
    branch: str | None = None
    display_name: str | None = Field(default=None, max_length=200)


class SyncRequest(BaseModel):
    ref: str | None = None


class ChatTurn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(min_length=1, max_length=4000)


class QuestionRequest(BaseModel):
    commit_sha: str | None = None
    question: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=12)
    history: list[ChatTurn] = Field(default_factory=list, max_length=10)


class ImpactRequest(BaseModel):
    commit_sha: str | None = None
    target_path: str = Field(min_length=1, max_length=1000)
    depth: int = Field(default=2, ge=1, le=4)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)


class EvidenceOut(BaseModel):
    path: str
    line_start: int
    line_end: int
    commit_sha: str
    github_url: str | None = None
    score: float
    symbol_name: str | None = None
    repository_id: str | None = None
    tenant_id: str | None = None


class AnswerOut(BaseModel):
    answer: str
    grounded: bool
    evidence: list[EvidenceOut]
    warnings: list[str] = []


class CodeEditRequest(BaseModel):
    path: str = Field(min_length=1, max_length=1000)
    commit_sha: str = Field(min_length=7, max_length=64)
    line_start: int = Field(ge=1)
    line_end: int = Field(ge=1)
    instruction: str = Field(default="", max_length=2000)
    replacement: str | None = Field(default=None, max_length=40000)


from .source_range import SourceRange


class EvidenceNoteUpdate(BaseModel):
    note: str = Field(min_length=1, max_length=4000)


class EvidenceNoteCreate(SourceRange):
    commit_sha: str = Field(min_length=7, max_length=64)
    note: str = Field(default="", max_length=4000)


class AITaskRequest(BaseModel):
    task: Literal["onboarding_guide", "security_explain", "flow_explain", "impact_explain"]
    target_path: str | None = Field(default=None, max_length=1000)
    line_start: int | None = Field(default=None, ge=1)
    line_end: int | None = Field(default=None, ge=1)
    finding_title: str | None = Field(default=None, max_length=500)
    finding_kind: str | None = Field(default=None, max_length=100)
    route: str | None = Field(default=None, max_length=500)
    lang: str = Field(default="vi", max_length=10)
    commit_sha: str | None = Field(default=None, max_length=64)
