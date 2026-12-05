from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, Field


class SkillMatchItem(BaseModel):
    skill_id: Optional[int] = None
    name: str


class SkillMatchAnalysis(BaseModel):
    matched_required_skills: list[SkillMatchItem] = Field(default_factory=list)
    missing_required_skills: list[SkillMatchItem] = Field(default_factory=list)
    matched_preferred_skills: list[SkillMatchItem] = Field(default_factory=list)
    missing_preferred_skills: list[SkillMatchItem] = Field(default_factory=list)
    matched_mentioned_skills: list[SkillMatchItem] = Field(default_factory=list)
    unmatched_mentioned_skills: list[SkillMatchItem] = Field(default_factory=list)
    unresolved_job_skills: list[str] = Field(default_factory=list)
    unresolved_profile_skills: list[str] = Field(default_factory=list)


class RoleMatchAnalysis(BaseModel):
    profile_target_roles: list[str] = Field(default_factory=list)
    matched_target_roles: list[str] = Field(default_factory=list)
    unmatched_target_roles: list[str] = Field(default_factory=list)
    job_title: str
    job_category: Optional[str] = None
    status: Literal["aligned", "partially_aligned", "not_aligned", "unknown"]
    evidence: list[str] = Field(default_factory=list)


class ExperienceMatchAnalysis(BaseModel):
    profile_years: Optional[int] = None
    job_min_years: Optional[int] = None
    job_max_years: Optional[int] = None
    status: Literal[
        "meets_minimum",
        "below_minimum",
        "within_range",
        "above_range",
        "unknown",
    ]
    explanation: str


class SeniorityMatchAnalysis(BaseModel):
    profile_years: Optional[int] = None
    job_seniority: str = "unknown"
    status: Literal[
        "aligned",
        "potentially_underqualified",
        "potentially_overqualified",
        "unknown",
    ]
    explanation: str


class LocationMatchAnalysis(BaseModel):
    profile_preferred_locations: list[str] = Field(default_factory=list)
    profile_remote_preference: Optional[str] = None
    job_location: Optional[str] = None
    job_remote_type: str = "unknown"
    status: Literal["aligned", "partially_aligned", "not_aligned", "unknown"]
    explanation: str


class EmploymentMatchAnalysis(BaseModel):
    profile_job_types: list[str] = Field(default_factory=list)
    job_employment_type: str = "unknown"
    status: Literal["aligned", "not_aligned", "unknown"]
    explanation: str


class EducationMatchAnalysis(BaseModel):
    profile_education_count: int = 0
    job_education_requirements: list[str] = Field(default_factory=list)
    status: Literal[
        "meets_requirement",
        "potentially_meets_requirement",
        "does_not_meet_requirement",
        "unknown",
    ]
    explanation: str


class CertificationMatchAnalysis(BaseModel):
    matched_certifications: list[str] = Field(default_factory=list)
    missing_certifications: list[str] = Field(default_factory=list)
    unknown_certifications: list[str] = Field(default_factory=list)
    explanation: str


class MatchDataQuality(BaseModel):
    missing_profile_inputs: list[str] = Field(default_factory=list)
    missing_job_inputs: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class MatchEvidenceSummary(BaseModel):
    positive_findings: list[str] = Field(default_factory=list)
    gaps_and_mismatches: list[str] = Field(default_factory=list)
    unknowns: list[str] = Field(default_factory=list)


EligibilityConstraintState = Literal[
    "satisfied",
    "potentially_unmet",
    "explicitly_unmet",
    "unknown",
]
EligibilityStatus = Literal[
    "likely_eligible",
    "potential_concern",
    "likely_ineligible",
    "insufficient_information",
]
ConfidenceTier = Literal["high", "medium", "low", "insufficient"]


class EligibilityCheck(BaseModel):
    constraint: str
    state: EligibilityConstraintState
    reason: str


class EligibilityAssessment(BaseModel):
    status: EligibilityStatus
    checks: list[EligibilityCheck] = Field(default_factory=list)


class ScoreBreakdown(BaseModel):
    match_score: Optional[float] = None
    component_scores: dict[str, Optional[float]] = Field(default_factory=dict)
    base_weights: dict[str, int] = Field(default_factory=dict)
    normalized_weights: dict[str, float] = Field(default_factory=dict)
    skill_resolution_rate: Optional[float] = None
    evidence_completeness: float = Field(ge=0.0, le=1.0)
    confidence_tier: ConfidenceTier
    scoring_version: str
    scored_at: datetime


ActionState = Literal[
    "active",
    "saved",
    "already_handled",
    "closed",
    "insufficient_evidence",
]


class RankingFactors(BaseModel):
    priority_score: Optional[float] = None
    action_state: ActionState
    gate_reason: Optional[str] = None
    freshness_status: Literal["known", "unknown"]
    posted_age_days: Optional[float] = None
    freshness_score: Optional[float] = None
    effective_freshness: Optional[float] = None
    base_priority: Optional[float] = None
    eligibility_multiplier: Optional[float] = None
    saved_bonus: float = 0.0
    ranking_version: str
    ranked_at: datetime


class JobSummary(BaseModel):
    company: Optional[str] = None
    url: Optional[str] = None
    posted_at: Optional[datetime] = None
    status: str
    extraction_status: str


MatchSortOption = Literal["evaluated_at", "priority", "match"]


class ProfileJobMatchResult(BaseModel):
    profile_id: int
    job_id: int
    evaluated_at: datetime
    matching_version: str
    is_current: bool = True
    job_summary: Optional[JobSummary] = None
    match_score: Optional[float] = None
    priority_score: Optional[float] = None
    priority_rank: Optional[int] = None
    score_breakdown: Optional[ScoreBreakdown] = None
    eligibility_assessment: Optional[EligibilityAssessment] = None
    ranking_factors: Optional[RankingFactors] = None
    positive_factors: list[str] = Field(default_factory=list)
    negative_factors: list[str] = Field(default_factory=list)
    unknown_factors: list[str] = Field(default_factory=list)
    skill_analysis: SkillMatchAnalysis
    role_analysis: RoleMatchAnalysis
    experience_analysis: ExperienceMatchAnalysis
    seniority_analysis: SeniorityMatchAnalysis
    location_analysis: LocationMatchAnalysis
    employment_analysis: EmploymentMatchAnalysis
    education_analysis: EducationMatchAnalysis
    certification_analysis: CertificationMatchAnalysis
    data_quality: MatchDataQuality
    evidence_summary: MatchEvidenceSummary


class ProfileMatchListResponse(BaseModel):
    items: list[ProfileJobMatchResult]
    total: int
    limit: int
    offset: int


class BatchMatchRequest(BaseModel):
    limit: int = Field(default=20, ge=1, le=50)
    force: bool = False


class BatchMatchResponse(BaseModel):
    processed_count: int
    skipped_count: int
    failed_count: int
    results: list[ProfileJobMatchResult]
