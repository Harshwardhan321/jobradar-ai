"""Deterministic Match Score & Eligibility Assessment Engine (Stage 4.5.2).

Converts Stage 4.4 ProfileJobMatchResult evidence into:
- Deterministic match_score (0-100 or None when evidence is insufficient)
- Component scores, base weights, and dynamically normalized weights
- Independent skill_resolution_rate, evidence_completeness, and confidence_tier
- Conservative eligibility_assessment separate from compatibility
- Positive, negative, and unknown explainability factors

Does NOT compute priority scores, priority ranks, or call LLMs.
"""

from datetime import datetime, timezone
from typing import Optional

from app.models.job import Job
from app.models.user import UserProfile
from app.schemas.extraction import JobRequirementsData
from app.schemas.match import (
    CertificationMatchAnalysis,
    ConfidenceTier,
    EducationMatchAnalysis,
    EligibilityAssessment,
    EligibilityCheck,
    EligibilityConstraintState,
    EligibilityStatus,
    EmploymentMatchAnalysis,
    ExperienceMatchAnalysis,
    LocationMatchAnalysis,
    RoleMatchAnalysis,
    ScoreBreakdown,
    SeniorityMatchAnalysis,
    SkillMatchAnalysis,
    SkillMatchItem,
)

SCORING_VERSION = "1.0.0"
MIN_ACTIVE_WEIGHT_THRESHOLD = 20

BASE_WEIGHTS: dict[str, int] = {
    "required_skills": 35,
    "role_alignment": 15,
    "experience": 12,
    "preferred_skills": 10,
    "location": 10,
    "seniority": 8,
    "employment_type": 4,
    "education": 3,
    "certifications": 3,
}

_ROLE_SCORES: dict[str, Optional[float]] = {
    "aligned": 1.0,
    "partially_aligned": 0.60,
    "not_aligned": 0.0,
    "unknown": None,
}

_LOCATION_SCORES: dict[str, Optional[float]] = {
    "aligned": 1.0,
    "partially_aligned": 0.55,
    "not_aligned": 0.0,
    "unknown": None,
}

_EMPLOYMENT_SCORES: dict[str, Optional[float]] = {
    "aligned": 1.0,
    "not_aligned": 0.0,
    "unknown": None,
}

_EDUCATION_SCORES: dict[str, Optional[float]] = {
    "meets_requirement": 1.0,
    "potentially_meets_requirement": 0.70,
    "does_not_meet_requirement": 0.20,
    "unknown": None,
}

_SENIORITY_SCORES: dict[str, Optional[float]] = {
    "aligned": 1.0,
    "potentially_overqualified": 0.75,
    "potentially_underqualified": 0.30,
    "unknown": None,
}


def _skill_identity(item: SkillMatchItem) -> str:
    if item.skill_id is not None:
        return f"id:{item.skill_id}"
    return f"name:{item.name.strip().lower()}"


def score_experience_gap(delta: float) -> float:
    """Continuous experience-gap scoring for below-minimum years (delta = min - profile)."""
    if delta <= 0:
        return 1.00
    if delta <= 1:
        return 0.60
    if delta <= 2:
        return 0.35
    return 0.10


def _score_experience(exp: ExperienceMatchAnalysis) -> Optional[float]:
    if exp.status in ("within_range", "meets_minimum"):
        return 1.0
    if exp.status == "above_range":
        return 0.85
    if exp.status == "below_minimum":
        if exp.profile_years is None or exp.job_min_years is None:
            return None
        return score_experience_gap(float(exp.job_min_years) - float(exp.profile_years))
    return None


def _score_certifications(cert: CertificationMatchAnalysis) -> Optional[float]:
    if cert.unknown_certifications:
        return None
    total = len(cert.matched_certifications) + len(cert.missing_certifications)
    if total == 0:
        return None
    return len(cert.matched_certifications) / total


def _deduplicate_skill_buckets(
    skills: SkillMatchAnalysis,
) -> tuple[list[SkillMatchItem], list[SkillMatchItem], list[SkillMatchItem], list[SkillMatchItem]]:
    """Enforce bucket precedence: required > preferred > mentioned."""
    req_ids = {
        _skill_identity(item)
        for item in (skills.matched_required_skills + skills.missing_required_skills)
    }
    dedup_matched_pref = [
        item for item in skills.matched_preferred_skills if _skill_identity(item) not in req_ids
    ]
    dedup_missing_pref = [
        item for item in skills.missing_preferred_skills if _skill_identity(item) not in req_ids
    ]
    return (
        skills.matched_required_skills,
        skills.missing_required_skills,
        dedup_matched_pref,
        dedup_missing_pref,
    )


