from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job
from app.models.match import JobMatch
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


def test_skill_matching_non_interchangeability_and_buckets(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend Profile",
            "full_name": "Harsh",
            "years_of_experience": 5,
            "target_roles": ["Senior Backend Engineer"],
            "preferred_locations": ["San Francisco, CA"],
            "remote_preference": "Remote",
            "search_preferences": {"job_types": ["full-time"], "certifications": ["AWS Certified Solutions Architect"]},
            "education": [{"degree": "B.S.", "field_of_study": "Computer Science", "institution": "State U"}],
        },
    ).json()

    # Add Java, Spring, React, Postgres (alias -> PostgreSQL), and an unknown skill
    for s_name in ["Java", "Spring", "React", "Postgres", "CustomInternalTool"]:
        client.post(
            f"/api/v1/profiles/{profile['id']}/skills",
            json={"name": s_name, "category": "other"},
        )

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Senior Backend Engineer",
            "company": "Acme",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "description": (
                "We mention React Native and Docker in passing.\n\n"
                "Requirements:\n"
                "- 3-6 years of experience.\n"
                "- Must have JavaScript, Spring Boot, and PostgreSQL.\n"
                "- Bachelor's degree in Computer Science.\n"
                "- AWS Certified Solutions Architect.\n\n"
                "Preferred:\n"
                "- Nice to have: Kubernetes and Java.\n"
            ),
            "url": "https://acme.example/match-1",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")

    resp = client.post(f"/api/v1/profiles/{profile['id']}/jobs/{job['id']}/match")
    assert resp.status_code == 200
    data = resp.json()

    skills = data["skill_analysis"]
    matched_req = {s["name"] for s in skills["matched_required_skills"]}
    missing_req = {s["name"] for s in skills["missing_required_skills"]}
    matched_pref = {s["name"] for s in skills["matched_preferred_skills"]}
    missing_pref = {s["name"] for s in skills["missing_preferred_skills"]}
    unmatched_ment = {s["name"] for s in skills["unmatched_mentioned_skills"]}

    # Postgres alias matched PostgreSQL
    assert "PostgreSQL" in matched_req
    # Java != JavaScript; Spring != Spring Boot
    assert "JavaScript" in missing_req
    assert "Spring Boot" in missing_req
    # Java matched preferred
    assert "Java" in matched_pref
    assert "Kubernetes" in missing_pref
    # React != React Native
    assert "React Native" in unmatched_ment
    assert "CustomInternalTool" not in (
        matched_req | missing_req | matched_pref | missing_pref | unmatched_ment
    )

    assert data["role_analysis"]["status"] == "aligned"
    assert data["experience_analysis"]["status"] == "within_range"
    assert data["seniority_analysis"]["status"] == "aligned"
    assert data["location_analysis"]["status"] == "aligned"
    assert data["employment_analysis"]["status"] == "aligned"
    assert data["education_analysis"]["status"] == "meets_requirement"
    assert data["certification_analysis"]["matched_certifications"] == [
        "AWS Certified Solutions Architect"
    ]


