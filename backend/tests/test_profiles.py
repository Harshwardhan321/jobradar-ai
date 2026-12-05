from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.main import app
from app.core.database import engine


@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    """Run each test in a rolled-back PostgreSQL transaction so dev data is untouched."""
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


def _sample_payload(**overrides: object) -> dict:
    payload = {
        "profile_name": "Backend & AI Engineer",
        "full_name": "Harsh",
        "email": "harsh@example.com",
        "headline": "Senior Backend Engineer",
        "summary": "Building scalable Python and AI systems.",
        "education": [{"school": "State University", "degree": "B.S. CS"}],
        "work_experience": [{"company": "Acme", "role": "Senior Engineer"}],
        "years_of_experience": 5,
        "target_roles": ["Senior Backend Engineer", "AI Platform Engineer"],
        "preferred_locations": ["San Francisco, CA", "Remote"],
        "remote_preference": "Remote / Hybrid",
        "min_salary": 150000,
        "search_preferences": {"exclude_agencies": True},
        "resume_text": "Experienced Python/FastAPI engineer.",
        "is_active": False,
    }
    payload.update(overrides)
    return payload


def test_list_profiles_returns_list(client: TestClient) -> None:
    response = client.get("/api/v1/profiles")
    assert response.status_code == 200
    assert isinstance(response.json(), list)


def test_create_and_get_profile(client: TestClient) -> None:
    initial_count = len(client.get("/api/v1/profiles").json())

    create_resp = client.post("/api/v1/profiles", json=_sample_payload())
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["profile_name"] == "Backend & AI Engineer"
    assert created["email"] == "harsh@example.com"
    assert created["target_roles"] == ["Senior Backend Engineer", "AI Platform Engineer"]
    assert created["is_active"] is False

    get_resp = client.get(f"/api/v1/profiles/{created['id']}")
    assert get_resp.status_code == 200
    assert get_resp.json()["id"] == created["id"]

    list_resp = client.get("/api/v1/profiles")
    assert list_resp.status_code == 200
    profiles = list_resp.json()
    assert len(profiles) == initial_count + 1
    assert any(p["id"] == created["id"] for p in profiles)


def test_update_profile(client: TestClient) -> None:
    created = client.post("/api/v1/profiles", json=_sample_payload()).json()
    update_resp = client.put(
        f"/api/v1/profiles/{created['id']}",
        json={"headline": "Staff Backend Engineer", "min_salary": 180000},
    )
    assert update_resp.status_code == 200
    updated = update_resp.json()
    assert updated["headline"] == "Staff Backend Engineer"
    assert updated["min_salary"] == 180000
    assert updated["profile_name"] == "Backend & AI Engineer"


def test_delete_profile(client: TestClient) -> None:
    created = client.post("/api/v1/profiles", json=_sample_payload()).json()
    del_resp = client.delete(f"/api/v1/profiles/{created['id']}")
    assert del_resp.status_code == 204

    get_resp = client.get(f"/api/v1/profiles/{created['id']}")
    assert get_resp.status_code == 404


def test_activate_and_switch_profiles(client: TestClient) -> None:
    p1 = client.post(
        "/api/v1/profiles",
        json=_sample_payload(profile_name="Profile A", is_active=True),
    ).json()
    p2 = client.post(
        "/api/v1/profiles",
        json=_sample_payload(profile_name="Profile B", is_active=False),
    ).json()

    active = client.get("/api/v1/profiles/active")
    assert active.status_code == 200
    assert active.json()["id"] == p1["id"]

    # Activate Profile B -> Profile A must become inactive
    switch_resp = client.patch(f"/api/v1/profiles/{p2['id']}/activate")
    assert switch_resp.status_code == 200
    assert switch_resp.json()["is_active"] is True

    active_after = client.get("/api/v1/profiles/active").json()
    assert active_after["id"] == p2["id"]

    p1_refreshed = client.get(f"/api/v1/profiles/{p1['id']}").json()
    assert p1_refreshed["is_active"] is False

    # Creating Profile C with is_active=True deactivates Profile B
    p3 = client.post(
        "/api/v1/profiles",
        json=_sample_payload(profile_name="Profile C", is_active=True),
    ).json()
    assert client.get("/api/v1/profiles/active").json()["id"] == p3["id"]
    assert client.get(f"/api/v1/profiles/{p2['id']}").json()["is_active"] is False


def test_not_found_errors(client: TestClient) -> None:
    assert client.get("/api/v1/profiles/999999").status_code == 404
    assert client.put("/api/v1/profiles/999999", json={"headline": "X"}).status_code == 404
    assert client.patch("/api/v1/profiles/999999/activate").status_code == 404
    assert client.delete("/api/v1/profiles/999999").status_code == 404


def test_validation_errors(client: TestClient) -> None:
    # Blank profile_name
    resp1 = client.post("/api/v1/profiles", json=_sample_payload(profile_name="   "))
    assert resp1.status_code == 422

    # Invalid email
    resp2 = client.post("/api/v1/profiles", json=_sample_payload(email="not-an-email"))
    assert resp2.status_code == 422

    # Negative min_salary
    resp3 = client.post("/api/v1/profiles", json=_sample_payload(min_salary=-100))
    assert resp3.status_code == 422