def compute_skill_resolution_rate(skills: SkillMatchAnalysis) -> Optional[float]:
    """Compute fraction of unique extracted job skills resolved to canonical taxonomy skills."""
    unique_resolved = {
        _skill_identity(item)
        for item in (
            skills.matched_required_skills
            + skills.missing_required_skills
            + skills.matched_preferred_skills
            + skills.missing_preferred_skills
            + skills.matched_mentioned_skills
            + skills.unmatched_mentioned_skills
        )
    }
    resolved_count = len(unique_resolved)
    total_count = resolved_count + len(skills.unresolved_job_skills)
    if total_count == 0:
        return None
    return round(resolved_count / total_count, 2)


def compute_evidence_completeness(
    profile: UserProfile,
    job: Job,
    requirements: Optional[JobRequirementsData],
    skills: SkillMatchAnalysis,
    *,
    has_profile_skills: bool,
) -> float:
    """Conservative 10-signal structural completeness estimate (0.00-1.00)."""
    req_m, req_g, pref_m, pref_g = _deduplicate_skill_buckets(skills)
    prefs = profile.search_preferences if isinstance(profile.search_preferences, dict) else {}

    job_signals = [
        job.extraction_status == "completed",
        len((job.description or "").strip()) >= 150,
        (len(req_m) + len(req_g) + len(pref_m) + len(pref_g)) > 0,
        requirements is not None
        and (
            requirements.experience_min_years is not None
            or requirements.experience_max_years is not None
            or requirements.seniority != "unknown"
        ),
        job.remote_type != "unknown"
        or bool((job.location or "").strip())
        or job.employment_type != "unknown",
    ]
    profile_signals = [
        has_profile_skills,
        bool([r for r in (profile.target_roles or []) if r and r.strip()]),
        profile.years_of_experience is not None,
        bool([l for l in (profile.preferred_locations or []) if l and l.strip()])
        or bool((profile.remote_preference or "").strip()),
        bool(profile.education)
        or bool(prefs.get("job_types"))
        or bool(prefs.get("certifications")),
    ]
    score = 0.10 * (sum(1 for s in job_signals if s) + sum(1 for s in profile_signals if s))
    return round(score, 2)


def compute_confidence_tier(
    *,
    active_weight: int,
    extraction_status: str,
    evidence_completeness: float,
    skill_resolution_rate: Optional[float],
) -> ConfidenceTier:
    if active_weight < MIN_ACTIVE_WEIGHT_THRESHOLD:
        return "insufficient"
    if (
        extraction_status != "completed"
        or evidence_completeness < 0.50
        or (skill_resolution_rate is not None and skill_resolution_rate < 0.50)
    ):
        return "low"
    if evidence_completeness < 0.80 or (
        skill_resolution_rate is not None and skill_resolution_rate < 0.75
    ):
        return "medium"
    return "high"


def evaluate_eligibility(
    experience: ExperienceMatchAnalysis,
    location: LocationMatchAnalysis,
    employment: EmploymentMatchAnalysis,
    education: EducationMatchAnalysis,
    certification: CertificationMatchAnalysis,
) -> EligibilityAssessment:
    """Conservatively evaluate eligibility without inferring disqualification from missing data."""
    checks: list[EligibilityCheck] = []

    # Experience
    if experience.status in ("meets_minimum", "within_range", "above_range"):
        checks.append(
            EligibilityCheck(
                constraint="experience",
                state="satisfied",
                reason=experience.explanation,
            )
        )
    elif experience.status == "below_minimum":
        checks.append(
            EligibilityCheck(
                constraint="experience",
                state="potentially_unmet",
                reason=experience.explanation,
            )
        )
    else:
        checks.append(
            EligibilityCheck(
                constraint="experience",
                state="unknown",
                reason=experience.explanation,
            )
        )

    # Certifications
    if certification.unknown_certifications or (
        not certification.matched_certifications and not certification.missing_certifications
    ):
        checks.append(
            EligibilityCheck(
                constraint="certifications",
                state="unknown",
                reason=certification.explanation,
            )
        )
    elif certification.missing_certifications:
        checks.append(
            EligibilityCheck(
                constraint="certifications",
                state="potentially_unmet",
                reason=(
                    "Missing listed certification(s) (mandatory status not deterministically flagged): "
                    + ", ".join(certification.missing_certifications)
                ),
            )
        )
    else:
        checks.append(
            EligibilityCheck(
                constraint="certifications",
                state="satisfied",
                reason="All listed certifications matched profile records.",
            )
        )

    # Location / work arrangement
    if location.status in ("aligned", "partially_aligned"):
        checks.append(
            EligibilityCheck(constraint="location", state="satisfied", reason=location.explanation)
        )
    elif location.status == "not_aligned":
        checks.append(
            EligibilityCheck(
                constraint="location", state="potentially_unmet", reason=location.explanation
            )
        )
    else:
        checks.append(
            EligibilityCheck(constraint="location", state="unknown", reason=location.explanation)
        )

    # Employment type
    if employment.status == "aligned":
        checks.append(
            EligibilityCheck(
                constraint="employment_type", state="satisfied", reason=employment.explanation
            )
        )
    elif employment.status == "not_aligned":
        checks.append(
            EligibilityCheck(
                constraint="employment_type",
                state="potentially_unmet",
                reason=employment.explanation,
            )
        )
    else:
        checks.append(
            EligibilityCheck(
                constraint="employment_type", state="unknown", reason=employment.explanation
            )
        )

    # Education
    if education.status in ("meets_requirement", "potentially_meets_requirement"):
        checks.append(
            EligibilityCheck(constraint="education", state="satisfied", reason=education.explanation)
        )
    elif education.status == "does_not_meet_requirement":
        checks.append(
            EligibilityCheck(
                constraint="education", state="potentially_unmet", reason=education.explanation
            )
        )
    else:
        checks.append(
            EligibilityCheck(constraint="education", state="unknown", reason=education.explanation)
        )

    # Work authorization (not modeled in schema yet)
    checks.append(
        EligibilityCheck(
            constraint="work_authorization",
            state="unknown",
            reason="Structured work authorization or sponsorship requirements are not modeled.",
        )
    )

    states: list[EligibilityConstraintState] = [c.state for c in checks]
    if all(s == "unknown" for s in states):
        overall: EligibilityStatus = "insufficient_information"
    elif any(s == "explicitly_unmet" for s in states):
        overall = "likely_ineligible"
    elif any(s == "potentially_unmet" for s in states):
        overall = "potential_concern"
    else:
        overall = "likely_eligible"

    return EligibilityAssessment(status=overall, checks=checks)


