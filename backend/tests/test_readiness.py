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


def test_readiness_minimal_empty_profile(client: TestClient) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Minimal Profile", "full_name": "Harsh"},
    ).json()

    resp = client.get(f"/api/v1/profiles/{profile['id']}/readiness")
    assert resp.status_code == 200
    data = resp.json()
    assert data["profile_id"] == profile["id"]
    assert data["overall_score"] == 10  # profile_name (5) + full_name (5)
    assert data["readiness_label"] == "Needs setup"
    assert "skills" in data["missing_fields"]
    assert "resume_text" in data["missing_fields"]
    assert "education" in data["missing_fields"]
    assert "work_experience" in data["missing_fields"]
    assert len(data["recommendations"]) > 0


def test_readiness_partially_completed_profile(client: TestClient) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Partial Profile",
            "full_name": "Harsh",
            "email": "harsh@example.com",
            "headline": "Backend Engineer",
            "years_of_experience": 4,
            "target_roles": ["Backend Engineer"],
            "preferred_locations": ["Remote"],
            "remote_preference": "Remote",
        },
    ).json()

    # Add 3 skills with proficiency (14 + 5 = 19 pts)
    for skill_name in ["Python", "FastAPI", "PostgreSQL"]:
        client.post(
            f"/api/v1/profiles/{profile['id']}/skills",
            json={
                "name": skill_name,
                "category": "Programming Languages",
                "proficiency": "Advanced",
            },
        )

    resp = client.get(f"/api/v1/profiles/{profile['id']}/readiness")
    assert resp.status_code == 200
    data = resp.json()
    # Basic (15) + Career (25) + Skills (19) = 59
    assert data["overall_score"] == 59
    assert data["readiness_label"] == "Partially ready"
    assert "education" in data["missing_fields"]
    assert "work_experience" in data["missing_fields"]
    assert "resume_text" in data["missing_fields"]


def test_readiness_highly_complete_profile(client: TestClient) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Complete Profile",
            "full_name": "Harsh",
            "email": "harsh@example.com",
            "headline": "Senior Backend & AI Engineer",
            "years_of_experience": 5,
            "target_roles": ["Senior Backend Engineer", "AI Platform Engineer"],
            "preferred_locations": ["San Francisco", "Remote"],
            "remote_preference": "Remote / Hybrid",
            "education": [
                {
                    "degree": "B.S.",
                    "field_of_study": "Computer Science",
                    "institution": "State University",
                    "graduation_year": 2020,
                }
            ],
            "work_experience": [
                {
                    "job_title": "Senior Backend Engineer",
                    "company": "Acme Corp",
                    "start_date": "2023-01",
                    "is_current": True,
                },
                {
                    "job_title": "Software Engineer",
                    "company": "Beta Inc",
                    "start_date": "2020-06",
                    "end_date": "2022-12",
                    "is_current": False,
                },
            ],
            "resume_text": "Experienced software engineer specializing in Python, FastAPI, PostgreSQL, and distributed systems. " * 4,
        },
    ).json()

    for skill_name in ["Python", "FastAPI", "PostgreSQL", "Docker", "TypeScript"]:
        client.post(
            f"/api/v1/profiles/{profile['id']}/skills",
            json={
                "name": skill_name,
                "category": "Programming Languages",
                "proficiency": "Expert",
            },
        )

    resp = client.get(f"/api/v1/profiles/{profile['id']}/readiness")
    assert resp.status_code == 200
    data = resp.json()
    assert data["overall_score"] == 100
    assert data["readiness_label"] == "Highly prepared"
    assert data["missing_fields"] == []
    assert data["recommendations"] == []


def test_readiness_ignores_meaningless_entries(client: TestClient) -> None:
    profile = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": "Empty Dicts",
            "full_name": "Harsh",
            "education": [{"degree": "   ", "institution": ""}],
            "work_experience": [{"job_title": "", "company": "  ", "start_date": ""}],
            "resume_text": "   \n  ",
        },
    ).json()

    resp = client.get(f"/api/v1/profiles/{profile['id']}/readiness")
    assert resp.status_code == 200
    data = resp.json()
    sections = {s["section"]: s["score"] for s in data["section_scores"]}
    assert sections["Education"] == 0
    assert sections["Work Experience"] == 0
    assert sections["Resume"] == 0


def test_readiness_invalid_profile_id(client: TestClient) -> None:
    resp = client.get("/api/v1/profiles/999999/readiness")
    assert resp.status_code == 404
