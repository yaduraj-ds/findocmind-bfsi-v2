from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class Role(StrEnum):
    CUSTOMER_SUPPORT = "customer_support"
    UNDERWRITER_ANALYST = "underwriter_analyst"
    COMPLIANCE_AUDITOR = "compliance_auditor"
    ADMIN = "admin"


class AccessLevel(StrEnum):
    PUBLIC = "public"
    INTERNAL = "internal"
    RESTRICTED = "restricted"
    CONFIDENTIAL = "confidential"


class UserContext(BaseModel):
    user_id: int
    email: str
    full_name: str
    role: Role
    is_active: bool = True


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    password: str = Field(min_length=4, max_length=128)


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserContext


class UserCreateRequest(BaseModel):
    email: str = Field(min_length=3, max_length=255)
    full_name: str = Field(min_length=2, max_length=120)
    password: str = Field(min_length=6, max_length=128)
    role: Role = Role.CUSTOMER_SUPPORT


class UserRoleUpdateRequest(BaseModel):
    role: Role
    is_active: bool = True


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    email: str
    full_name: str
    role: Role
    is_active: bool
    created_at: datetime


class DocumentACL(BaseModel):
    doc_type: str = "Policy"
    department: str = "compliance"
    access_level: AccessLevel = AccessLevel.INTERNAL
    allowed_roles: list[str] = Field(default_factory=list)


class Chunk(BaseModel):
    chunk_id: str
    text: str
    doc_name: str
    page_num: int
    chunk_index: int
    token_count: int
    doc_type: str
    department: str
    access_level: AccessLevel
    allowed_roles: list[str]


class SourceCitation(BaseModel):
    chunk_id: str
    doc_name: str
    page_num: int
    score: float
    access_level: str
    department: str
    doc_type: str
    excerpt: str


class IngestResult(BaseModel):
    doc_id: int
    doc_name: str
    page_count: int
    chunk_count: int
    total_tokens: int
    access_level: AccessLevel
    department: str
    doc_type: str
    status: str = "indexed"


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    doc_name: str
    doc_type: str
    department: str
    access_level: AccessLevel
    allowed_roles: list[str]
    status: str
    page_count: int
    chunk_count: int
    uploaded_by: str
    created_at: datetime


class DocumentACLUpdateRequest(BaseModel):
    access_level: AccessLevel
    department: str | None = None
    doc_type: str | None = None


class ChatRequest(BaseModel):
    question: str = Field(min_length=2, max_length=2000)
    top_k: int = Field(default=5, ge=1, le=15)
    doc_type: str | None = None
    department: str | None = None
    doc_name: str | None = None


class ChatResponse(BaseModel):
    answer: str
    sources: list[SourceCitation]
    latency_ms: float
    cache_hit: bool = False
    model: str

class IngestionJobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    job_id: str
    doc_name: str
    access_level: str
    department: str
    doc_type: str
    status: str
    chunk_count: int
    error_message: str
    uploaded_by: str
    created_at: datetime
    updated_at: datetime


class AuditLogResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    user_email: str
    user_role: str
    action: str
    status: str
    details: str
    created_at: datetime


class EvalSample(BaseModel):
    question: str = Field(min_length=3, max_length=1000)
    ground_truth: str = Field(min_length=2, max_length=2000)


class EvaluationRequest(BaseModel):
    samples: list[EvalSample] = Field(default_factory=list)
    top_k: int = Field(default=5, ge=1, le=10)


class EvaluationRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    run_by: str
    dataset_size: int
    faithfulness: float
    answer_relevancy: float
    context_precision: float
    context_recall: float
    avg_latency_ms: float
    details_json: str
    created_at: datetime