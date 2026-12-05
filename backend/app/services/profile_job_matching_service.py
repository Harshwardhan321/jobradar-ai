"""Deterministic Career Profile to Job Matching Engine (Stage 4.4).

Produces structured, explainable matching evidence for a (UserProfile, Job) pair
without calculating numerical match scores or priority rankings.
"""

from datetime import datetime, timezone
import re
from typing import Any, Optional

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, joinedload

from app.models.job import Job
from app.models.match import JobMatch
from app.models.user import UserProfile, UserSkill
from app.schemas.extraction import JobRequirementsData
from app.schemas.match import (
    BatchMatchRequest,
    BatchMatchResponse,
    CertificationMatchAnalysis,
    EducationMatchAnalysis,
    EmploymentMatchAnalysis,
    ExperienceMatchAnalysis,
    JobSummary,
    LocationMatchAnalysis,
    MatchDataQuality,
    MatchEvidenceSummary,
    MatchSortOption,
    ProfileJobMatchResult,
    ProfileMatchListResponse,
    RankingFactors,
    RoleMatchAnalysis,
    SeniorityMatchAnalysis,
    SkillMatchAnalysis,
    SkillMatchItem,
)
from app.services.match_scoring_service import compute_match_score_and_eligibility
from app.services.priority_scoring_service import (
    compute_priority_score,
    get_application_status,
    refresh_profile_priority_ranks,
)
from app.services.skill_normalization_service import resolve_skill

MATCHING_VERSION = "1.2.0"

_SENIORITY_PREFIX_RE = re.compile(
    r"\b(senior|sr\.?|staff|principal|lead|junior|jr\.?|mid[\s\-]?level|entry[\s\-]?level|intern)\b",
    re.I,
)

_CATEGORY_KEYWORDS: dict[str, tuple[str, ...]] = {
    "backend": ("backend", "back end", "api", "server"),
    "frontend": ("frontend", "front end", "ui"),
    "full_stack": ("full stack", "fullstack"),
    "mobile": ("mobile", "ios", "android"),
    "devops": ("devops", "sre", "site reliability", "platform", "infrastructure"),
    "cloud": ("cloud",),
    "data_engineering": ("data engineer", "data engineering", "etl", "analytics engineer"),
    "data_science": ("data scientist", "data science"),
    "machine_learning": ("machine learning", "ml", "ai", "deep learning", "nlp"),
    "qa_testing": ("qa", "quality assurance", "sdet", "test"),
    "security": ("security", "appsec", "infosec", "cybersecurity"),
    "embedded": ("embedded", "firmware"),
    "engineering_management": ("engineering manager", "director", "head of engineering"),
}

_SENIORITY_YEAR_BANDS: dict[str, tuple[int, int]] = {
    "intern": (0, 1),
    "entry_level": (0, 2),
    "junior": (0, 2),
    "mid_level": (2, 5),
    "senior": (4, 10),
    "lead": (5, 15),
    "principal": (7, 25),
    "manager": (5, 25),
    "director": (8, 25),
}


def mark_profile_matches_stale(db: Session, profile_id: int) -> None:
    """Mark all persisted matches for a profile as stale and clear priority ranks."""
    db.execute(
        update(JobMatch)
        .where(JobMatch.profile_id == profile_id)
        .values(is_stale=True, priority_rank=None)
    )


def mark_job_matches_stale(db: Session, job_id: int) -> None:
    """Mark all persisted matches for a job as stale and clear priority ranks."""
    db.execute(
        update(JobMatch)
        .where(JobMatch.job_id == job_id)
        .values(is_stale=True, priority_rank=None)
    )


def mark_profile_job_match_stale(db: Session, profile_id: int, job_id: int) -> None:
    """Mark a single (profile_id, job_id) match as stale and clear its priority rank."""
    db.execute(
        update(JobMatch)
        .where(JobMatch.profile_id == profile_id, JobMatch.job_id == job_id)
        .values(is_stale=True, priority_rank=None)
    )


def _normalize_role_text(role: str) -> str:
    cleaned = _SENIORITY_PREFIX_RE.sub("", role.lower())
    cleaned = re.sub(r"[^a-z0-9\s]+", " ", cleaned)
    return " ".join(cleaned.split())


