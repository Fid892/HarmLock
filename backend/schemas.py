import re
from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

UserRoleLiteral = Literal["normal", "creator"]
ReportStatusLiteral = Literal["Draft", "Generated"]
SeverityLiteral = Literal["Neither", "Low", "Moderate", "Severe"]


class RegisterRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "full_name": "Nadia Karim",
                "email": "nadia@example.com",
                "password": "Password123",
                "role": "normal",
            }
        }
    )

    full_name: str = Field(..., min_length=2, max_length=120, description="User's full name")
    email: EmailStr = Field(..., description="Unique email address")
    password: str = Field(
        ...,
        min_length=8,
        max_length=128,
        description="At least 8 chars with uppercase, lowercase, and a number",
    )
    role: UserRoleLiteral = Field("normal", description="Account role: 'normal' or 'creator'")

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if len(cleaned) < 2:
            raise ValueError("Full name must be at least 2 characters long.")
        return cleaned

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()

    @field_validator("password")
    @classmethod
    def validate_password_strength(cls, value: str) -> str:
        if not re.search(r"[A-Z]", value):
            raise ValueError("Password must include at least one uppercase letter.")
        if not re.search(r"[a-z]", value):
            raise ValueError("Password must include at least one lowercase letter.")
        if not re.search(r"\d", value):
            raise ValueError("Password must include at least one number.")
        return value


class LoginRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "email": "nadia@example.com",
                "password": "Password123",
                "remember_me": False,
            }
        }
    )

    email: EmailStr
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class ForgotPasswordRequest(BaseModel):
    email: EmailStr

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: EmailStr) -> str:
        return str(value).strip().lower()


class UserResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    email: str
    role: UserRoleLiteral
    roleTitle: str
    organization: str
    avatarInitials: str
    created_at: datetime


class AuthResponse(BaseModel):
    user: UserResponse
    message: str


class MessageResponse(BaseModel):
    message: str


class ForgotPasswordResponse(BaseModel):
    email_configured: bool
    message: str


def _validate_http_url(value: str) -> str:
    cleaned = value.strip()
    if not cleaned:
        raise ValueError("Video URL must not be empty.")
    if len(cleaned) > 2048:
        raise ValueError("Video URL must be at most 2048 characters long.")
    parsed = urlparse(cleaned)
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("Video URL must be a valid http:// or https:// URL.")
    return cleaned


class IncidentCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=255)
    description: str | None = Field(default=None, max_length=5000)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Incident title must not be empty.")
        return cleaned

    @field_validator("description")
    @classmethod
    def normalize_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class IncidentResponse(BaseModel):
    id: int
    title: str
    description: str | None
    status: str
    created_at: datetime
    evidence_count: int = 0


