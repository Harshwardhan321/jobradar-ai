from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.match import Application, JobMatch
from app.services import application_service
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


def _create_profile_and_jobs(client: TestClient, db_session: Session):
    seed_skill_taxonomy(db_session)
    p1 = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend P1",
            "full_name": "Harsh",
            "years_of_experience": 5,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
            "search_preferences": {"job_types": ["full-time"]},
        },
    ).json()
    p2 = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Backend P2",
            "full_name": "Harsh 2",
            "years_of_experience": 5,
            "target_roles": ["Backend Engineer"],
            "remote_preference": "Remote",
        },
    ).json()
    client.post(
        f"/api/v1/profiles/{p1['id']}/skills",
        json={"name": "Python", "category": "programming_language"},
    )
    client.post(
        f"/api/v1/profiles/{p2['id']}/skills",
        json={"name": "Python", "category": "programming_language"},
    )

    now = datetime.now(timezone.utc)
    j1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "AlphaCo",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "posted_at": (now - timedelta(days=1)).isoformat(),
            "url": "https://alpha.example/1",
            "description": "Requirements:\n- 3+ years.\n- Python required.\n" + ("Detail. " * 25),
        },
    ).json()
    j2 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "BetaCo",
            "location": "Remote",
            "remote_type": "remote",
            "employment_type": "full-time",
            "posted_at": (now - timedelta(days=10)).isoformat(),
            "url": "https://beta.example/2",
            "description": "Requirements:\n- 3+ years.\n- Python required.\n" + ("Detail. " * 25),
        },
    ).json()
    client.post(f"/api/v1/jobs/{j1['id']}/extract-requirements")
    client.post(f"/api/v1/jobs/{j2['id']}/extract-requirements")
    return p1, p2, j1, j2


@pytest.mark.parametrize(
    "status_val",
    ["saved", "applied", "interviewing", "offer", "rejected", "withdrawn", "archived"],
)
def test_all_valid_statuses_and_applied_at_on_create(
    client: TestClient, db_session: Session, status_val: str
) -> None:
    p1, _, j1, _ = _create_profile_and_jobs(client, db_session)
    resp = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j1["id"], "status": status_val, "notes": "Initial note"},
    )
    assert resp.status_code == 201
    data = resp.json()
    assert data["status"] == status_val
    assert data["notes"] == "Initial note"
    assert data["job_summary"]["title"] == "Backend Engineer"
    assert data["job_summary"]["company"] == "AlphaCo"
    assert data["job_summary"]["url"] == "https://alpha.example/1"
    if status_val in ("applied", "interviewing", "offer"):
        assert data["applied_at"] is not None
    else:
        assert data["applied_at"] is None


def test_validation_404_409_422_and_profile_isolation(
    client: TestClient, db_session: Session
) -> None:
    p1, p2, j1, j2 = _create_profile_and_jobs(client, db_session)

    # Invalid status -> 422
    assert (
        client.post(
            f"/api/v1/profiles/{p1['id']}/applications",
            json={"job_id": j1["id"], "status": "bogus"},
        ).status_code
        == 422
    )
    # Missing profile or job -> 404
    assert (
        client.post(
            "/api/v1/profiles/999999/applications",
            json={"job_id": j1["id"], "status": "saved"},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/profiles/{p1['id']}/applications",
            json={"job_id": 999999, "status": "saved"},
        ).status_code
        == 404
    )

    created = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j1["id"], "status": "saved"},
    )
    assert created.status_code == 201
    app_id = created.json()["id"]

    # Duplicate (profile_id, job_id) -> 409
    assert (
        client.post(
            f"/api/v1/profiles/{p1['id']}/applications",
            json={"job_id": j1["id"], "status": "applied"},
        ).status_code
        == 409
    )

    # Cross-profile isolation: p2 cannot get, patch, or delete p1's application -> 404
    assert client.get(f"/api/v1/profiles/{p2['id']}/applications/{app_id}").status_code == 404
    assert (
        client.patch(
            f"/api/v1/profiles/{p2['id']}/applications/{app_id}",
            json={"status": "applied"},
        ).status_code
        == 404
    )
    assert client.delete(f"/api/v1/profiles/{p2['id']}/applications/{app_id}").status_code == 404

    # Status filtering and pagination
    client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j2["id"], "status": "applied"},
    )
    all_p1 = client.get(f"/api/v1/profiles/{p1['id']}/applications").json()
    assert all_p1["total"] == 2
    saved_only = client.get(f"/api/v1/profiles/{p1['id']}/applications?status=saved").json()
    assert saved_only["total"] == 1
    assert saved_only["items"][0]["job_id"] == j1["id"]

    page = client.get(f"/api/v1/profiles/{p1['id']}/applications?limit=1&offset=1").json()
    assert page["total"] == 2
    assert len(page["items"]) == 1
    assert client.get(f"/api/v1/profiles/{p1['id']}/applications?limit=101").status_code == 422


