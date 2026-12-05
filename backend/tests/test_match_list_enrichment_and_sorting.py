from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job
from app.models.match import JobMatch
from app.models.user import UserProfile
from app.services.profile_job_matching_service import MATCHING_VERSION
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


def test_job_summary_populated_across_all_match_endpoints(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend",
            "full_name": "Harsh",
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
        },
    ).json()

    posted = datetime(2026, 6, 10, 12, 0, 0, tzinfo=timezone.utc).isoformat()
    job1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme Corp",
            "location": "Remote",
            "remote_type": "remote",
            "url": "https://acme.example/job-1",
            "posted_at": posted,
            "description": "Requirements:\n- Python required.\n" + ("Details. " * 25),
        },
    ).json()
    job2 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Beta Inc",
            "location": "Remote",
            "remote_type": "remote",
            "url": "https://beta.example/job-2",
            "posted_at": posted,
            "description": "Requirements:\n- Go required.\n" + ("Details. " * 25),
        },
    ).json()
    client.post(f"/api/v1/jobs/{job1['id']}/extract-requirements")

    # 1. Single POST
    post_res = client.post(
        f"/api/v1/profiles/{profile['id']}/jobs/{job1['id']}/match"
    ).json()
    assert post_res["job_summary"]["company"] == "Acme Corp"
    assert post_res["job_summary"]["url"] == "https://acme.example/job-1"
    assert post_res["job_summary"]["posted_at"] is not None
    assert post_res["job_summary"]["status"] == "active"
    assert post_res["job_summary"]["extraction_status"] == "completed"

    # 2. Single GET
    get_res = client.get(
        f"/api/v1/profiles/{profile['id']}/jobs/{job1['id']}/match"
    ).json()
    assert get_res["job_summary"] == post_res["job_summary"]

    # 3. Batch POST (evaluates job2 which is pending extraction)
    batch_res = client.post(
        f"/api/v1/profiles/{profile['id']}/matches/evaluate-batch",
        json={"limit": 10, "force": False},
    ).json()
    assert batch_res["processed_count"] == 1
    assert batch_res["results"][0]["job_summary"]["company"] == "Beta Inc"
    assert batch_res["results"][0]["job_summary"]["extraction_status"] == "pending"

    # 4. List GET (verify no N+1 queries for job_summary)
    executed_sql: list[str] = []

    def _count_queries(conn, cursor, statement, parameters, context, executemany):  # type: ignore[no-untyped-def]
        if statement.lstrip().upper().startswith("SELECT"):
            executed_sql.append(statement)

    event.listen(engine, "before_cursor_execute", _count_queries)
    try:
        list_res = client.get(f"/api/v1/profiles/{profile['id']}/matches").json()
    finally:
        event.remove(engine, "before_cursor_execute", _count_queries)

    assert list_res["total"] == 2
    assert all(item["job_summary"] is not None for item in list_res["items"])
    # Expect: profile lookup + count + joinedload JobMatch+Job = 3 SELECTs (constant, not N+1)
    assert len(executed_sql) <= 4