class EvidenceCreate(BaseModel):
    incident_id: int = Field(..., gt=0)
    comment_id: str | None = Field(default=None, max_length=255)
    comment_text: str = Field(..., min_length=1, max_length=10000)
    author_handle: str | None = Field(default=None, max_length=255)
    video_url: str = Field(..., min_length=1, max_length=2048)
    is_demo: bool = False
    video_id: str | None = Field(default=None, max_length=64)
    video_title: str | None = Field(default=None, max_length=500)
    channel_id: str | None = Field(default=None, max_length=128)
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)
    author_name: str | None = Field(default=None, max_length=255)
    comment_url: str | None = Field(default=None, max_length=2048)
    comment_published_at: str | None = Field(default=None, max_length=100)
    ml_severity: SeverityLiteral | None = None
    ml_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    classification: str | None = Field(default=None, max_length=255)
    explanation: str | None = Field(default=None, max_length=5000)
    moderation_state: str | None = Field(default=None, max_length=100)
    action_timestamp: str | None = Field(default=None, max_length=100)
    screenshot_url: str | None = Field(default=None, max_length=2048)
    source_metadata: dict | None = None

    @field_validator("comment_id", "author_handle")
    @classmethod
    def normalize_optional_identifier(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None

    @field_validator("comment_text")
    @classmethod
    def validate_comment_text(cls, value: str) -> str:
        # Preserve exact original comment text bytes for SHA-256 hashing; only reject blank input.
        if not value or not value.strip():
            raise ValueError("Comment text must not be empty.")
        return value

    @field_validator("video_url")
    @classmethod
    def validate_video_url(cls, value: str) -> str:
        return _validate_http_url(value)

    @field_validator("comment_url", "screenshot_url")
    @classmethod
    def validate_optional_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_http_url(value)


class DetectedCommentEvidenceInput(BaseModel):
    comment_id: str = Field(..., min_length=1, max_length=255)
    comment_text: str = Field(..., min_length=1, max_length=10000)
    author_name: str | None = Field(default=None, max_length=255)
    author_handle: str | None = Field(default=None, max_length=255)
    comment_url: str | None = Field(default=None, max_length=2048)
    published_at: str | None = Field(default=None, max_length=100)
    ml_severity: SeverityLiteral | None = None
    ml_confidence: float | None = Field(default=None, ge=0.0, le=1.0)
    classification: str | None = Field(default=None, max_length=255)
    explanation: str | None = Field(default=None, max_length=5000)
    is_demo: bool = False

    @field_validator("comment_id")
    @classmethod
    def validate_comment_id(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Comment ID must not be empty.")
        return cleaned

    @field_validator("comment_text")
    @classmethod
    def validate_comment_text(cls, value: str) -> str:
        # Preserve exact original comment text bytes for SHA-256 hashing.
        if not value or not value.strip():
            raise ValueError("Comment text must not be empty.")
        return value

    @field_validator("comment_url")
    @classmethod
    def validate_comment_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_http_url(value)


class CollectVideoEvidenceRequest(BaseModel):
    incident_id: int | None = Field(default=None, gt=0)
    incident_title: str | None = Field(default=None, max_length=255)
    incident_description: str | None = Field(default=None, max_length=5000)
    video_id: str = Field(..., min_length=1, max_length=64)
    video_title: str = Field(..., min_length=1, max_length=500)
    channel_id: str | None = Field(default=None, max_length=128)
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)
    video_url: str = Field(..., min_length=1, max_length=2048)
    comments: list[DetectedCommentEvidenceInput] = Field(..., min_length=1, max_length=1000)
    include_benign: bool = False
    selected_comment_ids: list[str] | None = None

    @field_validator("video_id", "video_title")
    @classmethod
    def validate_non_blank(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Video ID and title must not be empty.")
        return cleaned

    @field_validator("video_url")
    @classmethod
    def validate_video_url(cls, value: str) -> str:
        return _validate_http_url(value)


class EvidenceResponse(BaseModel):
    id: int
    incident_id: int
    video_id: str | None = None
    video_title: str | None = None
    channel_id: str | None = None
    channel_name: str | None = None
    video_published_at: str | None = None
    comment_id: str | None
    comment_text: str
    author_name: str | None = None
    author_handle: str | None
    video_url: str
    comment_url: str | None = None
    comment_published_at: str | None = None
    ml_severity: str | None = None
    ml_confidence: float | None = None
    classification: str | None = None
    explanation: str | None = None
    moderation_state: str | None = None
    action_timestamp: str | None = None
    screenshot_url: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    captured_at: datetime
    sha256_hash: str
    is_demo: bool


class CollectVideoEvidenceResponse(BaseModel):
    incident: IncidentResponse
    saved_count: int
    skipped_duplicates: int
    skipped_benign: int
    skipped_unclassified: int
    saved_evidence: list[EvidenceResponse]
    all_incident_evidence: list[EvidenceResponse]


class ReportCreate(BaseModel):
    incident_id: int = Field(..., gt=0)
    title: str = Field(..., min_length=1, max_length=255)
    summary: str = Field(default="", max_length=10000)
    remarks: str = Field(default="", max_length=10000)
    status: ReportStatusLiteral = "Generated"
    evidence_ids: list[int] | None = None
    video_id: str | None = Field(default=None, max_length=64)
    video_title: str | None = Field(default=None, max_length=500)
    video_url: str | None = Field(default=None, max_length=2048)
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)
    owner_role: str | None = Field(default=None, max_length=50)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Report title must not be empty.")
        return cleaned

    @field_validator("video_url")
    @classmethod
    def validate_report_video_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_http_url(value)

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is not None:
            for item in value:
                if item <= 0:
                    raise ValueError("Evidence IDs must be positive integers.")
        return value


class ReportUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=255)
    summary: str | None = Field(default=None, max_length=10000)
    remarks: str | None = Field(default=None, max_length=10000)
    status: ReportStatusLiteral | None = None
    evidence_ids: list[int] | None = None
    video_id: str | None = Field(default=None, max_length=64)
    video_title: str | None = Field(default=None, max_length=500)
    video_url: str | None = Field(default=None, max_length=2048)
    channel_name: str | None = Field(default=None, max_length=255)
    video_published_at: str | None = Field(default=None, max_length=100)

    @field_validator("title")
    @classmethod
    def validate_title(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Report title must not be empty.")
        return cleaned

    @field_validator("video_url")
    @classmethod
    def validate_update_video_url(cls, value: str | None) -> str | None:
        if value is None or not value.strip():
            return None
        return _validate_http_url(value)

    @field_validator("evidence_ids")
    @classmethod
    def validate_evidence_ids(cls, value: list[int] | None) -> list[int] | None:
        if value is not None:
            for item in value:
                if item <= 0:
                    raise ValueError("Evidence IDs must be positive integers.")
        return value


class ReportSummaryResponse(BaseModel):
    report_id: int
    report_number: str
    incident_id: int
    incident_title: str
    title: str
    summary: str
    remarks: str
    status: str
    evidence_count: int
    video_id: str | None = None
    video_title: str | None = None
    channel_name: str | None = None
    video_url: str | None = None
    video_published_at: str | None = None
    highest_severity: str | None = None
    severity_counts: dict[str, int] = Field(default_factory=dict)
    owner_role: str | None = None
    missing_fields: list[str] = Field(default_factory=list)
    pdf_export_status: str | None = None
    created_at: datetime
    updated_at: datetime
    generated_at: datetime | None = None


class ReportDetailResponse(ReportSummaryResponse):
    incident_description: str | None = None
    evidence: list[EvidenceResponse]


class AlertResponse(BaseModel):
    id: int
    incident_id: int | None = None
    video_id: str | None = None
    title: str
    description: str
    category: str
    severity: str
    target_route: str
    is_read: bool
    created_at: datetime


class AlertUpdateRequest(BaseModel):
    is_read: bool