def _evaluate_skills_with_presence(
    db: Session,
    profile: UserProfile,
    requirements: Optional[JobRequirementsData],
) -> tuple[SkillMatchAnalysis, bool]:
    user_skills = list(
        db.scalars(
            select(UserSkill)
            .options(joinedload(UserSkill.skill))
            .where(UserSkill.profile_id == profile.id)
        ).all()
    )

    profile_by_identity: dict[str, SkillMatchItem] = {}
    unresolved_profile: list[str] = []

    for us in user_skills:
        if us.skill is None:
            continue
        res = resolve_skill(db, us.skill.name, create_if_unknown=False)
        if res.resolved and res.canonical_name:
            identity = (
                f"id:{res.skill_id}"
                if res.skill_id is not None
                else f"key:{res.normalized_key}"
            )
            profile_by_identity[identity] = SkillMatchItem(
                skill_id=res.skill_id or us.skill.id,
                name=res.canonical_name,
            )
        else:
            unresolved_profile.append(us.skill.name)

    has_profile_skills = bool(profile_by_identity)

    if requirements is None:
        return SkillMatchAnalysis(unresolved_profile_skills=unresolved_profile), has_profile_skills

    unresolved_job: list[str] = []
    seen_unresolved_job: set[str] = set()

    def _partition_bucket(
        raw_list: list[str],
    ) -> tuple[list[SkillMatchItem], list[SkillMatchItem]]:
        matched: list[SkillMatchItem] = []
        missing: list[SkillMatchItem] = []
        seen_identities: set[str] = set()

        for raw in raw_list:
            res = resolve_skill(db, raw, create_if_unknown=False)
            if not res.resolved or not res.canonical_name:
                if raw not in seen_unresolved_job:
                    seen_unresolved_job.add(raw)
                    unresolved_job.append(raw)
                continue

            identity = (
                f"id:{res.skill_id}"
                if res.skill_id is not None
                else f"key:{res.normalized_key}"
            )
            if identity in seen_identities:
                continue
            seen_identities.add(identity)

            # Match by canonical identity (preferring skill_id, falling back to normalized_key)
            matched_item = profile_by_identity.get(identity)
            if matched_item is None and res.normalized_key:
                # Also check if profile had same canonical name via key vs id
                for p_item in profile_by_identity.values():
                    if p_item.name.lower() == res.canonical_name.lower():
                        matched_item = p_item
                        break

            item = SkillMatchItem(
                skill_id=res.skill_id or (matched_item.skill_id if matched_item else None),
                name=res.canonical_name,
            )
            if matched_item is not None:
                matched.append(item)
            else:
                missing.append(item)

        return matched, missing

    matched_req, missing_req = _partition_bucket(requirements.required_skills)
    matched_pref, missing_pref = _partition_bucket(requirements.preferred_skills)
    matched_ment, unmatched_ment = _partition_bucket(requirements.mentioned_skills)

    return (
        SkillMatchAnalysis(
            matched_required_skills=matched_req,
            missing_required_skills=missing_req,
            matched_preferred_skills=matched_pref,
            missing_preferred_skills=missing_pref,
            matched_mentioned_skills=matched_ment,
            unmatched_mentioned_skills=unmatched_ment,
            unresolved_job_skills=unresolved_job,
            unresolved_profile_skills=unresolved_profile,
        ),
        has_profile_skills,
    )


def _evaluate_skills(
    db: Session,
    profile: UserProfile,
    requirements: Optional[JobRequirementsData],
) -> SkillMatchAnalysis:
    analysis, _ = _evaluate_skills_with_presence(db, profile, requirements)
    return analysis


