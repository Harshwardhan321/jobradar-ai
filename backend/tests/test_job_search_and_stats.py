from collections.abc import Generator
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import Job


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


def _seed_jobs(client: TestClient) -> list[dict]:
    jobs = [
        {
            "title": "Beta Python Engineer",
            "company": "Zebra Tech",
            "description": "Build FastAPI microservices and PostgreSQL pipelines.",
            "location": "San Francisco, CA",
            "remote_type": "remote",
            "employment_type": "full-time",
            "source_name": "manual",
            "status": "active",
            "url": "https://zebra.example/1",
        },
        {
            "title": "Alpha AI Engineer",
            "company": "Acme AI",
            "description": "Work on LLM evaluation and ranking.",
            "location": "New York, NY",
            "remote_type": "hybrid",
            "employment_type": "contract",
            "source_name": "linkedin",
            "status": "active",
            "url": "https://acme.example/2",
        },
        {
            "title": "Gamma Frontend Engineer",
            "company": "Midway Labs",
            "description": "React and TypeScript dashboard.",
            "location": "Austin, TX",
            "remote_type": "onsite",
            "employment_type": "part-time",
            "source_name": "manual",
            "status": "archived",
            "url": "https://midway.example/3",
        },
    ]
    return [client.post("/api/v1/jobs", json=j).json() for j in jobs]


def test_keyword_search_across_fields(client: TestClient) -> None:
    _seed_jobs(client)

    # Search matches description (case-insensitive)
    desc_res = client.get("/api/v1/jobs?search=FASTAPI").json()
    assert desc_res["total"] == 1
    assert desc_res["items"][0]["company"] == "Zebra Tech"

    # Search matches location
    loc_res = client.get("/api/v1/jobs?search=austin").json()
    assert loc_res["total"] == 1
    assert loc_res["items"][0]["company"] == "Midway Labs"

    # Empty/whitespace search returns all
    empty_res = client.get("/api/v1/jobs?search=   ").json()
    assert empty_res["total"] >= 3


def test_combined_filters_and_invalid_values(client: TestClient) -> None:
    _seed_jobs(client)

    res = client.get(
        "/api/v1/jobs?remote_type=remote&employment_type=full-time&status=active&source_name=manual"
    ).json()
    assert res["total"] == 1
    assert res["items"][0]["company"] == "Zebra Tech"

    # Invalid enum values -> 422
    assert client.get("/api/v1/jobs?status=bogus").status_code == 422
    assert client.get("/api/v1/jobs?remote_type=mars").status_code == 422
    assert client.get("/api/v1/jobs?employment_type=gig").status_code == 422
    assert client.get("/api/v1/jobs?sort_by=salary_desc").status_code == 422


def test_sorting_and_pagination(client: TestClient) -> None:
    _seed_jobs(client)

    title_sorted = client.get("/api/v1/jobs?sort_by=title_asc&limit=2&offset=0").json()
    assert title_sorted["total"] == 3
    assert [j["title"] for j in title_sorted["items"]] == [
        "Alpha AI Engineer",
        "Beta Python Engineer",
    ]

    company_sorted = client.get("/api/v1/jobs?sort_by=company_asc").json()
    assert [j["company"] for j in company_sorted["items"]] == [
        "Acme AI",
        "Midway Labs",
        "Zebra Tech",
    ]

    oldest_sorted = client.get("/api/v1/jobs?sort_by=oldest").json()
    newest_sorted = client.get("/api/v1/jobs?sort_by=newest").json()
    assert oldest_sorted["items"][0]["id"] != newest_sorted["items"][0]["id"]


def test_dashboard_stats_populated_and_old_jobs(
    client: TestClient, db_session: Session
) -> None:
    _seed_jobs(client)

    # Add a job older than 7 days directly to verify recent_jobs_7d
    old_job = Job(
        title="Legacy Role",
        company="OldCo",
        remote_type="unknown",
        employment_type="other",
        status="expired",
        dedup_hash="",
        ingested_at=datetime.now(timezone.utc) - timedelta(days=14),
    )
    db_session.add(old_job)
    db_session.commit()

    stats = client.get("/api/v1/jobs/stats")
    assert stats.status_code == 200
    data = stats.json()
    assert data["total_jobs"] == 4
    assert data["active_jobs"] == 2
    assert data["archived_jobs"] == 1
    assert data["expired_jobs"] == 1
    assert data["remote_jobs"] == 1
    assert data["hybrid_jobs"] == 1
    assert data["onsite_jobs"] == 1
    assert data["unknown_arrangement_jobs"] == 1
    assert data["recent_jobs_7d"] == 3
    assert data["employment_type_breakdown"]["full-time"] == 1
    assert data["employment_type_breakdown"]["contract"] == 1


def test_dashboard_stats_empty_dataset(client: TestClient) -> None:
    stats = client.get("/api/v1/jobs/stats")
    assert stats.status_code == 200
    data = stats.json()
    assert data["total_jobs"] == 0
    assert data["active_jobs"] == 0
    assert data["recent_jobs_7d"] == 0
    assert data["employment_type_breakdown"] == {}
