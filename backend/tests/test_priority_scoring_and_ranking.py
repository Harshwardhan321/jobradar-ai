from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job
from app.models.match import Application, JobMatch
from app.models.user import UserProfile
from app.schemas.match import EligibilityStatus
from app.services.priority_scoring_service import (
    RANKING_VERSION,
    compute_freshness,
    compute_priority_score,
    refresh_profile_priority_ranks,
)
from app.services.profile_job_matching_service import (
    MATCHING_VERSION,
    evaluate_and_persist_match,
    mark_profile_job_match_stale,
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


def _dummy_job(**kwargs: object) -> Job:
    defaults = dict(
        id=1,
        dedup_hash="a" * 64,
        title="Backend Engineer",
        company="Acme",
        status="active",
    )
    defaults.update(kwargs)
    return Job(**defaults)  # type: ignore[arg-type]


def test_freshness_boundaries_and_invalid_dates() -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)

    assert compute_freshness(None, now_utc=now) == ("unknown", None, None)
    # Future > 24h -> unknown
    assert compute_freshness(now + timedelta(hours=25), now_utc=now) == (
        "unknown",
        None,
        None,
    )
    # Future within 24h -> clamped to 0.0
    assert compute_freshness(now + timedelta(hours=12), now_utc=now) == (
        "known",
        0.0,
        1.00,
    )
    # Older than 3650 days -> unknown
    assert compute_freshness(now - timedelta(days=3651), now_utc=now) == (
        "unknown",
        None,
        None,
    )
    # Exact 3650 days -> known (>30 -> 0.00)
    assert compute_freshness(now - timedelta(days=3650), now_utc=now) == (
        "known",
        3650.0,
        0.00,
    )

    assert compute_freshness(now, now_utc=now) == ("known", 0.0, 1.00)
    assert compute_freshness(now - timedelta(days=3), now_utc=now) == ("known", 3.0, 1.00)
    assert compute_freshness(now - timedelta(days=4), now_utc=now) == ("known", 4.0, 0.80)
    assert compute_freshness(now - timedelta(days=7), now_utc=now) == ("known", 7.0, 0.80)
    assert compute_freshness(now - timedelta(days=8), now_utc=now) == ("known", 8.0, 0.55)
    assert compute_freshness(now - timedelta(days=14), now_utc=now) == ("known", 14.0, 0.55)
    assert compute_freshness(now - timedelta(days=15), now_utc=now) == ("known", 15.0, 0.25)
    assert compute_freshness(now - timedelta(days=30), now_utc=now) == ("known", 30.0, 0.25)
    assert compute_freshness(now - timedelta(days=31), now_utc=now) == ("known", 31.0, 0.00)


@pytest.mark.parametrize(
    ("eligibility", "expected_mult", "expected_priority"),
    [
        ("likely_eligible", 1.00, 91.50),
        ("insufficient_information", 0.90, 82.35),
        ("potential_concern", 0.80, 73.20),
        ("likely_ineligible", 0.30, 27.45),
    ],
)
def test_eligibility_multipliers_and_unknown_freshness_normalization(
    eligibility: EligibilityStatus,
    expected_mult: float,
    expected_priority: float,
) -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    recent_job = _dummy_job(posted_at=now - timedelta(days=2))
    factors = compute_priority_score(
        job=recent_job,
        match_score=90.0,
        eligibility_status=eligibility,
        application_status=None,
        now_utc=now,
    )
    assert factors.eligibility_multiplier == expected_mult
    assert factors.priority_score == expected_priority
    assert factors.action_state == "active"

    # Unknown freshness normalizes base_priority = match_score
    unknown_date_job = _dummy_job(posted_at=None)
    unk_factors = compute_priority_score(
        job=unknown_date_job,
        match_score=90.0,
        eligibility_status=eligibility,
        application_status=None,
        now_utc=now,
    )
    assert unk_factors.freshness_status == "unknown"
    assert unk_factors.base_priority == 90.0
    assert unk_factors.priority_score == round(90.0 * expected_mult, 2)


