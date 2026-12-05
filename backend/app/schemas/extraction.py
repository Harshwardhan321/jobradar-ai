from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field

JobCategory = Literal[
    "backend",
    "frontend",
    "full_stack",
    "mobile",
    "devops",
    "cloud",
    "data_engineering",
    "data_science",
    "machine_learning",
    "qa_testing",
    "security",
    "embedded",
    "engineering_management",
    "other",
    "unknown",
]

SeniorityLevel = Literal[
    "intern",
    "entry_level",
    "junior",
    "mid_level",
    "senior",
    "lead",
    "principal",
    "manager",
    "director",
    "unknown",
]

ExtractionStatus = Literal["pending", "completed", "failed"]


class JobRequirementsData(BaseModel):
    """Structured requirements deterministically extracted from a job posting."""

    job_category: JobCategory = "unknown"
    category_confidence: Literal["high", "medium", "low"] = "low"
    seniority: SeniorityLevel = "unknown"
    experience_min_years: Optional[int] = Field(default=None, ge=0, le=40)
    experience_max_years: Optional[int] = Field(default=None, ge=0, le=40)
    required_skills: list[str] = Field(default_factory=list)
    preferred_skills: list[str] = Field(default_factory=list)
    mentioned_skills: list[str] = Field(default_factory=list)
    raw_required_skills: list[str] = Field(default_factory=list)
    raw_preferred_skills: list[str] = Field(default_factory=list)
    raw_mentioned_skills: list[str] = Field(default_factory=list)
    responsibilities: list[str] = Field(default_factory=list)
    education_requirements: list[str] = Field(default_factory=list)
    certifications: list[str] = Field(default_factory=list)


class JobExtractionResponse(BaseModel):
    job_id: int
    extraction_status: ExtractionStatus
    extraction_version: Optional[str] = None
    extracted_at: Optional[datetime] = None
    requirements: Optional[JobRequirementsData] = None


class BatchExtractionRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)
    only_pending: bool = True
    force: bool = False


class BatchExtractionResponse(BaseModel):
    processed_count: int
    skipped_count: int
    failed_count: int
    results: list[JobExtractionResponse]