def test_list_matches_sorting_nulls_pagination_and_validation(
    client: TestClient, db_session: Session
) -> None:
    profile = UserProfile(profile_name="SortProfile", full_name="Harsh")
    db_session.add(profile)
    db_session.flush()

    jobs = [
        Job(
            dedup_hash=f"sort-{i}" + "0" * 57,
            title=f"Role {i}",
            company=f"Company {i}",
            status="active",
        )
        for i in range(4)
    ]
    db_session.add_all(jobs)
    db_session.flush()

    base_time = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)

    def _make_details(job: Job, score: object) -> dict:
        return {
            "profile_id": profile.id,
            "job_id": job.id,
            "evaluated_at": base_time.isoformat(),
            "matching_version": MATCHING_VERSION,
            "is_current": True,
            "match_score": score,
            "skill_analysis": {},
            "role_analysis": {"job_title": job.title, "status": "aligned"},
            "experience_analysis": {"status": "unknown", "explanation": "ok"},
            "seniority_analysis": {"status": "unknown", "explanation": "ok"},
            "location_analysis": {"status": "unknown", "explanation": "ok"},
            "employment_analysis": {"status": "unknown", "explanation": "ok"},
            "education_analysis": {"status": "unknown", "explanation": "ok"},
            "certification_analysis": {"explanation": "ok"},
            "data_quality": {},
            "evidence_summary": {},
        }

    # j0: evaluated earliest, match=95, priority_rank=2, priority_score=80
    # j1: evaluated middle, match=70, priority_rank=1, priority_score=90
    # j2: evaluated latest, match=None, priority_rank=None, priority_score=None
    # j3: evaluated 2nd, match=85, priority_rank=None, priority_score=0.0 (suppressed)
    rows = [
        JobMatch(
            profile_id=profile.id,
            job_id=jobs[0].id,
            match_score=95.0,
            priority_score=80.0,
            priority_rank=2,
            matching_version=MATCHING_VERSION,
            evaluated_at=base_time + timedelta(minutes=1),
            is_stale=False,
            match_details=_make_details(jobs[0], 95.0),
        ),
        JobMatch(
            profile_id=profile.id,
            job_id=jobs[1].id,
            match_score=70.0,
            priority_score=90.0,
            priority_rank=1,
            matching_version=MATCHING_VERSION,
            evaluated_at=base_time + timedelta(minutes=2),
            is_stale=False,
            match_details=_make_details(jobs[1], 70.0),
        ),
        JobMatch(
            profile_id=profile.id,
            job_id=jobs[2].id,
            match_score=None,
            priority_score=None,
            priority_rank=None,
            matching_version=MATCHING_VERSION,
            evaluated_at=base_time + timedelta(minutes=4),
            is_stale=False,
            match_details=_make_details(jobs[2], None),
        ),
        JobMatch(
            profile_id=profile.id,
            job_id=jobs[3].id,
            match_score=85.0,
            priority_score=0.0,
            priority_rank=None,
            matching_version=MATCHING_VERSION,
            evaluated_at=base_time + timedelta(minutes=3),
            is_stale=False,
            match_details=_make_details(jobs[3], 85.0),
        ),
    ]
    db_session.add_all(rows)
    db_session.flush()

    # Default (omitted sort_by) -> evaluated_at DESC: j2, j3, j1, j0
    default_res = client.get(f"/api/v1/profiles/{profile.id}/matches").json()
    assert [i["job_id"] for i in default_res["items"]] == [
        jobs[2].id,
        jobs[3].id,
        jobs[1].id,
        jobs[0].id,
    ]

    # sort_by=priority -> rank 1 (j1), rank 2 (j0), null rank priority 0 (j3), null priority (j2)
    prio_res = client.get(
        f"/api/v1/profiles/{profile.id}/matches?sort_by=priority"
    ).json()
    assert [i["job_id"] for i in prio_res["items"]] == [
        jobs[1].id,
        jobs[0].id,
        jobs[3].id,
        jobs[2].id,
    ]

    # sort_by=match -> 95 (j0), 85 (j3), 70 (j1), None (j2)
    match_res = client.get(
        f"/api/v1/profiles/{profile.id}/matches?sort_by=match"
    ).json()
    assert [i["job_id"] for i in match_res["items"]] == [
        jobs[0].id,
        jobs[3].id,
        jobs[1].id,
        jobs[2].id,
    ]

    # Pagination after sorting (limit=2, offset=1 on match sort -> j3, j1)
    page_res = client.get(
        f"/api/v1/profiles/{profile.id}/matches?sort_by=match&limit=2&offset=1"
    ).json()
    assert page_res["total"] == 4
    assert [i["job_id"] for i in page_res["items"]] == [jobs[3].id, jobs[1].id]

    # Invalid sort_by -> 422
    bad_res = client.get(
        f"/api/v1/profiles/{profile.id}/matches?sort_by=invalid_mode"
    )
    assert bad_res.status_code == 422
