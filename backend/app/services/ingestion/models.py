from datetime import datetime
from typing import Any, Literal, Optional, Union

from pydantic import BaseModel, Field, field_validator


class RawJobRecord(BaseModel):
    """Standardized raw job payload returned by any JobSourceAdapter."""

    external_id: Optional[str] = None
    title: str = Field(..., min_length=1)
    company: str = Field(..., min_length=1)
    location: Optional[str] = None
    description: Optional[str] = None
    url: Optional[str] = None
    employment_type: Optional[str] = None
    remote_type: Optional[str] = None
    experience_requirement: Optional[str] = None
    salary_min: Optional[Union[int, float, str]] = None
    salary_max: Optional[Union[int, float, str]] = None
    currency: Optional[str] = None
    posted_at: Optional[Union[datetime, str]] = None
    expires_at: Optional[Union[datetime, str]] = None
    metadata: dict[str, Any] = Field(default_factory=dict)

    @field_validator("title", "company")
    @classmethod
    def require_non_empty(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty")
        return cleaned


class RecordIngestionError(BaseModel):
    """Details for an individual record failure during ingestion."""

    index: int
    external_id: Optional[str] = None
    error: str


class IngestionResult(BaseModel):
    """Structured summary of a source ingestion run."""

    source_id: str
    status: Literal["completed", "partial", "failed"]
    total_fetched: int = 0
    processed_count: int = 0
    created_count: int = 0
    duplicate_count: int = 0
    skipped_count: int = 0
    failed_count: int = 0
    duration_ms: int = 0
    source_error: Optional[str] = None
    record_errors: list[RecordIngestionError] = Field(default_factory=list)