def _build_explainability_factors(
    skills: SkillMatchAnalysis,
    role: RoleMatchAnalysis,
    experience: ExperienceMatchAnalysis,
    seniority: SeniorityMatchAnalysis,
    location: LocationMatchAnalysis,
    employment: EmploymentMatchAnalysis,
    education: EducationMatchAnalysis,
    certification: CertificationMatchAnalysis,
    skill_resolution_rate: Optional[float],
    dedup_pref_matched: list[SkillMatchItem],
    dedup_pref_missing: list[SkillMatchItem],
) -> tuple[list[str], list[str], list[str]]:
    positive: list[str] = []
    negative: list[str] = []
    unknown: list[str] = []

    if skills.matched_required_skills:
        positive.append(
            f"Matched {len(skills.matched_required_skills)} required skill(s): "
            + ", ".join(s.name for s in skills.matched_required_skills)
        )
    if dedup_pref_matched:
        positive.append(
            f"Matched {len(dedup_pref_matched)} preferred skill(s): "
            + ", ".join(s.name for s in dedup_pref_matched)
        )
    if skills.matched_mentioned_skills:
        positive.append(
            f"Contextual overlap with {len(skills.matched_mentioned_skills)} mentioned skill(s)."
        )
    if skills.missing_required_skills:
        negative.append(
            f"Missing {len(skills.missing_required_skills)} required skill(s): "
            + ", ".join(s.name for s in skills.missing_required_skills)
        )
    if dedup_pref_missing:
        negative.append(
            f"Missing {len(dedup_pref_missing)} preferred skill(s): "
            + ", ".join(s.name for s in dedup_pref_missing)
        )
    if skills.unresolved_job_skills:
        unknown.append(
            f"{len(skills.unresolved_job_skills)} extracted job skill(s) could not be resolved in taxonomy: "
            + ", ".join(skills.unresolved_job_skills)
        )
    if skill_resolution_rate is None:
        unknown.append("No extracted job skills available to compute skill resolution rate.")

    if role.status in ("aligned", "partially_aligned"):
        positive.append(f"Role alignment is {role.status.replace('_', ' ')} ({job_title_note(role)}).")
    elif role.status == "not_aligned":
        negative.append("Target roles do not align with job title or category.")
    else:
        unknown.append("Role alignment is unknown.")

    for dim_label, status, expl in (
        ("Experience", experience.status, experience.explanation),
        ("Seniority", seniority.status, seniority.explanation),
        ("Location", location.status, location.explanation),
        ("Employment type", employment.status, employment.explanation),
        ("Education", education.status, education.explanation),
    ):
        if status in (
            "meets_minimum",
            "within_range",
            "above_range",
            "aligned",
            "partially_aligned",
            "potentially_overqualified",
            "meets_requirement",
            "potentially_meets_requirement",
        ):
            positive.append(expl)
        elif status in (
            "below_minimum",
            "potentially_underqualified",
            "not_aligned",
            "does_not_meet_requirement",
        ):
            negative.append(expl)
        else:
            unknown.append(f"{dim_label}: {expl}")

    if certification.matched_certifications:
        positive.append(
            "Matched certification(s): " + ", ".join(certification.matched_certifications)
        )
    if certification.missing_certifications:
        negative.append(
            "Missing certification(s): " + ", ".join(certification.missing_certifications)
        )
    if certification.unknown_certifications:
        unknown.append(
            "Unverified certification(s): " + ", ".join(certification.unknown_certifications)
        )

    return positive, negative, unknown