def _evaluate_role(
    profile: UserProfile,
    job: Job,
    requirements: Optional[JobRequirementsData],
) -> RoleMatchAnalysis:
    target_roles = [r.strip() for r in (profile.target_roles or []) if r and r.strip()]
    job_category = requirements.job_category if requirements else None

    if not target_roles:
        return RoleMatchAnalysis(
            profile_target_roles=[],
            job_title=job.title,
            job_category=job_category,
            status="unknown",
            evidence=["Profile has no target_roles configured."],
        )

    norm_job_title = _normalize_role_text(job.title)
    cat_keywords = _CATEGORY_KEYWORDS.get(job_category or "", ())

    matched: list[str] = []
    unmatched: list[str] = []
    evidence: list[str] = []
    partial_hit = False

    for role in target_roles:
        norm_role = _normalize_role_text(role)
        if not norm_role:
            unmatched.append(role)
            continue

        if norm_role == norm_job_title or (
            len(norm_role) >= 6
            and (norm_role in norm_job_title or norm_job_title in norm_role)
        ):
            matched.append(role)
            evidence.append(f"Target role '{role}' aligns with job title '{job.title}'.")
        elif cat_keywords and any(kw in norm_role for kw in cat_keywords):
            matched.append(role)
            evidence.append(
                f"Target role '{role}' aligns with extracted category '{job_category}'."
            )
        else:
            # Check AI technical_domains if current AI analysis exists
            from app.services.job_ai_analysis_service import AI_ANALYSIS_VERSION

            ai_domains: list[str] = []
            if (
                job.ai_analysis_status == "completed"
                and job.ai_analysis_version == AI_ANALYSIS_VERSION
                and isinstance(job.ai_analysis, dict)
            ):
                ai_domains = [
                    d.lower()
                    for d in job.ai_analysis.get("technical_domains", [])
                    if isinstance(d, str)
                ]
            if ai_domains and any(
                any(kw in dom for kw in norm_role.split() if len(kw) > 3)
                for dom in ai_domains
            ):
                partial_hit = True
                evidence.append(
                    f"Target role '{role}' partially aligns with AI technical domains."
                )
            unmatched.append(role)

    if matched:
        status = "aligned"
    elif partial_hit:
        status = "partially_aligned"
    elif job_category in (None, "unknown") and not norm_job_title:
        status = "unknown"
    else:
        status = "not_aligned"
        evidence.append(
            f"None of profile target roles matched '{job.title}' (category={job_category or 'unknown'})."
        )

    return RoleMatchAnalysis(
        profile_target_roles=target_roles,
        matched_target_roles=matched,
        unmatched_target_roles=unmatched,
        job_title=job.title,
        job_category=job_category,
        status=status,  # type: ignore[arg-type]
        evidence=evidence,
    )


def _evaluate_experience(
    profile: UserProfile,
    requirements: Optional[JobRequirementsData],
) -> ExperienceMatchAnalysis:
    p_years = profile.years_of_experience
    j_min = requirements.experience_min_years if requirements else None
    j_max = requirements.experience_max_years if requirements else None

    if p_years is None or (j_min is None and j_max is None):
        reason = (
            "Profile years of experience is not specified."
            if p_years is None
            else "Job does not specify numeric years of experience."
        )
        return ExperienceMatchAnalysis(
            profile_years=p_years,
            job_min_years=j_min,
            job_max_years=j_max,
            status="unknown",
            explanation=reason,
        )

    if j_min is not None and j_max is not None:
        if p_years < j_min:
            return ExperienceMatchAnalysis(
                profile_years=p_years,
                job_min_years=j_min,
                job_max_years=j_max,
                status="below_minimum",
                explanation=f"Profile has {p_years} years vs {j_min}-{j_max} years listed.",
            )
        if p_years <= j_max:
            return ExperienceMatchAnalysis(
                profile_years=p_years,
                job_min_years=j_min,
                job_max_years=j_max,
                status="within_range",
                explanation=f"Profile ({p_years} years) is within the {j_min}-{j_max} year range.",
            )
        return ExperienceMatchAnalysis(
            profile_years=p_years,
            job_min_years=j_min,
            job_max_years=j_max,
            status="above_range",
            explanation=f"Profile ({p_years} years) exceeds {j_min}-{j_max} years; does not imply ineligibility.",
        )

    if j_min is not None:
        if p_years >= j_min:
            return ExperienceMatchAnalysis(
                profile_years=p_years,
                job_min_years=j_min,
                job_max_years=None,
                status="meets_minimum",
                explanation=f"Profile ({p_years} years) meets minimum {j_min} years.",
            )
        return ExperienceMatchAnalysis(
            profile_years=p_years,
            job_min_years=j_min,
            job_max_years=None,
            status="below_minimum",
            explanation=f"Profile ({p_years} years) is below minimum {j_min} years.",
        )

    # j_max only
    assert j_max is not None
    if p_years <= j_max:
        return ExperienceMatchAnalysis(
            profile_years=p_years,
            job_min_years=None,
            job_max_years=j_max,
            status="within_range",
            explanation=f"Profile ({p_years} years) is within up to {j_max} years.",
        )
    return ExperienceMatchAnalysis(
        profile_years=p_years,
        job_min_years=None,
        job_max_years=j_max,
        status="above_range",
        explanation=f"Profile ({p_years} years) exceeds {j_max} years; does not imply ineligibility.",
    )