def test_flexible_transitions_applied_at_and_priority_synchronization(
    client: TestClient, db_session: Session
) -> None:
    p1, p2, j1, j2 = _create_profile_and_jobs(client, db_session)

    # Evaluate matches for p1 and p2 first
    client.post(f"/api/v1/profiles/{p1['id']}/matches/evaluate-batch", json={"limit": 10})
    m2_p2_before = client.post(f"/api/v1/profiles/{p2['id']}/jobs/{j1['id']}/match").json()
    assert m2_p2_before["priority_rank"] == 1

    m1_before = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    m2_before = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert m1_before["priority_rank"] == 1
    assert m2_before["priority_rank"] == 2
    orig_match_score = m1_before["match_score"]
    orig_details = m1_before["score_breakdown"]

    # 1. Save j2 -> gets +2 bonus (still rank 2 or higher depending on score)
    app_j2 = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j2["id"], "status": "saved"},
    ).json()
    m2_saved = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert m2_saved["ranking_factors"]["action_state"] == "saved"
    assert m2_saved["ranking_factors"]["saved_bonus"] == 2.0
    assert m2_saved["priority_score"] == min(100.0, round(m2_before["priority_score"] + 2.0, 2))
    assert m2_saved["is_current"] is True

    # 2. Mark j1 applied -> suppressed (priority=0, rank=None), match_score & details preserved, j2 becomes rank 1!
    app_j1 = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j1["id"], "status": "applied", "notes": "Sent CV"},
    ).json()
    assert app_j1["applied_at"] is not None
    historical_applied_at = app_j1["applied_at"]

    m1_applied = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    m2_after = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert m1_applied["priority_score"] == 0.0
    assert m1_applied["priority_rank"] is None
    assert m1_applied["ranking_factors"]["action_state"] == "already_handled"
    assert m1_applied["match_score"] == orig_match_score
    assert m1_applied["score_breakdown"] == orig_details
    assert m2_after["priority_rank"] == 1

    # p2 untouched
    m2_p2_after = client.get(f"/api/v1/profiles/{p2['id']}/jobs/{j1['id']}/match").json()
    assert m2_p2_after["priority_rank"] == 1
    assert m2_p2_after["priority_score"] == m2_p2_before["priority_score"]

    # 3. Transition applied -> interviewing -> rejected -> reopen to saved (applied_at preserved!)
    upd1 = client.patch(
        f"/api/v1/profiles/{p1['id']}/applications/{app_j1['id']}",
        json={"status": "interviewing", "notes": "Phone screen"},
    ).json()
    assert upd1["status"] == "interviewing"
    assert upd1["applied_at"] == historical_applied_at

    upd2 = client.patch(
        f"/api/v1/profiles/{p1['id']}/applications/{app_j1['id']}",
        json={"status": "rejected"},
    ).json()
    assert upd2["applied_at"] == historical_applied_at

    reopened = client.patch(
        f"/api/v1/profiles/{p1['id']}/applications/{app_j1['id']}",
        json={"status": "saved"},
    ).json()
    assert reopened["status"] == "saved"
    assert reopened["applied_at"] == historical_applied_at
    m1_reopened = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    assert m1_reopened["ranking_factors"]["action_state"] == "saved"
    assert m1_reopened["priority_rank"] == 1

    # 4. Delete j1 application -> becomes untracked, priority recomputed without +2 bonus
    del_resp = client.delete(f"/api/v1/profiles/{p1['id']}/applications/{app_j1['id']}")
    assert del_resp.status_code == 204
    m1_untracked = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    assert m1_untracked["ranking_factors"]["action_state"] == "active"
    assert m1_untracked["ranking_factors"]["saved_bonus"] == 0.0
    assert m1_untracked["priority_rank"] == 1


def test_no_match_exists_and_stale_match_preserved_and_rollback(
    client: TestClient, db_session: Session, monkeypatch: pytest.MonkeyPatch
) -> None:
    p1, _, j1, j2 = _create_profile_and_jobs(client, db_session)

    # Case 1: No JobMatch exists yet -> Application persists cleanly, later match picks it up
    app_resp = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j1["id"], "status": "applied"},
    )
    assert app_resp.status_code == 201
    later_match = client.post(f"/api/v1/profiles/{p1['id']}/jobs/{j1['id']}/match").json()
    assert later_match["priority_score"] == 0.0
    assert later_match["ranking_factors"]["action_state"] == "already_handled"

    # Case 2: Already stale JobMatch remains stale & unranked after application mutation
    client.post(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match")
    client.put(f"/api/v1/profiles/{p1['id']}", json={"years_of_experience": 6})
    stale_before = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert stale_before["is_current"] is False

    app2 = client.post(
        f"/api/v1/profiles/{p1['id']}/applications",
        json={"job_id": j2["id"], "status": "saved"},
    ).json()
    stale_after = client.get(f"/api/v1/profiles/{p1['id']}/jobs/{j2['id']}/match").json()
    assert stale_after["is_current"] is False
    assert stale_after["priority_rank"] is None

    # Case 3: Transaction rollback if priority sync fails -> Application mutation is rolled back
    def _boom(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise RuntimeError("sync failure")

    monkeypatch.setattr(application_service, "sync_match_priority_for_application", _boom)
    with pytest.raises(RuntimeError, match="sync failure"):
        application_service.update_application(
            db_session,
            p1["id"],
            app2["id"],
            application_service.ApplicationUpdate(status="applied"),
        )
    persisted = db_session.get(Application, app2["id"])
    assert persisted is not None
    assert persisted.status == "saved"