def job_title_note(role: RoleMatchAnalysis) -> str:
    return f"'{role.job_title}'"


def compute_match_score_and_eligibility(
    *,
    profile: UserProfile,
    job: Job,
    requirements: Optional[JobRequirementsData],
    skills: SkillMatchAnalysis,
    role: RoleMatchAnalysis,
    experience: ExperienceMatchAnalysis,
    seniority: SeniorityMatchAnalysis,
    location: LocationMatchAnalysis,
    employment: EmploymentMatchAnalysis,
    education: EducationMatchAnalysis,
    certification: CertificationMatchAnalysis,
    has_profile_skills: bool,
) -> tuple[ScoreBreakdown, EligibilityAssessment, list[str], list[str], list[str]]:
    """Compute Stage 4.5.2 deterministic ScoreBreakdown, EligibilityAssessment, and factors."""
    req_m, req_g, pref_m, pref_g = _deduplicate_skill_buckets(skills)

    r_total = len(req_m) + len(req_g)
    req_score: Optional[float] = (
        None
        if r_total == 0
        else round((len(req_m) / r_total) * (1.0 - 0.15 * (len(req_g) / r_total)), 4)
    )

    p_total = len(pref_m) + len(pref_g)
    pref_score: Optional[float] = None if p_total == 0 else round(len(pref_m) / p_total, 4)

    component_scores: dict[str, Optional[float]] = {
        "required_skills": req_score,
        "role_alignment": _ROLE_SCORES.get(role.status),
        "experience": _score_experience(experience),
        "preferred_skills": pref_score,
        "location": _LOCATION_SCORES.get(location.status),
        "seniority": _SENIORITY_SCORES.get(seniority.status),
        "employment_type": _EMPLOYMENT_SCORES.get(employment.status),
        "education": _EDUCATION_SCORES.get(education.status),
        "certifications": _score_certifications(certification),
    }

    effective_weights = dict(BASE_WEIGHTS)
    if (
        experience.status == "below_minimum"
        and seniority.status == "potentially_underqualified"
    ):
        effective_weights["seniority"] = 4

    active_weights = {
        k: effective_weights[k]
        for k, val in component_scores.items()
        if val is not None
    }
    w_active = sum(active_weights.values())

    if w_active < MIN_ACTIVE_WEIGHT_THRESHOLD:
        normalized_weights: dict[str, float] = {}
        match_score: Optional[float] = None
    else:
        normalized_weights = {
            k: round((w / w_active) * 100.0, 4) for k, w in active_weights.items()
        }
        match_score = round(
            sum(
                (w / w_active) * 100.0 * float(component_scores[k])
                for k, w in active_weights.items()
            ),
            2,
        )

    skill_resolution_rate = compute_skill_resolution_rate(skills)
    evidence_completeness = compute_evidence_completeness(
        profile,
        job,
        requirements,
        skills,
        has_profile_skills=has_profile_skills,
    )
    confidence_tier = compute_confidence_tier(
        active_weight=w_active,
        extraction_status=job.extraction_status,
        evidence_completeness=evidence_completeness,
        skill_resolution_rate=skill_resolution_rate,
    )

    breakdown = ScoreBreakdown(
        match_score=match_score,
        component_scores=component_scores,
        base_weights=dict(BASE_WEIGHTS),
        normalized_weights=normalized_weights,
        skill_resolution_rate=skill_resolution_rate,
        evidence_completeness=evidence_completeness,
        confidence_tier=confidence_tier,
        scoring_version=SCORING_VERSION,
        scored_at=datetime.now(timezone.utc),
    )

    eligibility = evaluate_eligibility(
        experience, location, employment, education, certification
    )
    positive, negative, unknown = _build_explainability_factors(
        skills=skills,
        role=role,
        experience=experience,
        seniority=seniority,
        location=location,
        employment=employment,
        education=education,
        certification=certification,
        skill_resolution_rate=skill_resolution_rate,
        dedup_pref_matched=pref_m,
        dedup_pref_missing=pref_g,
    )
    return breakdown, eligibility, positive, negative, unknown