def _evaluate_seniority(
    profile: UserProfile,
    requirements: Optional[JobRequirementsData],
) -> SeniorityMatchAnalysis:
    job_sen = requirements.seniority if requirements else "unknown"
    p_years = profile.years_of_experience

    if job_sen == "unknown" or p_years is None:
        return SeniorityMatchAnalysis(
            profile_years=p_years,
            job_seniority=job_sen,
            status="unknown",
            explanation="Insufficient seniority or experience data for comparison.",
        )

    band = _SENIORITY_YEAR_BANDS.get(job_sen)
    if band is None:
        return SeniorityMatchAnalysis(
            profile_years=p_years,
            job_seniority=job_sen,
            status="unknown",
            explanation=f"No year band defined for seniority '{job_sen}'.",
        )

    low, high = band
    if p_years < low:
        return SeniorityMatchAnalysis(
            profile_years=p_years,
            job_seniority=job_sen,
            status="potentially_underqualified",
            explanation=f"Job seniority '{job_sen}' typically aligns with {low}+ years (profile has {p_years}).",
        )
    if p_years > high:
        return SeniorityMatchAnalysis(
            profile_years=p_years,
            job_seniority=job_sen,
            status="potentially_overqualified",
            explanation=f"Profile ({p_years} years) exceeds typical '{job_sen}' range ({low}-{high} years).",
        )
    return SeniorityMatchAnalysis(
        profile_years=p_years,
        job_seniority=job_sen,
        status="aligned",
        explanation=f"Profile ({p_years} years) aligns with '{job_sen}' seniority.",
    )


def _evaluate_location(profile: UserProfile, job: Job) -> LocationMatchAnalysis:
    pref_locs = [l.strip() for l in (profile.preferred_locations or []) if l and l.strip()]
    pref_remote = (profile.remote_preference or "").strip().lower()
    job_loc = (job.location or "").strip()
    job_remote = job.remote_type

    if job_remote == "unknown" and not job_loc:
        return LocationMatchAnalysis(
            profile_preferred_locations=pref_locs,
            profile_remote_preference=profile.remote_preference,
            job_location=job.location,
            job_remote_type=job_remote,
            status="unknown",
            explanation="Job location and remote arrangement are both unknown.",
        )

    if not pref_locs and not pref_remote:
        return LocationMatchAnalysis(
            profile_preferred_locations=pref_locs,
            profile_remote_preference=profile.remote_preference,
            job_location=job.location,
            job_remote_type=job_remote,
            status="unknown",
            explanation="Profile has no location or remote preferences set.",
        )

    loc_match = False
    if job_loc and pref_locs:
        job_loc_l = job_loc.lower()
        loc_match = any(
            pl.lower() in job_loc_l or job_loc_l in pl.lower() for pl in pref_locs
        )

    remote_allows_remote = "remote" in pref_remote
    remote_allows_hybrid = "hybrid" in pref_remote
    remote_allows_onsite = "onsite" in pref_remote or "on-site" in pref_remote

    if job_remote == "remote" and remote_allows_remote:
        return LocationMatchAnalysis(
            profile_preferred_locations=pref_locs,
            profile_remote_preference=profile.remote_preference,
            job_location=job.location,
            job_remote_type=job_remote,
            status="aligned",
            explanation="Remote job matches profile remote preference.",
        )

    if job_remote == "hybrid":
        if remote_allows_hybrid and (loc_match or not pref_locs):
            return LocationMatchAnalysis(
                profile_preferred_locations=pref_locs,
                profile_remote_preference=profile.remote_preference,
                job_location=job.location,
                job_remote_type=job_remote,
                status="aligned",
                explanation="Hybrid job matches profile preferences.",
            )
        if loc_match or remote_allows_remote:
            return LocationMatchAnalysis(
                profile_preferred_locations=pref_locs,
                profile_remote_preference=profile.remote_preference,
                job_location=job.location,
                job_remote_type=job_remote,
                status="partially_aligned",
                explanation="Hybrid arrangement partially aligns with profile preferences.",
            )

    if job_remote == "onsite":
        if remote_allows_onsite and (loc_match or not pref_locs):
            return LocationMatchAnalysis(
                profile_preferred_locations=pref_locs,
                profile_remote_preference=profile.remote_preference,
                job_location=job.location,
                job_remote_type=job_remote,
                status="aligned",
                explanation="Onsite job matches profile location and work-mode preferences.",
            )
        if pref_remote and not remote_allows_onsite:
            return LocationMatchAnalysis(
                profile_preferred_locations=pref_locs,
                profile_remote_preference=profile.remote_preference,
                job_location=job.location,
                job_remote_type=job_remote,
                status="not_aligned",
                explanation="Onsite job conflicts with profile remote/hybrid preference.",
            )

    if loc_match:
        return LocationMatchAnalysis(
            profile_preferred_locations=pref_locs,
            profile_remote_preference=profile.remote_preference,
            job_location=job.location,
            job_remote_type=job_remote,
            status="aligned",
            explanation=f"Job location '{job_loc}' matches preferred locations.",
        )

    if job_remote == "unknown" and not pref_locs:
        return LocationMatchAnalysis(
            profile_preferred_locations=pref_locs,
            profile_remote_preference=profile.remote_preference,
            job_location=job.location,
            job_remote_type=job_remote,
            status="unknown",
            explanation="Job remote arrangement is unknown and no preferred locations specified.",
        )

    return LocationMatchAnalysis(
        profile_preferred_locations=pref_locs,
        profile_remote_preference=profile.remote_preference,
        job_location=job.location,
        job_remote_type=job_remote,
        status="not_aligned",
        explanation="Job location/work arrangement does not match profile preferences.",
    )


