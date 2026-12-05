from datetime import datetime

from pydantic import BaseModel


class SectionScore(BaseModel):
    section: str
    score: int
    max_score: int
    status: str


class ProfileReadinessResponse(BaseModel):
    profile_id: int
    overall_score: int
    readiness_label: str
    section_scores: list[SectionScore]
    missing_fields: list[str]
    recommendations: list[str]
    evaluated_at: datetime
