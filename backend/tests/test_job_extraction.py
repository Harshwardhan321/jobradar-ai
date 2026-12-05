from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.services.job_extraction_service import (
    EXTRACTION_VERSION,
    extract_education_and_certifications,
    extract_experience_years,
    extract_job_category,
    extract_job_requirements,
    extract_seniority,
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


def test_job_category_detection() -> None:
    assert extract_job_category("Senior Backend Engineer", "") == ("backend", "high")
    assert extract_job_category("Frontend Engineer (React)", "") == ("frontend", "high")
    assert extract_job_category("Full-Stack Software Engineer", "") == ("full_stack", "high")
    assert extract_job_category("Machine Learning Engineer", "") == ("machine_learning", "high")
    assert extract_job_category("Site Reliability Engineer", "") == ("devops", "high")
    assert extract_job_category("Engineering Manager", "") == ("engineering_management", "high")
    assert extract_job_category("Software Engineer", "Generalist role.") == ("unknown", "low")


def test_seniority_detection() -> None:
    assert extract_seniority("Software Engineering Intern", "") == "intern"
    assert extract_seniority("Entry-Level Backend Developer", "") == "entry_level"
    assert extract_seniority("Jr. Frontend Engineer", "") == "junior"
    assert extract_seniority("Mid-Level Python Engineer", "") == "mid_level"
    assert extract_seniority("Sr. Platform Engineer", "") == "senior"
    assert extract_seniority("Staff Software Engineer", "") == "principal"
    assert extract_seniority("Tech Lead, Data", "") == "lead"
    assert extract_seniority("Engineering Manager", "") == "manager"
    assert extract_seniority("Director of Engineering", "") == "director"
    assert extract_seniority("Junior / Senior Engineer", "") == "unknown"
    # Bare "lead" in description should not infer seniority
    assert extract_seniority("Software Engineer", "This role will lead to growth.") == "unknown"


def test_experience_extraction_and_edge_cases() -> None:
    assert extract_experience_years("Requires 3+ years of Python experience.") == (3, None)
    assert extract_experience_years("2-5 years of backend development experience.") == (2, 5)
    assert extract_experience_years("At least 4 years building APIs.") == (4, None)
    assert extract_experience_years("Minimum 5 years of experience required.") == (5, None)
    assert extract_experience_years("0-2 years of experience.") == (0, 2)

    # Edge cases: ignore unrelated numbers (401k, years, notice periods, versions)
    assert extract_experience_years(
        "Founded in 2024. We offer a 401k match, 30 days notice, and use Python 3."
    ) == (None, None)


def test_skills_aliases_required_vs_preferred_and_false_positives() -> None:
    desc = """
    About Us:
    We use CI/CD and CSS and want you to go to great lengths to express yourself.
    Our stack includes Postgres, K8s, and Golang.

    Requirements:
    - Strong experience with Python, FastAPI, and Docker.
    - Must have JavaScript or TS knowledge.

    Preferred Qualifications:
    - Nice to have: AWS, Terraform, and GitHub Actions.
    """
    req = extract_job_requirements("Senior Backend Engineer", desc)

    assert "Python" in req.required_skills
    assert "FastAPI" in req.required_skills
    assert "Docker" in req.required_skills
    assert "JavaScript" in req.required_skills
    assert "TypeScript" in req.required_skills

    assert "AWS" in req.preferred_skills
    assert "Terraform" in req.preferred_skills
    assert "GitHub Actions" in req.preferred_skills

    # Context-free mentions stay in mentioned_skills, not required_skills
    assert "PostgreSQL" in req.mentioned_skills
    assert "Kubernetes" in req.mentioned_skills
    assert "Go" in req.mentioned_skills

    # False-positive checks
    all_skills = set(req.required_skills + req.preferred_skills + req.mentioned_skills)
    assert "C" not in all_skills
    assert "Java" not in all_skills
    assert "Express" not in all_skills


def test_responsibilities_education_certifications_and_empty_desc() -> None:
    desc = """
    What you'll do:
    - Design and maintain scalable REST APIs in Python.
    - Collaborate with product and frontend teams.
    - Mentor junior engineers through code reviews.

    Requirements:
    - Bachelor's degree in Computer Science or equivalent.
    - AWS Certified Solutions Architect preferred.
    """
    req = extract_job_requirements("Backend Engineer", desc)
    assert len(req.responsibilities) == 3
    assert "Design and maintain scalable REST APIs in Python." in req.responsibilities

    edu, certs = extract_education_and_certifications(desc)
    assert "Bachelor's degree" in edu
    assert "Computer Science" in edu
    assert "AWS Certified Solutions Architect" in certs

    # No responsibility heading -> empty list
    no_resp = extract_job_requirements("Backend Engineer", "Simple job description.")
    assert no_resp.responsibilities == []

    # Empty description -> safe defaults
    empty = extract_job_requirements("Software Engineer", None)
    assert empty.job_category == "unknown"
    assert empty.required_skills == []
    assert empty.responsibilities == []


def test_extraction_api_persistence_reextraction_and_batch(client: TestClient) -> None:
    job1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Senior Backend Engineer",
            "company": "Acme",
            "description": "Requirements:\n- 4+ years of experience with Python and PostgreSQL.",
            "url": "https://acme.example/extract-1",
        },
    ).json()
    job2 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Frontend Engineer",
            "company": "Beta",
            "description": "Requirements:\n- React and TypeScript.",
            "url": "https://beta.example/extract-2",
        },
    ).json()

    # Initially pending
    pending_resp = client.get(f"/api/v1/jobs/{job1['id']}/requirements")
    assert pending_resp.status_code == 200
    assert pending_resp.json()["extraction_status"] == "pending"
    assert pending_resp.json()["requirements"] is None

    # Extract single job
    extract_resp = client.post(f"/api/v1/jobs/{job1['id']}/extract-requirements")
    assert extract_resp.status_code == 200
    data = extract_resp.json()
    assert data["extraction_status"] == "completed"
    assert data["extraction_version"] == EXTRACTION_VERSION
    assert data["requirements"]["job_category"] == "backend"
    assert data["requirements"]["seniority"] == "senior"
    assert data["requirements"]["experience_min_years"] == 4
    assert "Python" in data["requirements"]["required_skills"]

    # Updating description resets extraction_status to pending for re-extraction
    client.put(
        f"/api/v1/jobs/{job1['id']}",
        json={"description": "Requirements:\n- Go and Kubernetes."},
    )
    after_update = client.get(f"/api/v1/jobs/{job1['id']}/requirements").json()
    assert after_update["extraction_status"] == "pending"
    assert after_update["requirements"] is None

    # Batch extraction processes pending jobs (job1 and job2)
    batch_resp = client.post(
        "/api/v1/jobs/extract-requirements/batch",
        json={"limit": 10, "only_pending": True},
    )
    assert batch_resp.status_code == 200
    batch_data = batch_resp.json()
    assert batch_data["processed_count"] == 2
    assert batch_data["failed_count"] == 0

    # Re-running batch with only_pending=True processes 0
    batch_again = client.post(
        "/api/v1/jobs/extract-requirements/batch",
        json={"limit": 10, "only_pending": True},
    ).json()
    assert batch_again["processed_count"] == 0

    # Batch limit > 50 rejected
    assert (
        client.post(
            "/api/v1/jobs/extract-requirements/batch",
            json={"limit": 100},
        ).status_code
        == 422
    )

    # Missing job -> 404
    assert client.post("/api/v1/jobs/999999/extract-requirements").status_code == 404
    assert client.get("/api/v1/jobs/999999/requirements").status_code == 404