def _evaluate_employment(profile: UserProfile, job: Job) -> EmploymentMatchAnalysis:
    prefs = profile.search_preferences or {}
    raw_types = prefs.get("job_types") if isinstance(prefs, dict) else None
    profile_types = (
        [str(t).strip().lower() for t in raw_types if str(t).strip()]
        if isinstance(raw_types, list)
        else []
    )
    if not profile_types or job.employment_type == "unknown":
        return EmploymentMatchAnalysis(
            profile_job_types=profile_types,
            job_employment_type=job.employment_type,
            status="unknown",
            explanation="Employment type preference or job employment type is not specified.",
        )

    if job.employment_type.lower() in profile_types:
        return EmploymentMatchAnalysis(
            profile_job_types=profile_types,
            job_employment_type=job.employment_type,
            status="aligned",
            explanation=f"Employment type '{job.employment_type}' matches profile preferences.",
        )
    return EmploymentMatchAnalysis(
        profile_job_types=profile_types,
        job_employment_type=job.employment_type,
        status="not_aligned",
        explanation=f"Job is '{job.employment_type}', while profile prefers {', '.join(profile_types)}.",
    )


def _degree_rank(text: str) -> int:
    t = text.lower()
    if any(k in t for k in ("ph.d", "phd", "doctorate")):
        return 3
    if any(k in t for k in ("master", "m.s", "m.tech", "m.sc")):
        return 2
    if any(k in t for k in ("bachelor", "b.s", "b.a", "b.tech", "b.e")):
        return 1
    return 0


def _evaluate_education(
    profile: UserProfile, requirements: Optional[JobRequirementsData]
) -> EducationMatchAnalysis:
    job_edu = requirements.education_requirements if requirements else []
    profile_edu = profile.education or []

    if not job_edu or not profile_edu:
        return EducationMatchAnalysis(
            profile_education_count=len(profile_edu),
            job_education_requirements=job_edu,
            status="unknown",
            explanation="Explicit job education requirements or profile education records are absent.",
        )

    req_ranks = [_degree_rank(item) for item in job_edu]
    min_required_rank = min((r for r in req_ranks if r > 0), default=0)
    profile_max_rank = max(
        (_degree_rank(str(e.get("degree", ""))) for e in profile_edu if isinstance(e, dict)),
        default=0,
    )

    if min_required_rank > 0 and profile_max_rank > 0:
        if profile_max_rank >= min_required_rank:
            return EducationMatchAnalysis(
                profile_education_count=len(profile_edu),
                job_education_requirements=job_edu,
                status="meets_requirement",
                explanation="Profile degree level meets extracted job education requirement.",
            )
        return EducationMatchAnalysis(
            profile_education_count=len(profile_edu),
            job_education_requirements=job_edu,
            status="does_not_meet_requirement",
            explanation="Profile highest recorded degree is below the explicit job degree requirement.",
        )

    return EducationMatchAnalysis(
        profile_education_count=len(profile_edu),
        job_education_requirements=job_edu,
        status="potentially_meets_requirement",
        explanation="Education records exist on both sides, but degree equivalency is not deterministic.",
    )


