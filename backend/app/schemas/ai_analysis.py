from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field, field_validator


class JobObservation(BaseModel):
    """Distinguishes explicit statements from contextual inferences."""

    observation: str = Field(..., min_length=1, max_length=400)
    type: Literal["explicit", "inferred"]
    confidence: Literal["high", "medium", "low"]
    evidence: Optional[str] = Field(default=None, max_length=300)


class JobCharacteristics(BaseModel):
    """Conservative structural characteristics of the role."""

    role_orientation: Literal["ic", "management", "hybrid", "unknown"] = "unknown"
    hands_on_emphasis: Literal["high", "medium", "low", "unknown"] = "unknown"
    architecture_emphasis: Literal["high", "medium", "low", "unknown"] = "unknown"
    operations_emphasis: Literal["high", "medium", "low", "unknown"] = "unknown"
    collaboration_emphasis: Literal["high", "medium", "low", "unknown"] = "unknown"


class JobAIAnalysisData(BaseModel):
    """Validated structured AI analysis output."""

    role_summary: str = Field(..., min_length=1, max_length=1200)
    core_responsibilities: list[str] = Field(default_factory=list, max_length=8)
    technical_domains: list[str] = Field(default_factory=list, max_length=12)
    role_signals: list[str] = Field(default_factory=list, max_length=15)
    contextual_expectations: list[str] = Field(default_factory=list, max_length=10)
    observations: list[JobObservation] = Field(default_factory=list, max_length=12)
    job_characteristics: JobCharacteristics = Field(default_factory=JobCharacteristics)

    @field_validator("role_summary")
    @classmethod
    def clean_summary(cls, value: str) -> str:
        cleaned = " ".join(value.split())
        if not cleaned:
            raise ValueError("role_summary cannot be empty")
        return cleaned


class JobAnalyzeRequest(BaseModel):
    force: bool = False


class JobAIAnalysisResponse(BaseModel):
    job_id: int
    ai_analysis_status: Literal["pending", "completed", "failed"]
    is_current: bool = False
    ai_analysis_version: Optional[str] = None
    ai_provider: Optional[str] = None
    ai_model: Optional[str] = None
    ai_analyzed_at: Optional[datetime] = None
    ai_analysis_error: Optional[str] = None
    analysis: Optional[JobAIAnalysisData] = None
