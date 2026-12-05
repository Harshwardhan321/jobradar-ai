from datetime import datetime
from typing import Literal, Optional
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

WorkArrangement = Literal["remote", "hybrid", "onsite", "unknown"]
EmploymentType = Literal[
    "full-time", "part-time", "contract", "internship", "other", "unknown"
]
JobStatus = Literal["active", "expired", "archived"]
JobSortOption = Literal[
    "newest",
    "oldest",
    "recently_updated",
    "title_asc",
    "company_asc",
]


def _validate_http_url(value: Optional[str]) -> Optional[str]:
    if value is None:
        return None
    cleaned = value.strip()
    if not cleaned:
        return None
    parsed = urlparse(cleaned)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError("URL must be a valid http or https URL")
    return cleaned


class JobCreate(BaseModel):
    title: str = Field(..., min_length=1, max_length=300)
    company: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=200)
    remote_type: WorkArrangement = "unknown"
    employment_type: EmploymentType = "unknown"
    experience_requirement: Optional[str] = Field(default=None, max_length=150)
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default="USD", max_length=10)
    url: Optional[str] = Field(default=None, max_length=1000)
    source_id: Optional[int] = None
    source_name: Optional[str] = Field(default="manual", max_length=150)
    external_id: Optional[str] = Field(default=None, max_length=255)
    posted_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    status: JobStatus = "active"

    @field_validator("title", "company")
    @classmethod
    def strip_required(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_url(value)

    @model_validator(mode="after")
    def validate_salary_range(self) -> "JobCreate":
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be greater than or equal to salary_min")
        return self


class JobUpdate(BaseModel):
    title: Optional[str] = Field(default=None, min_length=1, max_length=300)
    company: Optional[str] = Field(default=None, min_length=1, max_length=200)
    description: Optional[str] = None
    location: Optional[str] = Field(default=None, max_length=200)
    remote_type: Optional[WorkArrangement] = None
    employment_type: Optional[EmploymentType] = None
    experience_requirement: Optional[str] = Field(default=None, max_length=150)
    salary_min: Optional[int] = Field(default=None, ge=0)
    salary_max: Optional[int] = Field(default=None, ge=0)
    currency: Optional[str] = Field(default=None, max_length=10)
    url: Optional[str] = Field(default=None, max_length=1000)
    source_id: Optional[int] = None
    source_name: Optional[str] = Field(default=None, max_length=150)
    external_id: Optional[str] = Field(default=None, max_length=255)
    posted_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    status: Optional[JobStatus] = None

    @field_validator("title", "company")
    @classmethod
    def strip_optional_required(cls, value: Optional[str]) -> Optional[str]:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty or whitespace")
        return cleaned

    @field_validator("url")
    @classmethod
    def validate_url(cls, value: Optional[str]) -> Optional[str]:
        return _validate_http_url(value)

    @model_validator(mode="after")
    def validate_salary_range(self) -> "JobUpdate":
        if (
            self.salary_min is not None
            and self.salary_max is not None
            and self.salary_max < self.salary_min
        ):
            raise ValueError("salary_max must be greater than or equal to salary_min")
        return self


class JobResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: Optional[int]
    source_name: Optional[str]
    external_id: Optional[str]
    url: Optional[str]
    title: str
    company: str
    location: Optional[str]
    remote_type: str
    employment_type: str
    experience_requirement: Optional[str]
    salary_min: Optional[int]
    salary_max: Optional[int]
    currency: Optional[str]
    description: Optional[str]
    status: str
    posted_at: Optional[datetime]
    expires_at: Optional[datetime]
    ingested_at: datetime
    updated_at: datetime


class JobListResponse(BaseModel):
    items: list[JobResponse]
    total: int
    limit: int
    offset: int


class JobDeleteResponse(BaseModel):
    id: int
    action: Literal["deleted", "archived"]
    status: str


class JobStatsResponse(BaseModel):
    total_jobs: int
    active_jobs: int
    expired_jobs: int
    archived_jobs: int
    remote_jobs: int
    hybrid_jobs: int
    onsite_jobs: int
    unknown_arrangement_jobs: int
    recent_jobs_7d: int
    employment_type_breakdown: dict[str, int]