def _evaluate_certifications(
    profile: UserProfile, requirements: Optional[JobRequirementsData]
) -> CertificationMatchAnalysis:
    job_certs = requirements.certifications if requirements else []
    if not job_certs:
        return CertificationMatchAnalysis(
            explanation="No explicit certifications extracted from job listing."
        )

    prefs = profile.search_preferences or {}
    raw_profile_certs = prefs.get("certifications") if isinstance(prefs, dict) else None
    if not isinstance(raw_profile_certs, list):
        return CertificationMatchAnalysis(
            unknown_certifications=list(job_certs),
            explanation="Profile has no structured certifications stored; cannot verify job certifications.",
        )

    profile_certs_lower = {
        str(c).strip().lower() for c in raw_profile_certs if str(c).strip()
    }
    matched = [c for c in job_certs if c.lower() in profile_certs_lower]
    missing = [c for c in job_certs if c.lower() not in profile_certs_lower]

    return CertificationMatchAnalysis(
        matched_certifications=matched,
        missing_certifications=missing,
        explanation="Compared job certifications against structured profile certifications.",
    )


def evaluate_profile_job_match(
    db: Session,
    profile: UserProfile,
    job: Job,
) -> ProfileJobMatchResult:
    """Deterministically evaluate a single (UserProfile, Job) pair with match score and eligibility."""
    requirements: Optional[JobRequirementsData] = (
        JobRequirementsData.model_validate(job.extracted_requirements)
        if job.extraction_status == "completed" and job.extracted_requirements is not None
        else None
    )

    skill_analysis, has_profile_skills = _evaluate_skills_with_presence(
        db, profile, requirements
    )
    role_analysis = _evaluate_role(profile, job, requirements)
    exp_analysis = _evaluate_experience(profile, requirements)
    sen_analysis = _evaluate_seniority(profile, requirements)
    loc_analysis = _evaluate_location(profile, job)
    emp_analysis = _evaluate_employment(profile, job)
    edu_analysis = _evaluate_education(profile, requirements)
    cert_analysis = _evaluate_certifications(profile, requirements)

    missing_profile_inputs: list[str] = []
    missing_job_inputs: list[str] = []
    notes: list[str] = []

    if requirements is None:
        missing_job_inputs.append("extracted_requirements")
        notes.append("Run Stage 4.1 requirement extraction on this job for full skill/experience matching.")
    if profile.years_of_experience is None:
        missing_profile_inputs.append("years_of_experience")
    if not profile.target_roles:
        missing_profile_inputs.append("target_roles")
    if not profile.education:
        missing_profile_inputs.append("education")

    positive: list[str] = []
    gaps: list[str] = []
    unknowns: list[str] = []

    if skill_analysis.matched_required_skills:
        positive.append(
            f"Matched {len(skill_analysis.matched_required_skills)} required skill(s): "
            + ", ".join(s.name for s in skill_analysis.matched_required_skills)
        )
    if skill_analysis.matched_preferred_skills:
        positive.append(
            f"Matched {len(skill_analysis.matched_preferred_skills)} preferred skill(s)."
        )
    if skill_analysis.missing_required_skills:
        gaps.append(
            f"Missing {len(skill_analysis.missing_required_skills)} required skill(s): "
            + ", ".join(s.name for s in skill_analysis.missing_required_skills)
        )
    if skill_analysis.missing_preferred_skills:
        gaps.append(
            f"Missing {len(skill_analysis.missing_preferred_skills)} preferred skill(s)."
        )

    if role_analysis.status == "aligned":
        positive.append("Target role aligns with job title/category.")
    elif role_analysis.status == "not_aligned":
        gaps.append("Target roles do not align with job title/category.")
    elif role_analysis.status == "unknown":
        unknowns.append("Role alignment is unknown.")

    if exp_analysis.status in ("meets_minimum", "within_range", "above_range"):
        positive.append(exp_analysis.explanation)
    elif exp_analysis.status == "below_minimum":
        gaps.append(exp_analysis.explanation)
    else:
        unknowns.append(exp_analysis.explanation)

    if loc_analysis.status == "aligned":
        positive.append(loc_analysis.explanation)
    elif loc_analysis.status == "not_aligned":
        gaps.append(loc_analysis.explanation)
    elif loc_analysis.status == "unknown":
        unknowns.append(loc_analysis.explanation)

    breakdown, eligibility, pos_factors, neg_factors, unk_factors = (
        compute_match_score_and_eligibility(
            profile=profile,
            job=job,
            requirements=requirements,
            skills=skill_analysis,
            role=role_analysis,
            experience=exp_analysis,
            seniority=sen_analysis,
            location=loc_analysis,
            employment=emp_analysis,
            education=edu_analysis,
            certification=cert_analysis,
            has_profile_skills=has_profile_skills,
        )
    )

    return ProfileJobMatchResult(
        profile_id=profile.id,
        job_id=job.id,
        evaluated_at=datetime.now(timezone.utc),
        matching_version=MATCHING_VERSION,
        is_current=True,
        match_score=breakdown.match_score,
        score_breakdown=breakdown,
        eligibility_assessment=eligibility,
        positive_factors=pos_factors,
        negative_factors=neg_factors,
        unknown_factors=unk_factors,
        skill_analysis=skill_analysis,
        role_analysis=role_analysis,
        experience_analysis=exp_analysis,
        seniority_analysis=sen_analysis,
        location_analysis=loc_analysis,
        employment_analysis=emp_analysis,
        education_analysis=edu_analysis,
        certification_analysis=cert_analysis,
        data_quality=MatchDataQuality(
            missing_profile_inputs=missing_profile_inputs,
            missing_job_inputs=missing_job_inputs,
            notes=notes,
        ),
        evidence_summary=MatchEvidenceSummary(
            positive_findings=positive,
            gaps_and_mismatches=gaps,
            unknowns=unknowns,
        ),
    )


