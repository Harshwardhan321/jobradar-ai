from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.match import Application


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


def _job_payload(**overrides: object) -> dict:
    payload = {
        "title": "Senior Python Engineer",
        "company": "Acme Labs",
        "description": "Build scalable FastAPI services.",
        "location": "San Francisco, CA",
        "remote_type": "remote",
        "employment_type": "full-time",
        "experience_requirement": "5+ years",
        "salary_min": 150000,
        "salary_max": 190000,
        "currency": "USD",
        "url": "https://careers.acme.example/jobs/123",
        "source_name": "manual",
        "status": "active",
    }
    payload.update(overrides)
    return payload


def test_create_and_get_job(client: TestClient) -> None:
    resp = client.post("/api/v1/jobs", json=_job_payload())
    assert resp.status_code == 201
    created = resp.json()
    assert created["title"] == "Senior Python Engineer"
    assert created["company"] == "Acme Labs"
    assert created["remote_type"] == "remote"
    assert created["employment_type"] == "full-time"
    assert created["status"] == "active"

    get_resp = client.get(f"/api/v1/jobs/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == created["id"]


def test_list_jobs_pagination_and_filters(client: TestClient) -> None:
    client.post(
        "/api/v1/jobs",
        json=_job_payload(
            title="Backend Engineer",
            company="Alpha Corp",
            location="New York, NY",
            remote_type="hybrid",
            url="https://alpha.example/1",
        ),
    )
    client.post(
        "/api/v1/jobs",
        json=_job_payload(
            title="AI Platform Engineer",
            company="Beta AI",
            location="Remote",
            remote_type="remote",
            url="https://beta.example/2",
        ),
    )
    client.post(
        "/api/v1/jobs",
        json=_job_payload(
            title="Frontend Engineer",
            company="Alpha Corp",
            location="Austin, TX",
            remote_type="onsite",
            status="expired",
            url="https://alpha.example/3",
        ),
    )

    # Pagination
    page1 = client.get("/api/v1/jobs?limit=2&offset=0").json()
    assert len(page1["items"]) == 2
    assert page1["total"] >= 3
    assert page1["limit"] == 2
    assert page1["offset"] == 0

    # Filters
    by_company = client.get("/api/v1/jobs?company=Alpha").json()
    assert all("Alpha" in j["company"] for j in by_company["items"])
    assert len(by_company["items"]) == 2

    by_title = client.get("/api/v1/jobs?title=AI Platform").json()
    assert len(by_title["items"]) == 1
    assert by_title["items"][0]["company"] == "Beta AI"

    by_location = client.get("/api/v1/jobs?location=Austin").json()
    assert len(by_location["items"]) == 1

    by_status = client.get("/api/v1/jobs?status=expired").json()
    assert len(by_status["items"]) == 1

    by_remote = client.get("/api/v1/jobs?remote_type=hybrid").json()
    assert len(by_remote["items"]) == 1


def test_update_job_preserves_other_fields(client: TestClient) -> None:
    created = client.post("/api/v1/jobs", json=_job_payload()).json()
    update_resp = client.put(
        f"/api/v1/jobs/{created['id']}",
        json={"title": "Staff Python Engineer", "salary_max": 210000},
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["title"] == "Staff Python Engineer"
    assert updated["salary_max"] == 210000
    assert updated["salary_min"] == 150000
    assert updated["company"] == "Acme Labs"


def test_delete_job_without_history_deletes(client: TestClient) -> None:
    created = client.post(
        "/api/v1/jobs",
        json=_job_payload(url=None),
    ).json()
    del_resp = client.delete(f"/api/v1/jobs/{created['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["action"] == "deleted"

    assert client.get(f"/api/v1/jobs/{created['id']}").status_code == 404


def test_delete_job_with_application_archives(
    client: TestClient, db_session: Session
) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Test Profile", "full_name": "Harsh"},
    ).json()
    job = client.post(
        "/api/v1/jobs",
        json=_job_payload(url="https://acme.example/archive-test"),
    ).json()

    # Create an application referencing this job
    db_session.add(
        Application(profile_id=profile["id"], job_id=job["id"], status="applied")
    )
    db_session.commit()

    del_resp = client.delete(f"/api/v1/jobs/{job['id']}")
    assert del_resp.status_code == 200
    assert del_resp.json()["action"] == "archived"
    assert del_resp.json()["status"] == "archived"

    fetched = client.get(f"/api/v1/jobs/{job['id']}").json()
    assert fetched["status"] == "archived"


def test_missing_job_404(client: TestClient) -> None:
    assert client.get("/api/v1/jobs/999999").status_code == 404
    assert client.put("/api/v1/jobs/999999", json={"title": "X"}).status_code == 404
    assert client.delete("/api/v1/jobs/999999").status_code == 404


def test_job_validation_errors(client: TestClient) -> None:
    # Missing/empty required fields
    assert (
        client.post("/api/v1/jobs", json=_job_payload(title="   ")).status_code == 422
    )
    assert (
        client.post("/api/v1/jobs", json=_job_payload(company="")).status_code == 422
    )

    # Invalid URL
    assert (
        client.post("/api/v1/jobs", json=_job_payload(url="not-a-url")).status_code
        == 422
    )

    # Invalid salary range
    assert (
        client.post(
            "/api/v1/jobs", json=_job_payload(salary_min=200000, salary_max=100000)
        ).status_code
        == 422
    )

    # Duplicate normalized URL
    client.post(
        "/api/v1/jobs",
        json=_job_payload(url="https://acme.example/jobs/dup/"),
    )
    dup_resp = client.post(
        "/api/v1/jobs",
        json=_job_payload(url="https://ACME.example/jobs/dup"),
    )
    assert dup_resp.status_code == 409
