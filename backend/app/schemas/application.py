from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, ConfigDict, Field

ApplicationStatus = Literal[
    "saved",
    "applied",
    "interviewing",
    "offer",
    "rejected",
    "withdrawn",
    "archived",
]


class ApplicationCreate(BaseModel):
    job_id: int
    status: ApplicationStatus = "saved"
    notes: Optional[str] = None
    applied_at: Optional[datetime] = None


class ApplicationUpdate(BaseModel):
    status: Optional[ApplicationStatus] = None
    notes: Optional[str] = None
    applied_at: Optional[datetime] = None


class ApplicationJobSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    title: str
    company: str
    location: Optional[str] = None
    remote_type: str
    url: Optional[str] = None
    status: str


class ApplicationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    profile_id: int
    job_id: int
    status: ApplicationStatus
    notes: Optional[str] = None
    applied_at: Optional[datetime] = None
    created_at: datetime
    updated_at: datetime
    job_summary: Optional[ApplicationJobSummary] = None


class ApplicationListResponse(BaseModel):
    items: list[ApplicationResponse]
    total: int
    limit: int
    offset: int