def test_experience_seniority_preferences_and_missing_data_edges(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    minimal_profile = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Minimal", "full_name": "Harsh"},
    ).json()
    senior_profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Overqualified",
            "full_name": "Harsh",
            "years_of_experience": 12,
            "remote_preference": "Remote",
            "preferred_locations": ["Austin, TX"],
            "search_preferences": {"job_types": ["contract"]},
            "education": [{"degree": "B.S.", "institution": "State U"}],
        },
    ).json()

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Mid-Level Backend Engineer",
            "company": "Beta",
            "location": "New York, NY",
            "remote_type": "onsite",
            "employment_type": "full-time",
            "description": "Requirements:\n- 2-5 years of experience.\n- Ph.D. required.",
            "url": "https://beta.example/match-2",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")

    # Minimal profile -> unknown (not failure) for missing inputs
    min_res = client.post(
        f"/api/v1/profiles/{minimal_profile['id']}/jobs/{job['id']}/match"
    ).json()
    assert min_res["experience_analysis"]["status"] == "unknown"
    assert min_res["seniority_analysis"]["status"] == "unknown"
    assert min_res["location_analysis"]["status"] == "unknown"
    assert min_res["employment_analysis"]["status"] == "unknown"
    assert min_res["education_analysis"]["status"] == "unknown"
    assert min_res["certification_analysis"]["unknown_certifications"] == []

    # Senior profile against mid-level onsite full-time PhD job
    sen_res = client.post(
        f"/api/v1/profiles/{senior_profile['id']}/jobs/{job['id']}/match"
    ).json()
    assert sen_res["experience_analysis"]["status"] == "above_range"
    assert sen_res["seniority_analysis"]["status"] == "potentially_overqualified"
    assert sen_res["location_analysis"]["status"] == "not_aligned"
    assert sen_res["employment_analysis"]["status"] == "not_aligned"
    assert sen_res["education_analysis"]["status"] == "does_not_meet_requirement"


def test_multi_profile_isolation_persistence_staleness_and_no_scores(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    p_a = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Python Profile", "full_name": "Harsh", "years_of_experience": 5},
    ).json()
    p_b = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Frontend Profile", "full_name": "Harsh", "years_of_experience": 1},
    ).json()

    client.post(
        f"/api/v1/profiles/{p_a['id']}/skills",
        json={"name": "Python", "category": "programming_language"},
    )
    client.post(
        f"/api/v1/profiles/{p_b['id']}/skills",
        json={"name": "React", "category": "frontend"},
    )

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "description": "Requirements:\n- 3+ years of experience.\n- Python required.",
            "url": "https://acme.example/isolation-job",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")

    res_a = client.post(f"/api/v1/profiles/{p_a['id']}/jobs/{job['id']}/match").json()
    res_b = client.post(f"/api/v1/profiles/{p_b['id']}/jobs/{job['id']}/match").json()

    # Profile A matched Python & meets minimum; Profile B missed Python & below minimum
    assert [s["name"] for s in res_a["skill_analysis"]["matched_required_skills"]] == ["Python"]
    assert res_a["experience_analysis"]["status"] == "meets_minimum"

    assert res_b["skill_analysis"]["matched_required_skills"] == []
    assert [s["name"] for s in res_b["skill_analysis"]["missing_required_skills"]] == ["Python"]
    assert res_b["experience_analysis"]["status"] == "below_minimum"

    # Re-evaluation updates existing JobMatch row rather than creating a duplicate
    client.post(f"/api/v1/profiles/{p_a['id']}/jobs/{job['id']}/match")
    rows = db_session.scalars(
        select(JobMatch).where(JobMatch.job_id == job["id"])
    ).all()
    assert len(rows) == 2  # Exactly one for p_a, one for p_b
    for row in rows:
        assert row.match_score is not None
        assert 0.0 <= row.match_score <= 100.0
        assert row.priority_score is not None
        assert row.priority_rank == 1

    # Profile A match list only returns Profile A's matches
    list_a = client.get(f"/api/v1/profiles/{p_a['id']}/matches").json()
    assert list_a["total"] == 1
    assert list_a["items"][0]["profile_id"] == p_a["id"]

    # Adding a skill to Profile A marks Profile A's match stale (and NOT Profile B's)
    client.post(
        f"/api/v1/profiles/{p_a['id']}/skills",
        json={"name": "FastAPI", "category": "backend"},
    )
    get_a = client.get(f"/api/v1/profiles/{p_a['id']}/jobs/{job['id']}/match").json()
    get_b = client.get(f"/api/v1/profiles/{p_b['id']}/jobs/{job['id']}/match").json()
    assert get_a["is_current"] is False
    assert get_b["is_current"] is True

    # Batch evaluation re-evaluates stale match for Profile A
    batch = client.post(
        f"/api/v1/profiles/{p_a['id']}/matches/evaluate-batch",
        json={"limit": 10, "force": False},
    ).json()
    assert batch["processed_count"] == 1
    assert client.get(f"/api/v1/profiles/{p_a['id']}/jobs/{job['id']}/match").json()["is_current"] is True

    # 404 checks
    assert client.post(f"/api/v1/profiles/999999/jobs/{job['id']}/match").status_code == 404
    assert client.post(f"/api/v1/profiles/{p_a['id']}/jobs/999999/match").status_code == 404
    assert client.get(f"/api/v1/profiles/{p_a['id']}/matches/").status_code == 200