def test_saved_bonus_and_null_match_score() -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    job = _dummy_job(posted_at=now - timedelta(days=2))

    # Saved adds +2, clamped to 100.0
    saved = compute_priority_score(
        job=job,
        match_score=99.0,
        eligibility_status="likely_eligible",
        application_status="saved",
        now_utc=now,
    )
    assert saved.saved_bonus == 2.0
    assert saved.action_state == "saved"
    assert saved.priority_score == 100.0

    # Null match_score -> priority_score is None
    null_match = compute_priority_score(
        job=job,
        match_score=None,
        eligibility_status="insufficient_information",
        application_status=None,
        now_utc=now,
    )
    assert null_match.priority_score is None
    assert null_match.action_state == "insufficient_evidence"


@pytest.mark.parametrize(
    "app_status",
    ["applied", "interviewing", "offer", "rejected", "withdrawn", "archived"],
)
def test_application_lifecycle_suppression_statuses(app_status: str) -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    job = _dummy_job(posted_at=now - timedelta(days=1))
    factors = compute_priority_score(
        job=job,
        match_score=95.0,
        eligibility_status="likely_eligible",
        application_status=app_status,
        now_utc=now,
    )
    assert factors.priority_score == 0.0
    assert factors.action_state == "already_handled"
    assert factors.gate_reason == f"application_status:{app_status}"


def test_job_archived_and_expired_suppression() -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)
    for status in ("archived", "expired"):
        f = compute_priority_score(
            job=_dummy_job(status=status, posted_at=now),
            match_score=95.0,
            eligibility_status="likely_eligible",
            application_status=None,
            now_utc=now,
        )
        assert f.priority_score == 0.0
        assert f.action_state == "closed"
        assert f.gate_reason == f"job_status:{status}"

    past_exp = compute_priority_score(
        job=_dummy_job(status="active", expires_at=now - timedelta(minutes=1)),
        match_score=95.0,
        eligibility_status="likely_eligible",
        application_status=None,
        now_utc=now,
    )
    assert past_exp.priority_score == 0.0
    assert past_exp.action_state == "closed"
    assert past_exp.gate_reason == "job_expired"


def test_ranking_tie_breakers_exclusions_and_profile_isolation(
    db_session: Session,
) -> None:
    p1 = UserProfile(profile_name="P1", full_name="User 1")
    p2 = UserProfile(profile_name="P2", full_name="User 2")
    db_session.add_all([p1, p2])
    db_session.flush()

    jobs = [
        Job(dedup_hash=f"tie-{i}" + "0" * 58, title=f"Job {i}", company="Acme", status="active")
        for i in range(6)
    ]
    db_session.add_all(jobs)
    db_session.flush()

    t_old = datetime(2026, 6, 1, 12, 0, 0, tzinfo=timezone.utc)
    t_new = datetime(2026, 6, 10, 12, 0, 0, tzinfo=timezone.utc)

    def _rf(action_state: str = "active", version: str = RANKING_VERSION) -> dict:
        return {
            "priority_score": 80.0,
            "action_state": action_state,
            "freshness_status": "unknown",
            "saved_bonus": 0.0,
            "ranking_version": version,
            "ranked_at": t_new.isoformat(),
        }

    # m0: priority 90
    # m1: priority 80, match 85
    # m2: priority 80, match 80, evaluated t_new
    # m3: priority 80, match 80, evaluated t_old
    # m4: stale -> excluded (priority_rank=None)
    # m5: outdated matching_version -> excluded (priority_rank=None)
    m0 = JobMatch(profile_id=p1.id, job_id=jobs[0].id, match_score=88.0, priority_score=90.0, matching_version=MATCHING_VERSION, evaluated_at=t_old, is_stale=False, ranking_factors=_rf("saved"))
    m1 = JobMatch(profile_id=p1.id, job_id=jobs[1].id, match_score=85.0, priority_score=80.0, matching_version=MATCHING_VERSION, evaluated_at=t_old, is_stale=False, ranking_factors=_rf("active"))
    m2 = JobMatch(profile_id=p1.id, job_id=jobs[2].id, match_score=80.0, priority_score=80.0, matching_version=MATCHING_VERSION, evaluated_at=t_new, is_stale=False, ranking_factors=_rf("active"))
    m3 = JobMatch(profile_id=p1.id, job_id=jobs[3].id, match_score=80.0, priority_score=80.0, matching_version=MATCHING_VERSION, evaluated_at=t_old, is_stale=False, ranking_factors=_rf("active"))
    m4 = JobMatch(profile_id=p1.id, job_id=jobs[4].id, match_score=99.0, priority_score=99.0, matching_version=MATCHING_VERSION, evaluated_at=t_new, is_stale=True, priority_rank=1, ranking_factors=_rf("active"))
    m5 = JobMatch(profile_id=p1.id, job_id=jobs[5].id, match_score=99.0, priority_score=99.0, matching_version="0.9.0", evaluated_at=t_new, is_stale=False, priority_rank=2, ranking_factors=_rf("active"))

    # Profile 2 match should remain completely untouched
    p2_match = JobMatch(profile_id=p2.id, job_id=jobs[0].id, match_score=70.0, priority_score=70.0, priority_rank=7, matching_version=MATCHING_VERSION, evaluated_at=t_new, is_stale=False, ranking_factors=_rf("active"))

    db_session.add_all([m0, m1, m2, m3, m4, m5, p2_match])
    db_session.flush()

    refresh_profile_priority_ranks(db_session, p1.id, current_matching_version=MATCHING_VERSION)
    db_session.flush()

    assert m0.priority_rank == 1
    assert m1.priority_rank == 2
    assert m2.priority_rank == 3
    assert m3.priority_rank == 4
    assert m4.priority_rank is None
    assert m5.priority_rank is None
    assert p2_match.priority_rank == 7


