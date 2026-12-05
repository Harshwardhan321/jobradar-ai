"""Deterministic Profile Readiness & Quality Validation service.

Evaluates whether a career profile is sufficiently complete for job discovery
and matching. Scoring is transparent, deterministic (0-100), and does NOT
predict employability or hiring probability.

Weighting (100 points total):
- Basic Information:   15 points (profile_name: 5, full_name: 5, email: 3, headline: 2)
- Career Preferences:  25 points (target_roles: 10, preferred_locations: 5, remote_preference: 5, years_of_experience: 5)
- Skills:              25 points (count >= 5: 20 / 3-4: 14 / 1-2: 8; proficiency >= 50%: 5)
- Work Experience:     15 points (meaningful entries >= 2: 15 / 1: 10)
- Education:           10 points (meaningful entries >= 1: 10)
- Resume:              10 points (substantial >= 200 chars: 10 / short 1-199 chars: 5)
"""

from datetime import datetime, timezone
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.user import UserProfile, UserSkill
from app.schemas.readiness import ProfileReadinessResponse, SectionScore


def _has_text(value: object) -> bool:
    return isinstance(value, str) and len(value.strip()) > 0


def _section_status(score: int, max_score: int) -> str:
    if score >= max_score:
        return "complete"
    if score > 0:
        return "partial"
    return "missing"


def _readiness_label(score: int) -> str:
    if score >= 90:
        return "Highly prepared"
    if score >= 70:
        return "Ready"
    if score >= 40:
        return "Partially ready"
    return "Needs setup"


def evaluate_profile_readiness(
    db: Session, profile: UserProfile
) -> ProfileReadinessResponse:
    """Evaluate profile completeness deterministically across 6 weighted sections."""
    missing_fields: list[str] = []
    recommendations: list[str] = []

    # 1. Basic Information (15 pts)
    basic_score = 0
    if _has_text(profile.profile_name):
        basic_score += 5
    else:
        missing_fields.append("profile_name")
        recommendations.append("Provide a clear profile name.")

    if _has_text(profile.full_name):
        basic_score += 5
    else:
        missing_fields.append("full_name")
        recommendations.append("Add your full name.")

    if _has_text(profile.email):
        basic_score += 3
    else:
        missing_fields.append("email")
        recommendations.append("Add an email address (optional) for profile completeness.")

    if _has_text(profile.headline):
        basic_score += 2
    else:
        missing_fields.append("headline")
        recommendations.append("Add a short professional headline.")

    # 2. Career Preferences (25 pts)
    career_score = 0
    target_roles = [r for r in (profile.target_roles or []) if _has_text(r)]
    if target_roles:
        career_score += 10
    else:
        missing_fields.append("target_roles")
        recommendations.append("Add at least one target job title to guide job discovery.")

    locations = [loc for loc in (profile.preferred_locations or []) if _has_text(loc)]
    if locations:
        career_score += 5
    else:
        missing_fields.append("preferred_locations")
        recommendations.append("Specify preferred locations (or 'Remote').")

    if _has_text(profile.remote_preference):
        career_score += 5
    else:
        missing_fields.append("remote_preference")
        recommendations.append("Select your remote/hybrid/onsite preference.")

    if profile.years_of_experience is not None:
        career_score += 5
    else:
        missing_fields.append("years_of_experience")
        recommendations.append("Add your years of experience for seniority alignment.")

    # 3. Skills (25 pts)
    user_skills = list(
        db.scalars(
            select(UserSkill)
            .options(joinedload(UserSkill.skill))
            .where(UserSkill.profile_id == profile.id)
        ).all()
    )
    meaningful_skills = [
        us for us in user_skills if us.skill is not None and _has_text(us.skill.name)
    ]
    skill_count = len(meaningful_skills)

    if skill_count >= 5:
        skills_score = 20
    elif skill_count >= 3:
        skills_score = 14
        recommendations.append("Add at least 5 core skills for stronger matching accuracy.")
    elif skill_count >= 1:
        skills_score = 8
        recommendations.append("Add more skills (aim for 5+) to improve match coverage.")
    else:
        skills_score = 0
        missing_fields.append("skills")
        recommendations.append("Add your core technical and domain skills.")

    if skill_count > 0:
        with_proficiency = sum(1 for us in meaningful_skills if _has_text(us.proficiency))
        if with_proficiency * 2 >= skill_count:
            skills_score += 5
        else:
            missing_fields.append("skill_proficiency")
            recommendations.append("Add proficiency levels to your skills for better prioritization.")

    # 4. Work Experience (15 pts)
    raw_exp: list[dict[str, Any]] = profile.work_experience or []
    meaningful_exp = [
        exp
        for exp in raw_exp
        if isinstance(exp, dict)
        and _has_text(exp.get("job_title"))
        and _has_text(exp.get("company"))
        and _has_text(exp.get("start_date"))
    ]
    if len(meaningful_exp) >= 2:
        exp_score = 15
    elif len(meaningful_exp) == 1:
        exp_score = 10
        recommendations.append("Add additional work experience entries if applicable.")
    else:
        exp_score = 0
        missing_fields.append("work_experience")
        recommendations.append("Add work experience entries with job title, company, and dates.")

    # 5. Education (10 pts)
    raw_edu: list[dict[str, Any]] = profile.education or []
    meaningful_edu = [
        edu
        for edu in raw_edu
        if isinstance(edu, dict)
        and _has_text(edu.get("degree"))
        and _has_text(edu.get("institution"))
    ]
    if meaningful_edu:
        edu_score = 10
    else:
        edu_score = 0
        missing_fields.append("education")
        recommendations.append("Add at least one education record (degree and institution).")

    # 6. Resume (10 pts)
    resume_len = len("".join((profile.resume_text or "").split()))
    if resume_len >= 200:
        resume_score = 10
    elif resume_len > 0:
        resume_score = 5
        recommendations.append(
            "Uploaded resume text is very short; consider uploading a complete PDF resume."
        )
    else:
        resume_score = 0
        missing_fields.append("resume_text")
        recommendations.append(
            "Upload a PDF resume (optional) to enrich job matching context."
        )

    section_scores = [
        SectionScore(
            section="Basic Information",
            score=basic_score,
            max_score=15,
            status=_section_status(basic_score, 15),
        ),
        SectionScore(
            section="Career Preferences",
            score=career_score,
            max_score=25,
            status=_section_status(career_score, 25),
        ),
        SectionScore(
            section="Skills",
            score=skills_score,
            max_score=25,
            status=_section_status(skills_score, 25),
        ),
        SectionScore(
            section="Work Experience",
            score=exp_score,
            max_score=15,
            status=_section_status(exp_score, 15),
        ),
        SectionScore(
            section="Education",
            score=edu_score,
            max_score=10,
            status=_section_status(edu_score, 10),
        ),
        SectionScore(
            section="Resume",
            score=resume_score,
            max_score=10,
            status=_section_status(resume_score, 10),
        ),
    ]

    overall_score = sum(s.score for s in section_scores)

    return ProfileReadinessResponse(
        profile_id=profile.id,
        overall_score=overall_score,
        readiness_label=_readiness_label(overall_score),
        section_scores=section_scores,
        missing_fields=missing_fields,
        recommendations=recommendations,
        evaluated_at=datetime.now(timezone.utc),
    )
