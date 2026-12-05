from collections.abc import Generator
from typing import Any
from unittest.mock import MagicMock, patch

import httpx
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job, JobSource
from app.services.ingestion import (
    RawJobRecord,
    SourceFetchError,
    default_registry,
)
from app.services.ingestion.adapters.greenhouse import GreenhouseAdapter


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


def _mock_httpx_response(
    *, status_code: int = 200, json_data: Any = None, json_error: bool = False
) -> MagicMock:
    resp = MagicMock()
    resp.status_code = status_code
    if status_code >= 400:
        req = httpx.Request("GET", "https://boards-api.greenhouse.io/v1/boards/demo/jobs")
        resp.raise_for_status.side_effect = httpx.HTTPStatusError(
            f"HTTP {status_code}", request=req, response=resp
        )
    else:
        resp.raise_for_status.return_value = None

    if json_error:
        resp.json.side_effect = ValueError("Invalid JSON")
    else:
        resp.json.return_value = json_data
    return resp


def test_greenhouse_adapter_registered() -> None:
    adapter = default_registry.get("greenhouse")
    assert isinstance(adapter, GreenhouseAdapter)
    assert adapter.source_id == "greenhouse"
    assert adapter.source_type == "ats_api"


def test_greenhouse_adapter_missing_board_token() -> None:
    adapter = GreenhouseAdapter()
    with pytest.raises(SourceFetchError, match="board_token"):
        adapter.fetch_jobs({})


def test_greenhouse_adapter_valid_and_empty_responses() -> None:
    adapter = GreenhouseAdapter()
    sample_payload = {
        "jobs": [
            {
                "id": 1001,
                "title": "Senior Backend Engineer",
                "absolute_url": "https://boards.greenhouse.io/example/jobs/1001",
                "location": {"name": "San Francisco, CA"},
                "content": "&lt;p&gt;Build FastAPI APIs.&lt;/p&gt;",
                "updated_at": "2026-11-30T10:00:00Z",
                "departments": [{"id": 1, "name": "Engineering"}],
                "offices": [{"id": 2, "name": "SF HQ"}],
            },
            {
                # Missing optional fields
                "id": 1002,
                "title": "Product Engineer",
            },
        ]
    }

    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_data=sample_payload),
    ):
        records = adapter.fetch_jobs(
            {"board_token": "example-board", "company_name": "Example Co"}
        )

    assert len(records) == 2
    first = records[0]
    assert isinstance(first, RawJobRecord)
    assert first.external_id == "1001"
    assert first.title == "Senior Backend Engineer"
    assert first.company == "Example Co"
    assert first.location == "San Francisco, CA"
    assert first.description == "Build FastAPI APIs."
    assert first.url == "https://boards.greenhouse.io/example/jobs/1001"
    assert first.metadata["departments"] == ["Engineering"]

    second = records[1]
    assert isinstance(second, RawJobRecord)
    assert second.external_id == "1002"
    assert second.location is None
    assert second.description is None

    # Empty board
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_data={"jobs": []}),
    ):
        empty_records = adapter.fetch_jobs({"board_token": "empty-board"})
    assert empty_records == []


def test_greenhouse_adapter_error_handling() -> None:
    adapter = GreenhouseAdapter()

    # HTTP 404
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(status_code=404),
    ):
        with pytest.raises(SourceFetchError, match="404"):
            adapter.fetch_jobs({"board_token": "missing-board"})

    # HTTP 429
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(status_code=429),
    ):
        with pytest.raises(SourceFetchError, match="rate limit"):
            adapter.fetch_jobs({"board_token": "busy-board"})

    # Timeout
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        side_effect=httpx.TimeoutException("timed out"),
    ):
        with pytest.raises(SourceFetchError, match="timed out"):
            adapter.fetch_jobs({"board_token": "slow-board"})

    # Invalid JSON
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_error=True),
    ):
        with pytest.raises(SourceFetchError, match="invalid JSON"):
            adapter.fetch_jobs({"board_token": "bad-json"})

    # Unexpected structure
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_data={"unexpected": True}),
    ):
        with pytest.raises(SourceFetchError, match="Unexpected Greenhouse"):
            adapter.fetch_jobs({"board_token": "bad-shape"})


def test_greenhouse_ingest_endpoint_persistence_dedup_and_isolation(
    client: TestClient, db_session: Session
) -> None:
    payload = {
        "jobs": [
            {
                "id": 501,
                "title": "  Staff   Platform Engineer ",
                "absolute_url": "https://boards.greenhouse.io/demo/jobs/501?utm_source=x",
                "location": {"name": "Remote"},
                "content": "<p>Design distributed systems.</p>",
            },
            {
                # Malformed record (empty title) should fail individually without aborting batch
                "id": 502,
                "title": "   ",
                "absolute_url": "https://boards.greenhouse.io/demo/jobs/502",
            },
        ]
    }

    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_data=payload),
    ):
        resp1 = client.post(
            "/api/v1/sources/greenhouse/ingest",
            json={"board_token": "demo-board", "company_name": "Demo Corp"},
        )

    assert resp1.status_code == 200
    res1 = resp1.json()
    assert res1["source_id"] == "greenhouse"
    assert res1["status"] == "partial"
    assert res1["total_fetched"] == 2
    assert res1["created_count"] == 1
    assert res1["failed_count"] == 1
    assert len(res1["record_errors"]) == 1

    # Verify JobSource row created and Job persisted
    source_row = db_session.scalars(
        select(JobSource).where(JobSource.name == "greenhouse:demo-board")
    ).first()
    assert source_row is not None
    assert source_row.last_synced_at is not None

    jobs = db_session.scalars(
        select(Job).where(Job.source_id == source_row.id)
    ).all()
    assert len(jobs) == 1
    assert jobs[0].title == "Staff Platform Engineer"
    assert jobs[0].company == "Demo Corp"
    assert jobs[0].normalized_url == "https://boards.greenhouse.io/demo/jobs/501"

    # Re-running ingestion on the same board deduplicates the existing job
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(json_data={"jobs": [payload["jobs"][0]]}),
    ):
        resp2 = client.post(
            "/api/v1/sources/greenhouse/ingest",
            json={"board_token": "demo-board", "company_name": "Demo Corp"},
        )
    assert resp2.status_code == 200
    res2 = resp2.json()
    assert res2["status"] == "completed"
    assert res2["created_count"] == 0
    assert res2["duplicate_count"] == 1


def test_greenhouse_ingest_endpoint_source_failure(client: TestClient) -> None:
    with patch(
        "app.services.ingestion.adapters.greenhouse.httpx.get",
        return_value=_mock_httpx_response(status_code=503),
    ):
        resp = client.post(
            "/api/v1/sources/greenhouse/ingest",
            json={"board_token": "down-board"},
        )
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "failed"
    assert "503" in data["source_error"]