def test_end_to_end_single_batch_suppression_and_staleness(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    p1 = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend",
            "full_name": "Harsh",
            "years_of_experience": 5,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
            "search_preferences": {"job_types": ["full-time"]},
        },
    ).json()
    client.post(f"/api/v1/profiles/{p1['id']}/skills", json={"name": "Python", "category": "programming_language"})

    p2 = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend 2",
            "full_name": "Harsh 2",
            "years_of_experience": 5,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
        },
    ).json()

    now = datetime.now(timezone.utc)
    j1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "FreshCo",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "posted_at": (now - timedelta(days=1)).isoformat(),
            "description": "Requirements:\n- 3+ years experience.\n- Python required.\n" + ("Details. " * 25),
            "url": "https://fresh.example/1",
        },
    ).json()
    j2 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "OldCo",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "posted_at": (now - timedelta(days=45)).isoformat(),
            "description": "Requirements:\n- 3+ years experience.\n- Python required.\n" + ("Details. " * 25),
            "url": "https://old.example/2",
        },
    ).json()
    client.post(f"/api/v1/jobs/{j1['id']}/extract-requirements")
    client.post(f"/api/v1/jobs/{j2['id']}/extract-requirements")

    # Batch evaluate p1
    batch = client.post(
        f"/api/v1/profiles/{p1['id']}/matches/evaluate-batch",
        json={"limit": 10, "force": False},
    ).json()
    assert batch["processed_count"] == 2
    by_id = {item["job_id"]: item for item in batch["results"]}
    assert by_id[j1["id"]]["priority_score"] > by_id[j2["id"]]["priority_score"]
    assert by_id[j1["id"]]["priority_rank"] == 1
    assert by_id[j2["id"]]["priority_rank"] == 2

    # Evaluate p2 on j1; p1 ranks unaffected
    res_p2 = client.post(f"/api/v1/profiles/{p2['id']}/jobs/{j1['id']}/match").json()
    assert res_p2["priority_rank"] == 1

    # Mark j1 as applied for p1, invalidate, and re-evaluate -> suppressed, match_score preserved, j2 becomes rank 1
    original_match_score = by_id[j1["id"]]["match_score"]
    db_session.add(Application(profile_id=p1["id"], job_id=j1["id"], status="applied"))
    mark_profile_job_match_stale(db_session, p1["id"], j1["id"])
    db_session.commit()

    stale_get = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    assert stale_get["is_current"] is False
    assert stale_get["priority_rank"] is None

    re_j1 = client.post(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    assert re_j1["priority_score"] == 0.0
    assert re_j1["priority_rank"] is None
    assert re_j1["ranking_factors"]["action_state"] == "already_handled"
    assert re_j1["match_score"] == original_match_score  # match_score preserved!
    assert re_j1["eligibility_assessment"] is not None

    get_j2 = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert get_j2["priority_rank"] == 1

    # Job status change to archived marks matches stale and clears priority_rank
    client.delete(f"/api/v1/jobs/{j2['id']}")
    get_j2_after = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert get_j2_after["is_current"] is False
    assert get_j2_after["priority_rank"] is None


def test_audit_edge_cases_precedence_empty_ranks_and_batch_failure(
    db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    now = datetime(2026, 6, 15, 12, 0, 0, tzinfo=timezone.utc)

    # expires_at == now -> closed; expires_at in future -> active
    eq_exp = compute_priority_score(
        job=_dummy_job(status="active", expires_at=now, posted_at=now),
        match_score=90.0,
        eligibility_status="likely_eligible",
        application_status=None,
        now_utc=now,
    )
    assert eq_exp.action_state == "closed"
    assert eq_exp.priority_score == 0.0

    future_exp = compute_priority_score(
        job=_dummy_job(status="active", expires_at=now + timedelta(hours=1), posted_at=now),
        match_score=90.0,
        eligibility_status="likely_eligible",
        application_status=None,
        now_utc=now,
    )
    assert future_exp.action_state == "active"
    assert future_exp.priority_score == 91.5

    # Precedence: closed + applied -> closed; closed + null match_score -> closed
    closed_and_applied = compute_priority_score(
        job=_dummy_job(status="archived"),
        match_score=90.0,
        eligibility_status="likely_eligible",
        application_status="applied",
        now_utc=now,
    )
    assert closed_and_applied.action_state == "closed"
    assert closed_and_applied.priority_score == 0.0

    closed_and_null = compute_priority_score(
        job=_dummy_job(status="expired"),
        match_score=None,
        eligibility_status="insufficient_information",
        application_status=None,
        now_utc=now,
    )
    assert closed_and_null.action_state == "closed"
    assert closed_and_null.priority_score == 0.0

    # Empty eligible set + repeated idempotent refresh
    p1 = UserProfile(
        profile_name="AuditP1",
        full_name="Harsh",
        target_roles=["Backend Engineer"],
        remote_preference="Remote",
    )
    p2 = UserProfile(profile_name="AuditP2", full_name="Harsh 2")
    db_session.add_all([p1, p2])
    db_session.flush()
    refresh_profile_priority_ranks(db_session, p1.id, current_matching_version=MATCHING_VERSION)
    refresh_profile_priority_ranks(db_session, p1.id, current_matching_version=MATCHING_VERSION)

    # Failed batch item does not corrupt other rankings
    j_ok = Job(
        dedup_hash="ok" + "0" * 62,
        title="Backend Engineer",
        company="A",
        remote_type="remote",
        status="active",
    )
    j_fail = Job(
        dedup_hash="fl" + "0" * 62,
        title="Backend Engineer",
        company="B",
        remote_type="remote",
        status="active",
    )
    db_session.add_all([j_ok, j_fail])
    db_session.flush()

    from app.schemas.match import BatchMatchRequest
    from app.services import profile_job_matching_service as pjm

    orig_eval = pjm.evaluate_and_persist_match

    def _flaky_eval(db: Session, profile: UserProfile, job: Job):  # type: ignore[no-untyped-def]
        if job.id == j_fail.id:
            raise RuntimeError("simulated failure")
        return orig_eval(db, profile, job)

    monkeypatch.setattr(pjm, "evaluate_and_persist_match", _flaky_eval)
    batch_res = pjm.evaluate_batch_for_profile(
        db_session, p1, BatchMatchRequest(limit=10, force=True)
    )
    assert batch_res.processed_count == 1
    assert batch_res.failed_count == 1
    assert batch_res.results[0].job_id == j_ok.id
    assert batch_res.results[0].priority_rank == 1
