from collections.abc import Generator
from typing import Optional

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job
from app.models.match import JobMatch
from app.models.user import UserProfile
from app.schemas.extraction import JobRequirementsData
from app.schemas.match import (
    CertificationMatchAnalysis,
    EducationMatchAnalysis,
    EmploymentMatchAnalysis,
    ExperienceMatchAnalysis,
    LocationMatchAnalysis,
    RoleMatchAnalysis,
    SeniorityMatchAnalysis,
    SkillMatchAnalysis,
    SkillMatchItem,
)
from app.services.match_scoring_service import (
    BASE_WEIGHTS,
    compute_confidence_tier,
    compute_match_score_and_eligibility,
    score_experience_gap,
)
from app.services.skill_taxonomy import seed_skill_taxonomy


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Run each test in a rolled-back PostgreSQL transaction."""
    connection = engine.connect()
    transaction = connection.begin()
    session = Session(bind=connection)
    nested = connection.begin_nested()

    @event.listens_for(session, "after_transaction_end")
    def restart_savepoint(sess: Session, trans: object) -> None:
        nonlocal nested
        if not nested.is_active:
            nested = connection.begin_nested()

    try:
        yield session
    finally:
        session.close()
        transaction.rollback()
        connection.close()


@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    def override_get_db() -> Generator[Session, None, None]:
        yield db_session

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def _make_dummy_profile(**kwargs: object) -> UserProfile:
    defaults = dict(
        id=1,
        profile_name="Test",
        full_name="Test User",
        years_of_experience=5,
        target_roles=["Backend Engineer"],
        preferred_locations=["Remote"],
        remote_preference="Remote",
        education=[{"degree": "B.S."}],
        search_preferences={"job_types": ["full-time"], "certifications": ["CKAD"]},
    )
    defaults.update(kwargs)
    return UserProfile(**defaults)  # type: ignore[arg-type]


def _make_dummy_job(**kwargs: object) -> Job:
    defaults = dict(
        id=1,
        dedup_hash="h" * 64,
        title="Backend Engineer",
        company="Acme",
        location="Remote",
        remote_type="remote",
        employment_type="full-time",
        description="x" * 200,
        extraction_status="completed",
    )
    defaults.update(kwargs)
    return Job(**defaults)  # type: ignore[arg-type]


@pytest.mark.parametrize(
    ("matched_count", "missing_count", "unresolved", "expected_score", "expected_res_rate"),
    [
        (1, 0, [], 1.0000, 1.0),
        (0, 1, [], 0.0000, 1.0),
        (4, 1, [], 0.7760, 1.0),
        (3, 2, [], 0.5640, 1.0),
        (0, 5, [], 0.0000, 1.0),
        (0, 0, [], None, None),
        (3, 1, ["ProprietaryInternalDSL"], 0.7219, 0.80),
    ],
)
def test_required_skill_formula_examples_and_unresolved_skills(
    matched_count: int,
    missing_count: int,
    unresolved: list[str],
    expected_score: Optional[float],
    expected_res_rate: Optional[float],
) -> None:
    profile = _make_dummy_profile()
    job = _make_dummy_job()
    matched = [SkillMatchItem(skill_id=i + 1, name=f"SkillM{i}") for i in range(matched_count)]
    missing = [SkillMatchItem(skill_id=100 + i, name=f"SkillG{i}") for i in range(missing_count)]
    skills = SkillMatchAnalysis(
        matched_required_skills=matched,
        missing_required_skills=missing,
        unresolved_job_skills=unresolved,
    )
    reqs = JobRequirementsData(
        job_category="backend",
        seniority="mid_level",
        experience_min_years=3,
        required_skills=[s.name for s in matched + missing] + unresolved,
    )
    breakdown, _, _, _, unknown_factors = compute_match_score_and_eligibility(
        profile=profile,
        job=job,
        requirements=reqs,
        skills=skills,
        role=RoleMatchAnalysis(
            profile_target_roles=["Backend Engineer"],
            matched_target_roles=["Backend Engineer"],
            job_title="Backend Engineer",
            status="aligned",
        ),
        experience=ExperienceMatchAnalysis(
            profile_years=5, job_min_years=3, status="meets_minimum", explanation="ok"
        ),
        seniority=SeniorityMatchAnalysis(
            profile_years=5, job_seniority="mid_level", status="aligned", explanation="ok"
        ),
        location=LocationMatchAnalysis(status="aligned", explanation="ok"),
        employment=EmploymentMatchAnalysis(status="aligned", explanation="ok"),
        education=EducationMatchAnalysis(status="meets_requirement", explanation="ok"),
        certification=CertificationMatchAnalysis(
            matched_certifications=["CKAD"], explanation="ok"
        ),
        has_profile_skills=True,
    )

    assert breakdown.base_weights == BASE_WEIGHTS
    assert sum(breakdown.base_weights.values()) == 100
    assert breakdown.component_scores["required_skills"] == expected_score
    assert breakdown.skill_resolution_rate == expected_res_rate
    if unresolved:
        assert any("unresolved" in f.lower() or "could not be resolved" in f.lower() for f in unknown_factors)


def test_cross_bucket_skill_overlap_precedence() -> None:
    profile = _make_dummy_profile()
    job = _make_dummy_job()
    python = SkillMatchItem(skill_id=1, name="Python")
    docker = SkillMatchItem(skill_id=2, name="Docker")
    k8s = SkillMatchItem(skill_id=3, name="Kubernetes")

    # Python appears in required AND preferred; Docker in preferred AND mentioned
    skills = SkillMatchAnalysis(
        matched_required_skills=[python],
        matched_preferred_skills=[python, docker],
        missing_preferred_skills=[k8s],
        matched_mentioned_skills=[docker],
    )
    breakdown, _, _, _, _ = compute_match_score_and_eligibility(
        profile=profile,
        job=job,
        requirements=JobRequirementsData(required_skills=["Python"], preferred_skills=["Python", "Docker", "Kubernetes"]),
        skills=skills,
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="aligned"),
        experience=ExperienceMatchAnalysis(profile_years=5, job_min_years=3, status="meets_minimum", explanation="ok"),
        seniority=SeniorityMatchAnalysis(status="aligned", explanation="ok"),
        location=LocationMatchAnalysis(status="aligned", explanation="ok"),
        employment=EmploymentMatchAnalysis(status="aligned", explanation="ok"),
        education=EducationMatchAnalysis(status="meets_requirement", explanation="ok"),
        certification=CertificationMatchAnalysis(matched_certifications=["CKAD"], explanation="ok"),
        has_profile_skills=True,
    )
    # Preferred should only count Docker (matched) and Kubernetes (missing) -> 1/2 = 0.50 (Python excluded from preferred)
    assert breakdown.component_scores["required_skills"] == 1.0
    assert breakdown.component_scores["preferred_skills"] == 0.5


@pytest.mark.parametrize(
    ("delta", "expected"),
    [
        (0.0, 1.00),
        (0.5, 0.60),
        (1.0, 0.60),
        (1.5, 0.35),
        (2.0, 0.35),
        (2.5, 0.10),
    ],
)
def test_fractional_experience_gap_scoring(delta: float, expected: float) -> None:
    assert score_experience_gap(delta) == expected


def test_all_scoring_dimensions_and_confidence_tiers() -> None:
    profile = _make_dummy_profile()
    job = _make_dummy_job()
    reqs = JobRequirementsData(
        job_category="backend",
        seniority="mid_level",
        experience_min_years=3,
        required_skills=["Python"],
        preferred_skills=["Docker"],
    )

    # High confidence: all 10 signals present, extraction completed, full skill resolution
    breakdown_high, elig_high, pos, neg, _ = compute_match_score_and_eligibility(
        profile=profile,
        job=job,
        requirements=reqs,
        skills=SkillMatchAnalysis(
            matched_required_skills=[SkillMatchItem(skill_id=1, name="Python")],
            matched_preferred_skills=[SkillMatchItem(skill_id=2, name="Docker")],
        ),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="aligned"),
        experience=ExperienceMatchAnalysis(profile_years=5, job_min_years=3, status="meets_minimum", explanation="ok"),
        seniority=SeniorityMatchAnalysis(status="aligned", explanation="ok"),
        location=LocationMatchAnalysis(status="aligned", explanation="ok"),
        employment=EmploymentMatchAnalysis(status="aligned", explanation="ok"),
        education=EducationMatchAnalysis(status="meets_requirement", explanation="ok"),
        certification=CertificationMatchAnalysis(matched_certifications=["CKAD"], explanation="ok"),
        has_profile_skills=True,
    )
    assert breakdown_high.match_score == 100.0
    assert breakdown_high.evidence_completeness == 1.0
    assert breakdown_high.confidence_tier == "high"
    assert elig_high.status == "likely_eligible"
    assert pos and not neg

    # Medium confidence: completeness between 0.50 and 0.79
    sparse_profile = _make_dummy_profile(
        years_of_experience=None,
        preferred_locations=[],
        remote_preference=None,
        education=[],
        search_preferences={},
    )
    breakdown_med, _, _, _, _ = compute_match_score_and_eligibility(
        profile=sparse_profile,
        job=job,
        requirements=reqs,
        skills=SkillMatchAnalysis(
            matched_required_skills=[SkillMatchItem(skill_id=1, name="Python")],
        ),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="aligned"),
        experience=ExperienceMatchAnalysis(status="unknown", explanation="unknown"),
        seniority=SeniorityMatchAnalysis(status="unknown", explanation="unknown"),
        location=LocationMatchAnalysis(status="unknown", explanation="unknown"),
        employment=EmploymentMatchAnalysis(status="unknown", explanation="unknown"),
        education=EducationMatchAnalysis(status="unknown", explanation="unknown"),
        certification=CertificationMatchAnalysis(explanation="none"),
        has_profile_skills=True,
    )
    assert breakdown_med.match_score == 100.0  # Strong score remains visible!
    assert 0.50 <= breakdown_med.evidence_completeness < 0.80
    assert breakdown_med.confidence_tier == "medium"

    # Low confidence: pending extraction but >= 20 active weight (e.g. role=15 + location=10 = 25)
    pending_job = _make_dummy_job(extraction_status="pending")
    breakdown_low, _, _, _, _ = compute_match_score_and_eligibility(
        profile=profile,
        job=pending_job,
        requirements=None,
        skills=SkillMatchAnalysis(),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="aligned"),
        experience=ExperienceMatchAnalysis(status="unknown", explanation="unknown"),
        seniority=SeniorityMatchAnalysis(status="unknown", explanation="unknown"),
        location=LocationMatchAnalysis(status="aligned", explanation="ok"),
        employment=EmploymentMatchAnalysis(status="aligned", explanation="ok"),
        education=EducationMatchAnalysis(status="unknown", explanation="unknown"),
        certification=CertificationMatchAnalysis(explanation="none"),
        has_profile_skills=True,
    )
    assert breakdown_low.match_score == 100.0
    assert breakdown_low.confidence_tier == "low"

    # Insufficient evidence: active weight < 20 (only employment_type = 4)
    breakdown_insuff, elig_insuff, _, _, _ = compute_match_score_and_eligibility(
        profile=sparse_profile,
        job=pending_job,
        requirements=None,
        skills=SkillMatchAnalysis(),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="unknown"),
        experience=ExperienceMatchAnalysis(status="unknown", explanation="unknown"),
        seniority=SeniorityMatchAnalysis(status="unknown", explanation="unknown"),
        location=LocationMatchAnalysis(status="unknown", explanation="unknown"),
        employment=EmploymentMatchAnalysis(status="aligned", explanation="ok"),
        education=EducationMatchAnalysis(status="unknown", explanation="unknown"),
        certification=CertificationMatchAnalysis(explanation="none"),
        has_profile_skills=False,
    )
    assert breakdown_insuff.match_score is None
    assert breakdown_insuff.confidence_tier == "insufficient"
    assert elig_insuff.status == "likely_eligible"  # employment_type satisfied, nothing unmet

    # All unknown eligibility -> insufficient_information
    _, elig_all_unknown, _, _, _ = compute_match_score_and_eligibility(
        profile=sparse_profile,
        job=pending_job,
        requirements=None,
        skills=SkillMatchAnalysis(),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="unknown"),
        experience=ExperienceMatchAnalysis(status="unknown", explanation="unknown"),
        seniority=SeniorityMatchAnalysis(status="unknown", explanation="unknown"),
        location=LocationMatchAnalysis(status="unknown", explanation="unknown"),
        employment=EmploymentMatchAnalysis(status="unknown", explanation="unknown"),
        education=EducationMatchAnalysis(status="unknown", explanation="unknown"),
        certification=CertificationMatchAnalysis(explanation="none"),
        has_profile_skills=False,
    )
    assert elig_all_unknown.status == "insufficient_information"


def test_conservative_eligibility_and_end_to_end_persistence(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    # Junior profile missing cert metadata and below min years -> potential_concern, NOT likely_ineligible
    junior = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Junior",
            "full_name": "Harsh",
            "years_of_experience": 1,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
            "search_preferences": {"job_types": ["full-time"], "certifications": []},
        },
    ).json()
    client.post(f"/api/v1/profiles/{junior['id']}/skills", json={"name": "Python", "category": "programming_language"})

    strong = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Senior",
            "full_name": "Harsh",
            "years_of_experience": 6,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
            "search_preferences": {
                "job_types": ["full-time"],
                "certifications": ["Certified Kubernetes Application Developer (CKAD)"],
            },
        },
    ).json()
    client.post(f"/api/v1/profiles/{strong['id']}/skills", json={"name": "Python", "category": "programming_language"})

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "description": (
                "Requirements:\n"
                "- 5+ years of backend engineering experience.\n"
                "- Python required.\n"
                "- Certified Kubernetes Application Developer (CKAD).\n"
                + ("Additional backend platform details. " * 6)
            ),
            "url": "https://acme.example/stage-452-e2e",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")

    res_junior = client.post(f"/api/v1/profiles/{junior['id']}/jobs/{job['id']}/match").json()
    res_strong = client.post(f"/api/v1/profiles/{strong['id']}/jobs/{job['id']}/match").json()

    assert res_junior["eligibility_assessment"]["status"] == "potential_concern"
    assert res_strong["eligibility_assessment"]["status"] == "likely_eligible"
    assert res_strong["match_score"] > res_junior["match_score"]

    # Verify DB persistence: match_score, priority_score, and priority_rank populated
    rows = db_session.scalars(select(JobMatch).where(JobMatch.job_id == job["id"])).all()
    assert len(rows) == 2
    for row in rows:
        assert row.match_score is not None
        assert row.priority_score is not None
        assert row.priority_rank == 1
        assert row.match_details is not None
        assert "score_breakdown" in row.match_details
        assert "eligibility_assessment" in row.match_details

    # Re-evaluating updates idempotently and staleness restores on re-eval
    update_resp = client.put(
        f"/api/v1/profiles/{junior['id']}", json={"years_of_experience": 6}
    )
    assert update_resp.status_code == 200
    stale_get = client.get(f"/api/v1/profiles/{junior['id']}/jobs/{job['id']}/match").json()
    assert stale_get["is_current"] is False

    refreshed = client.post(f"/api/v1/profiles/{junior['id']}/jobs/{job['id']}/match").json()
    assert refreshed["is_current"] is True
    assert refreshed["match_score"] > res_junior["match_score"]


def test_confidence_boundaries_and_exact_dynamic_normalization() -> None:
    # Active weight 19 -> insufficient; 20 -> low/medium/high
    assert (
        compute_confidence_tier(
            active_weight=19,
            extraction_status="completed",
            evidence_completeness=1.0,
            skill_resolution_rate=1.0,
        )
        == "insufficient"
    )
    assert (
        compute_confidence_tier(
            active_weight=20,
            extraction_status="completed",
            evidence_completeness=0.80,
            skill_resolution_rate=0.75,
        )
        == "high"
    )
    # Completeness boundaries: 0.49 -> low, 0.50 -> medium, 0.79 -> medium, 0.80 -> high
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.49,
            skill_resolution_rate=1.0,
        )
        == "low"
    )
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.50,
            skill_resolution_rate=1.0,
        )
        == "medium"
    )
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.79,
            skill_resolution_rate=1.0,
        )
        == "medium"
    )
    # Skill resolution boundaries: 0.49 -> low, 0.50 -> medium, 0.74 -> medium, 0.75 -> high
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.90,
            skill_resolution_rate=0.49,
        )
        == "low"
    )
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.90,
            skill_resolution_rate=0.50,
        )
        == "medium"
    )
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.90,
            skill_resolution_rate=0.74,
        )
        == "medium"
    )
    assert (
        compute_confidence_tier(
            active_weight=50,
            extraction_status="completed",
            evidence_completeness=0.90,
            skill_resolution_rate=0.75,
        )
        == "high"
    )

    # Independent numerical verification of dynamic normalization + seniority overlap reduction:
    # required_skills=0.7760 (w=35), role=0.60 (w=15), exp=0.60 (w=12),
    # seniority=0.30 (w=4 due to below_minimum + potentially_underqualified), location=0.55 (w=10)
    # Total active weight = 76; weighted sum = 27.16 + 9.00 + 7.20 + 1.20 + 5.50 = 50.06
    # Expected score = round(50.06 / 76 * 100, 2) = 65.87
    profile = _make_dummy_profile(years_of_experience=2, education=[], search_preferences={})
    job = _make_dummy_job(employment_type="unknown")
    matched = [SkillMatchItem(skill_id=i + 1, name=f"Req{i}") for i in range(4)]
    missing = [SkillMatchItem(skill_id=50, name="ReqMissing")]
    breakdown, elig, _, _, _ = compute_match_score_and_eligibility(
        profile=profile,
        job=job,
        requirements=JobRequirementsData(
            required_skills=[s.name for s in matched + missing],
            experience_min_years=3,
            seniority="mid_level",
        ),
        skills=SkillMatchAnalysis(matched_required_skills=matched, missing_required_skills=missing),
        role=RoleMatchAnalysis(job_title="Backend Engineer", status="partially_aligned"),
        experience=ExperienceMatchAnalysis(
            profile_years=2, job_min_years=3, status="below_minimum", explanation="1 yr below"
        ),
        seniority=SeniorityMatchAnalysis(
            profile_years=2, job_seniority="mid_level", status="potentially_underqualified", explanation="under"
        ),
        location=LocationMatchAnalysis(status="partially_aligned", explanation="hybrid"),
        employment=EmploymentMatchAnalysis(status="unknown", explanation="unknown"),
        education=EducationMatchAnalysis(status="unknown", explanation="unknown"),
        certification=CertificationMatchAnalysis(explanation="none"),
        has_profile_skills=True,
    )
    assert breakdown.match_score == 65.87
    assert round(sum(breakdown.normalized_weights.values()), 2) == 100.0
    assert elig.status == "potential_concern"
