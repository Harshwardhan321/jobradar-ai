from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app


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


def _create_profile(client: TestClient, name: str) -> dict:
    resp = client.post(
        "/api/v1/profiles",
        json={"profile_name": name, "full_name": "Harsh"},
    )
    assert resp.status_code == 201
    return resp.json()


def test_add_list_and_remove_skill(client: TestClient) -> None:
    profile = _create_profile(client, "Skills Profile")

    # Initially empty
    list_resp = client.get(f"/api/v1/profiles/{profile['id']}/skills")
    assert list_resp.status_code == 200
    assert list_resp.json() == []

    # Add skill
    add_resp = client.post(
        f"/api/v1/profiles/{profile['id']}/skills",
        json={
            "name": "FastAPI",
            "category": "Frameworks & Libraries",
            "proficiency": "Advanced",
        },
    )
    assert add_resp.status_code == 201
    added = add_resp.json()
    assert added["name"] == "FastAPI"
    assert added["category"] == "backend"
    assert added["proficiency"] == "Advanced"

    # List reflects added skill
    list_after = client.get(f"/api/v1/profiles/{profile['id']}/skills").json()
    assert len(list_after) == 1
    assert list_after[0]["skill_id"] == added["skill_id"]

    # Remove skill
    del_resp = client.delete(
        f"/api/v1/profiles/{profile['id']}/skills/{added['skill_id']}"
    )
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/profiles/{profile['id']}/skills").json() == []


def test_duplicate_skill_normalized_rejected(client: TestClient) -> None:
    profile = _create_profile(client, "Duplicate Check")

    resp1 = client.post(
        f"/api/v1/profiles/{profile['id']}/skills",
        json={"name": "Python", "category": "Programming Languages"},
    )
    assert resp1.status_code == 201

    resp2 = client.post(
        f"/api/v1/profiles/{profile['id']}/skills",
        json={"name": "  python  ", "category": "Programming Languages"},
    )
    assert resp2.status_code == 409


def test_profile_isolation_and_shared_skill(client: TestClient) -> None:
    p1 = _create_profile(client, "Profile One")
    p2 = _create_profile(client, "Profile Two")

    s1 = client.post(
        f"/api/v1/profiles/{p1['id']}/skills",
        json={"name": "PostgreSQL", "category": "Databases", "proficiency": "Expert"},
    ).json()

    # Profile Two does not see Profile One's skill
    assert client.get(f"/api/v1/profiles/{p2['id']}/skills").json() == []

    # Profile Two adds the same skill -> reuses shared skill_id
    s2 = client.post(
        f"/api/v1/profiles/{p2['id']}/skills",
        json={"name": "postgresql", "category": "Databases", "proficiency": "Intermediate"},
    ).json()
    assert s2["skill_id"] == s1["skill_id"]
    assert s2["name"] == "PostgreSQL"
    assert s2["proficiency"] == "Intermediate"

    # Removing from Profile One does NOT affect Profile Two
    del_resp = client.delete(
        f"/api/v1/profiles/{p1['id']}/skills/{s1['skill_id']}"
    )
    assert del_resp.status_code == 204
    assert client.get(f"/api/v1/profiles/{p1['id']}/skills").json() == []
    p2_skills = client.get(f"/api/v1/profiles/{p2['id']}/skills").json()
    assert len(p2_skills) == 1
    assert p2_skills[0]["skill_id"] == s1["skill_id"]


def test_missing_profile_and_skill_errors(client: TestClient) -> None:
    assert client.get("/api/v1/profiles/999999/skills").status_code == 404
    assert (
        client.post(
            "/api/v1/profiles/999999/skills",
            json={"name": "Docker", "category": "Tools"},
        ).status_code
        == 404
    )
    assert client.delete("/api/v1/profiles/999999/skills/1").status_code == 404

    profile = _create_profile(client, "Missing Skill Check")
    assert (
        client.delete(f"/api/v1/profiles/{profile['id']}/skills/999999").status_code
        == 404
    )