def test_pending_extraction_does_not_report_missing_skills_and_exact_exp_bounds(
    client: TestClient,
) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Boundary Profile", "full_name": "Harsh", "years_of_experience": 5},
    ).json()

    # Job with extraction_status="pending"
    pending_job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "description": "Requirements: 2-5 years of experience. Python and Go.",
            "url": "https://acme.example/pending-match",
        },
    ).json()

    pending_res = client.post(
        f"/api/v1/profiles/{profile['id']}/jobs/{pending_job['id']}/match"
    ).json()
    assert pending_res["skill_analysis"]["missing_required_skills"] == []
    assert pending_res["skill_analysis"]["matched_required_skills"] == []
    assert "extracted_requirements" in pending_res["data_quality"]["missing_job_inputs"]

    # After extraction, years == max (5 == 5) -> within_range
    client.post(f"/api/v1/jobs/{pending_job['id']}/extract-requirements")
    extracted_res = client.post(
        f"/api/v1/profiles/{profile['id']}/jobs/{pending_job['id']}/match"
    ).json()
    assert extracted_res["experience_analysis"]["status"] == "within_range"


def test_staleness_paths_and_batch_limits_and_isolation(
    client: TestClient,
) -> None:
    p1 = client.post(
        "/api/v1/profiles",
        json={"profile_name": "P1", "full_name": "Harsh", "years_of_experience": 4},
    ).json()
    p2 = client.post(
        "/api/v1/profiles",
        json={"profile_name": "P2", "full_name": "Harsh", "years_of_experience": 4},
    ).json()

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "description": "Requirements: Python.",
            "url": "https://acme.example/stale-check",
        },
    ).json()
    client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")

    client.post(f"/api/v1/profiles/{p1['id']}/jobs/{job['id']}/match")
    client.post(f"/api/v1/profiles/{p2['id']}/jobs/{job['id']}/match")

    # Profile target_roles update marks only p1 stale
    client.put(f"/api/v1/profiles/{p1['id']}", json={"target_roles": ["Backend Engineer"]})
    assert client.get(f"/api/v1/profiles/{p1['id']}/jobs/{job['id']}/match").json()["is_current"] is False
    assert client.get(f"/api/v1/profiles/{p2['id']}/jobs/{job['id']}/match").json()["is_current"] is True

    # Re-evaluate p1 -> current again
    assert client.post(f"/api/v1/profiles/{p1['id']}/jobs/{job['id']}/match").json()["is_current"] is True

    # Job location update marks both p1 and p2 stale
    client.put(f"/api/v1/jobs/{job['id']}", json={"location": "New York, NY"})
    assert client.get(f"/api/v1/profiles/{p1['id']}/jobs/{job['id']}/match").json()["is_current"] is False
    assert client.get(f"/api/v1/profiles/{p2['id']}/jobs/{job['id']}/match").json()["is_current"] is False

    # Batch limit > 50 rejected (422)
    assert (
        client.post(
            f"/api/v1/profiles/{p1['id']}/matches/evaluate-batch",
            json={"limit": 51},
        ).status_code
        == 422
    )

    # Pagination bounds on GET /matches
    assert client.get(f"/api/v1/profiles/{p1['id']}/matches?limit=101").status_code == 422
