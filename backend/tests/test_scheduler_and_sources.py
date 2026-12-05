from collections.abc import Generator
from contextlib import contextmanager
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import IngestionRun, JobSource
from app.services.ingestion import (
    IngestionSchedulerService,
    acquire_source_lock,
    execute_source_ingestion,
    is_source_running,
    release_source_lock,
    scheduler_service,
)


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


def _mock_greenhouse_ok(jobs: list[dict[str, Any]]) -> MagicMock:
    resp = MagicMock()
    resp.status_code = 200
    resp.raise_for_status.return_value = None
    resp.json.return_value = {"jobs": jobs}
    return resp


def test_scheduler_init_rebuild_and_shutdown(db_session: Session) -> None:
    s_enabled = JobSource(
        name="greenhouse:enabled-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/enabled-board/jobs",
        config={"board_token": "enabled-board"},
        is_active=True,
        schedule_enabled=True,
        collection_interval_minutes=120,
    )
    s_disabled = JobSource(
        name="greenhouse:disabled-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/disabled-board/jobs",
        config={"board_token": "disabled-board"},
        is_active=False,
        schedule_enabled=True,
        collection_interval_minutes=120,
    )
    s_unscheduled = JobSource(
        name="greenhouse:unscheduled-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/unscheduled-board/jobs",
        config={"board_token": "unscheduled-board"},
        is_active=True,
        schedule_enabled=False,
        collection_interval_minutes=120,
    )
    db_session.add_all([s_enabled, s_disabled, s_unscheduled])
    db_session.commit()
    db_session.refresh(s_enabled)
    db_session.refresh(s_disabled)
    db_session.refresh(s_unscheduled)

    @contextmanager
    def test_db_factory():
        yield db_session

    svc = IngestionSchedulerService(db_factory=test_db_factory)  # type: ignore[arg-type]
    assert svc.is_running is False
    svc.start()
    try:
        assert svc.is_running is True
        assert svc.get_next_run_time(s_enabled.id) is not None
        assert svc.get_next_run_time(s_disabled.id) is None
        assert svc.get_next_run_time(s_unscheduled.id) is None

        # Disable s_enabled -> schedule removed
        s_enabled.schedule_enabled = False
        svc.sync_source_schedule(s_enabled)
        assert svc.get_next_run_time(s_enabled.id) is None

        # Re-enable -> schedule restored
        s_enabled.schedule_enabled = True
        svc.sync_source_schedule(s_enabled)
        assert svc.get_next_run_time(s_enabled.id) is not None
    finally:
        svc.shutdown()
        assert svc.is_running is False


def test_source_management_and_schedule_endpoints(
    client: TestClient, db_session: Session
) -> None:
    src = JobSource(
        name="greenhouse:mgmt-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/mgmt-board/jobs",
        config={"board_token": "mgmt-board", "company_name": "Mgmt Co"},
        is_active=True,
        schedule_enabled=True,
        collection_interval_minutes=360,
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    list_resp = client.get("/api/v1/sources")
    assert list_resp.status_code == 200
    assert any(s["id"] == src.id for s in list_resp.json())

    get_resp = client.get(f"/api/v1/sources/{src.id}")
    assert get_resp.status_code == 200
    assert get_resp.json()["collection_interval_minutes"] == 360

    # Update schedule
    sched_resp = client.patch(
        f"/api/v1/sources/{src.id}/schedule",
        json={"schedule_enabled": False, "collection_interval_minutes": 60},
    )
    assert sched_resp.status_code == 200
    assert sched_resp.json()["schedule_enabled"] is False
    assert sched_resp.json()["collection_interval_minutes"] == 60

    # Invalid interval (< 5) -> 422
    assert (
        client.patch(
            f"/api/v1/sources/{src.id}/schedule",
            json={"collection_interval_minutes": 1},
        ).status_code
        == 422
    )

    # Disable source -> manual ingest rejected with 400
    disable_resp = client.patch(
        f"/api/v1/sources/{src.id}", json={"is_active": False}
    )
    assert disable_resp.status_code == 200
    assert disable_resp.json()["is_active"] is False
    assert client.post(f"/api/v1/sources/{src.id}/ingest").status_code == 400


def test_manual_and_scheduled_ingestion_runs_and_history_pagination(
    client: TestClient, db_session: Session
) -> None:
    src_a = JobSource(
        name="greenhouse:board-a",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/board-a/jobs",
        config={"board_token": "board-a", "company_name": "Board A"},
        is_active=True,
    )
    src_b = JobSource(
        name="greenhouse:board-b",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/board-b/jobs",
        config={"board_token": "board-b", "company_name": "Board B"},
        is_active=True,
    )
    db_session.add_all([src_a, src_b])
    db_session.commit()
    db_session.refresh(src_a)
    db_session.refresh(src_b)

    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_greenhouse_ok(
            [{"id": 1, "title": "Engineer A", "absolute_url": "https://a.example/1"}]
        ),
    ):
        resp_a = client.post(f"/api/v1/sources/{src_a.id}/ingest")
    assert resp_a.status_code == 200
    data_a = resp_a.json()
    assert data_a["created_count"] == 1
    run_id_a = data_a["run_id"]

    # Scheduled run on src_b
    @contextmanager
    def test_db_factory():
        yield db_session

    svc = IngestionSchedulerService(db_factory=test_db_factory)  # type: ignore[arg-type]
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_greenhouse_ok(
            [{"id": 2, "title": "Engineer B", "absolute_url": "https://b.example/2"}]
        ),
    ):
        svc._run_scheduled_source(src_b.id)

    # Verify IngestionRun records & pagination
    run_a = client.get(f"/api/v1/ingestion-runs/{run_id_a}").json()
    assert run_a["status"] == "completed"
    assert run_a["trigger_type"] == "manual"
    assert run_a["created_count"] == 1

    runs_b = client.get(f"/api/v1/sources/{src_b.id}/runs").json()
    assert runs_b["total"] == 1
    assert runs_b["items"][0]["trigger_type"] == "scheduled"

    global_page = client.get("/api/v1/ingestion-runs?limit=1&offset=0").json()
    assert global_page["total"] >= 2
    assert len(global_page["items"]) == 1