def evaluate_and_persist_match(
    db: Session,
    profile: UserProfile,
    job: Job,
) -> ProfileJobMatchResult:
    """Evaluate and upsert JobMatch with match_score, priority_score, and profile ranking."""
    result = evaluate_profile_job_match(db, profile, job)
    summary_text = "; ".join(
        result.evidence_summary.positive_findings[:2]
        + result.evidence_summary.gaps_and_mismatches[:2]
    ) or "Evaluated matching evidence."

    app_status = get_application_status(db, profile.id, job.id)
    elig_status = (
        result.eligibility_assessment.status
        if result.eligibility_assessment is not None
        else "insufficient_information"
    )
    ranking_factors = compute_priority_score(
        job=job,
        match_score=result.match_score,
        eligibility_status=elig_status,
        application_status=app_status,
    )

    existing = db.scalars(
        select(JobMatch)
        .where(JobMatch.profile_id == profile.id, JobMatch.job_id == job.id)
        .limit(1)
    ).first()

    try:
        if existing is None:
            existing = JobMatch(
                profile_id=profile.id,
                job_id=job.id,
                match_score=result.match_score,
                matching_summary=summary_text,
                match_details=result.model_dump(mode="json"),
                matching_version=MATCHING_VERSION,
                evaluated_at=result.evaluated_at,
                is_stale=False,
                priority_score=ranking_factors.priority_score,
                ranking_factors=ranking_factors.model_dump(mode="json"),
            )
            db.add(existing)
        else:
            existing.match_score = result.match_score
            existing.matching_summary = summary_text
            existing.match_details = result.model_dump(mode="json")
            existing.matching_version = MATCHING_VERSION
            existing.evaluated_at = result.evaluated_at
            existing.is_stale = False
            existing.priority_score = ranking_factors.priority_score
            existing.ranking_factors = ranking_factors.model_dump(mode="json")

        db.flush()
        refresh_profile_priority_ranks(
            db, profile.id, current_matching_version=MATCHING_VERSION
        )
        db.commit()
        db.refresh(existing)
        return _row_to_result(existing, job=job)
    except Exception:
        db.rollback()
        raise


def _build_job_summary(job: Optional[Job]) -> Optional[JobSummary]:
    if job is None:
        return None
    return JobSummary(
        company=job.company,
        url=job.url,
        posted_at=job.posted_at,
        status=job.status,
        extraction_status=job.extraction_status,
    )


