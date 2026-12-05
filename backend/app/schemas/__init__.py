from pydantic import BaseModel

from app.schemas.ai_analysis import (
    JobAIAnalysisData,
    JobAIAnalysisResponse,
    JobAnalyzeRequest,
    JobCharacteristics,
    JobObservation,
)
from app.schemas.extraction import (
    BatchExtractionRequest,
    BatchExtractionResponse,
    JobExtractionResponse,
    JobRequirementsData,
)
from app.schemas.job import (
    JobCreate,
    JobDeleteResponse,
    JobListResponse,
    JobResponse,
    JobStatsResponse,
    JobUpdate,
)
from app.schemas.match import (
    BatchMatchRequest,
    BatchMatchResponse,
    ProfileJobMatchResult,
    ProfileMatchListResponse,
)
from app.schemas.profile import (
    ProfileCreate,
    ProfileResponse,
    ProfileUpdate,
    ResumeUploadResponse,
)
from app.schemas.readiness import ProfileReadinessResponse, SectionScore
from app.schemas.skill import (
    CanonicalSkillListResponse,
    CanonicalSkillResponse,
    ProfileSkillResponse,
    SkillCreate,
    SkillNormalizeRequest,
)
from app.schemas.source import (
    IngestionRunListResponse,
    IngestionRunResponse,
    IngestionTriggerResponse,
    JobSourceResponse,
    JobSourceScheduleUpdate,
    JobSourceUpdate,
)


class HealthResponse(BaseModel):
    status: str
    database: str
    environment: str


__all__ = [
    "HealthResponse",
    "ProfileCreate",
    "ProfileUpdate",
    "ProfileResponse",
    "ResumeUploadResponse",
    "SkillCreate",
    "ProfileSkillResponse",
    "CanonicalSkillResponse",
    "CanonicalSkillListResponse",
    "SkillNormalizeRequest",
    "SectionScore",
    "ProfileReadinessResponse",
    "JobCreate",
    "JobUpdate",
    "JobResponse",
    "JobListResponse",
    "JobDeleteResponse",
    "JobStatsResponse",
    "JobSourceUpdate",
    "JobSourceScheduleUpdate",
    "JobSourceResponse",
    "IngestionTriggerResponse",
    "IngestionRunResponse",
    "IngestionRunListResponse",
    "JobRequirementsData",
    "JobExtractionResponse",
    "BatchExtractionRequest",
    "BatchExtractionResponse",
    "JobObservation",
    "JobCharacteristics",
    "JobAIAnalysisData",
    "JobAnalyzeRequest",
    "JobAIAnalysisResponse",
    "ProfileJobMatchResult",
    "ProfileMatchListResponse",
    "BatchMatchRequest",
    "BatchMatchResponse",
]