def test_concurrent_execution_lock_and_failure_recording(
    client: TestClient, db_session: Session
) -> None:
    src = JobSource(
        name="greenhouse:lock-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/lock-board/jobs",
        config={"board_token": "lock-board"},
        is_active=True,
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    # Simulate an active run holding the lock -> manual trigger returns 409 Conflict
    assert acquire_source_lock(src.id) is True
    try:
        conflict_resp = client.post(f"/api/v1/sources/{src.id}/ingest")
        assert conflict_resp.status_code == 409
    finally:
        release_source_lock(src.id)

    # Source-level failure -> IngestionRun persisted as failed, not stuck in running
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        side_effect=RuntimeError("Simulated network outage"),
    ):
        fail_resp = client.post(f"/api/v1/sources/{src.id}/ingest")
    assert fail_resp.status_code == 200
    fail_data = fail_resp.json()
    assert fail_data["status"] == "failed"
    run_row = db_session.get(IngestionRun, fail_data["run_id"])
    assert run_row is not None
    assert run_row.status == "failed"
    assert run_row.completed_at is not None
    assert "Simulated network outage" in (run_row.source_error or "")


def test_invalid_source_config_rejected(
    client: TestClient, db_session: Session
) -> None:
    bad_src = JobSource(
        name="greenhouse:no-token",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards//jobs",
        config={},
        is_active=True,
    )
    db_session.add(bad_src)
    db_session.commit()
    db_session.refresh(bad_src)

    resp = client.post(f"/api/v1/sources/{bad_src.id}/ingest")
    assert resp.status_code == 400
    assert "board_token" in resp.json()["detail"]


def test_different_sources_lock_independently_and_scheduled_skips_running(
    db_session: Session,
) -> None:
    src = JobSource(
        name="greenhouse:concurrent-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/concurrent-board/jobs",
        config={"board_token": "concurrent-board"},
        is_active=True,
        schedule_enabled=True,
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    assert acquire_source_lock(src.id) is True
    assert acquire_source_lock(src.id + 999) is True  # Different source allowed
    try:
        @contextmanager
        def test_db_factory():
            yield db_session

        svc = IngestionSchedulerService(db_factory=test_db_factory)  # type: ignore[arg-type]
        # Scheduled run should skip cleanly without creating a run
        svc._run_scheduled_source(src.id)
        runs = db_session.scalars(
            select(IngestionRun).where(IngestionRun.source_id == src.id)
        ).all()
        assert runs == []
    finally:
        release_source_lock(src.id)
        release_source_lock(src.id + 999)


def test_executor_unexpected_exception_marks_run_failed_and_releases_lock(
    db_session: Session,
) -> None:
    src = JobSource(
        name="greenhouse:crash-board",
        source_type="greenhouse",
        base_url="https://boards-api.greenhouse.io/v1/boards/crash-board/jobs",
        config={"board_token": "crash-board"},
        is_active=True,
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    with patch(
        "app.services.ingestion.executor.run_source_ingestion",
        side_effect=RuntimeError("Unexpected pipeline crash"),
    ):
        with pytest.raises(RuntimeError, match="Unexpected pipeline crash"):
            execute_source_ingestion(db_session, src, trigger_type="manual")

    assert is_source_running(src.id) is False
    run = db_session.scalars(
        select(IngestionRun).where(IngestionRun.source_id == src.id)
    ).first()
    assert run is not None
    assert run.status == "failed"
    assert run.completed_at is not None
    assert "Unexpected pipeline crash" in (run.source_error or "")


def test_scheduler_repeated_start_idempotent_and_404_endpoints(
    client: TestClient, db_session: Session
) -> None:
    @contextmanager
    def test_db_factory():
        yield db_session

    svc = IngestionSchedulerService(db_factory=test_db_factory)  # type: ignore[arg-type]
    svc.start()
    first_scheduler = svc._scheduler
    svc.start()  # Repeated start should be a no-op
    assert svc._scheduler is first_scheduler
    svc.shutdown()

    assert client.get("/api/v1/sources/999999").status_code == 404
    assert client.patch("/api/v1/sources/999999", json={"is_active": False}).status_code == 404
    assert client.patch("/api/v1/sources/999999/schedule", json={"schedule_enabled": False}).status_code == 404
    assert client.post("/api/v1/sources/999999/ingest").status_code == 404
    assert client.get("/api/v1/sources/999999/runs").status_code == 404
    assert client.get("/api/v1/ingestion-runs/999999").status_code == 404