def _row_to_result(
    row: JobMatch,
    *,
    job: Optional[Job] = None,
) -> ProfileJobMatchResult:
    parsed = ProfileJobMatchResult.model_validate(row.match_details)
    parsed.is_current = (
        not row.is_stale and row.matching_version == MATCHING_VERSION
    )
    parsed.job_summary = _build_job_summary(job if job is not None else row.job)
    parsed.priority_score = row.priority_score
    parsed.priority_rank = row.priority_rank
    parsed.ranking_factors = (
        RankingFactors.model_validate(row.ranking_factors)
        if row.ranking_factors
        else None
    )
    return parsed


def get_persisted_match(
    db: Session, profile_id: int, job_id: int
) -> Optional[ProfileJobMatchResult]:
    """Retrieve persisted JobMatch evidence with freshness indicator."""
    row = db.scalars(
        select(JobMatch)
        .options(joinedload(JobMatch.job))
        .where(JobMatch.profile_id == profile_id, JobMatch.job_id == job_id)
        .limit(1)
    ).first()
    if row is None or not row.match_details:
        return None
    return _row_to_result(row)


def list_profile_matches(
    db: Session,
    profile_id: int,
    *,
    only_current: bool = False,
    sort_by: MatchSortOption = "evaluated_at",
    limit: int = 20,
    offset: int = 0,
) -> ProfileMatchListResponse:
    """List persisted matches scoped strictly to one profile."""
    stmt = (
        select(JobMatch)
        .options(joinedload(JobMatch.job))
        .where(
            JobMatch.profile_id == profile_id,
            JobMatch.match_details.is_not(None),
        )
    )
    count_stmt = select(func.count(JobMatch.id)).where(
        JobMatch.profile_id == profile_id,
        JobMatch.match_details.is_not(None),
    )
    if only_current:
        stmt = stmt.where(
            JobMatch.is_stale.is_(False),
            JobMatch.matching_version == MATCHING_VERSION,
        )
        count_stmt = count_stmt.where(
            JobMatch.is_stale.is_(False),
            JobMatch.matching_version == MATCHING_VERSION,
        )

    if sort_by == "priority":
        order_clauses = (
            JobMatch.priority_rank.asc().nulls_last(),
            JobMatch.priority_score.desc().nulls_last(),
            JobMatch.match_score.desc().nulls_last(),
            JobMatch.evaluated_at.desc(),
            JobMatch.id.asc(),
        )
    elif sort_by == "match":
        order_clauses = (
            JobMatch.match_score.desc().nulls_last(),
            JobMatch.evaluated_at.desc(),
            JobMatch.id.asc(),
        )
    else:
        order_clauses = (
            JobMatch.evaluated_at.desc(),
            JobMatch.id.desc(),
        )

    total = db.scalar(count_stmt) or 0
    rows = list(
        db.scalars(
            stmt.order_by(*order_clauses)
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return ProfileMatchListResponse(
        items=[_row_to_result(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def evaluate_batch_for_profile(
    db: Session, profile: UserProfile, request: BatchMatchRequest
) -> BatchMatchResponse:
    """Evaluate a bounded batch of active jobs for a single profile."""
    jobs = list(
        db.scalars(
            select(Job)
            .where(Job.status == "active")
            .order_by(Job.id.asc())
            .limit(request.limit)
        ).all()
    )
    processed = 0
    skipped = 0
    failed = 0
    results: list[ProfileJobMatchResult] = []

    processed_job_ids: list[int] = []
    for job in jobs:
        if not request.force:
            existing = get_persisted_match(db, profile.id, job.id)
            if existing is not None and existing.is_current:
                skipped += 1
                continue
        try:
            evaluate_and_persist_match(db, profile, job)
            processed_job_ids.append(job.id)
            processed += 1
        except Exception:
            db.rollback()
            failed += 1

    refresh_profile_priority_ranks(
        db, profile.id, current_matching_version=MATCHING_VERSION
    )
    db.commit()

    if processed_job_ids:
        refreshed_rows = list(
            db.scalars(
                select(JobMatch)
                .options(joinedload(JobMatch.job))
                .where(
                    JobMatch.profile_id == profile.id,
                    JobMatch.job_id.in_(processed_job_ids),
                )
            ).all()
        )
        by_job_id = {r.job_id: _row_to_result(r) for r in refreshed_rows}
        results = [by_job_id[jid] for jid in processed_job_ids if jid in by_job_id]

    return BatchMatchResponse(
        processed_count=processed,
        skipped_count=skipped,
        failed_count=failed,
        results=results,
    )
