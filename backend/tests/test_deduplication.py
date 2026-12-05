from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.models.job import JobSource
from app.services.deduplication_service import (
    check_duplicate_job,
    generate_job_fingerprint,
)
from app.services.job_service import _is_unique_violation
from sqlalchemy.exc import IntegrityError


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


def test_fingerprint_stability_and_missing_fields() -> None:
    fp1 = generate_job_fingerprint(
        company="  acme labs ",
        title=" Senior   Backend Engineer ",
        location="San Francisco , CA ",
    )
    fp2 = generate_job_fingerprint(
        company="Acme Labs",
        title="Senior Backend Engineer",
        location="San Francisco, CA",
    )
    assert fp1 is not None
    assert fp1 == fp2

    # Missing any component returns None to prevent false positives
    assert generate_job_fingerprint(company=None, title="Engineer", location="NYC") is None
    assert generate_job_fingerprint(company="Acme", title="", location="NYC") is None
    assert generate_job_fingerprint(company="Acme", title="Engineer", location=None) is None
    assert generate_job_fingerprint(company="Acme", title="Engineer", location="   ") is None


def test_source_identity_deduplication(
    client: TestClient, db_session: Session
) -> None:
    src1 = JobSource(
        name="Greenhouse Test",
        source_type="api",
        base_url="https://boards.greenhouse.io",
    )
    src2 = JobSource(
        name="Lever Test",
        source_type="api",
        base_url="https://jobs.lever.co",
    )
    db_session.add_all([src1, src2])
    db_session.commit()
    db_session.refresh(src1)
    db_session.refresh(src2)

    resp1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "source_id": src1.id,
            "external_id": "EXT-100",
            "url": "https://boards.greenhouse.io/acme/100",
        },
    )
    assert resp1.status_code == 201
    job1 = resp1.json()

    # Same source_id + external_id -> 409 via source_identity
    dup_resp = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer (Updated)",
            "company": "Acme",
            "source_id": src1.id,
            "external_id": "EXT-100",
            "url": "https://boards.greenhouse.io/acme/100-alt",
        },
    )
    assert dup_resp.status_code == 409
    detail = dup_resp.json()["detail"]
    assert detail["existing_job_id"] == job1["id"]
    assert detail["strategy"] == "source_identity"

    # Different source_id with same external_id -> allowed (201)
    other_source_resp = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Other Co",
            "source_id": src2.id,
            "external_id": "EXT-100",
            "url": "https://jobs.lever.co/other/100",
        },
    )
    assert other_source_resp.status_code == 201


def test_normalized_url_and_tracking_params_deduplication(client: TestClient) -> None:
    resp1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "AI Engineer",
            "company": "Northstar",
            "url": "https://careers.northstar.example/jobs/42?gh_jid=42",
        },
    )
    assert resp1.status_code == 201
    job1 = resp1.json()

    # Same URL differing only in tracking parameters & trailing slash/casing
    dup_resp = client.post(
        "/api/v1/jobs",
        json={
            "title": "AI Engineer",
            "company": "Northstar",
            "url": "HTTPS://CAREERS.northstar.example/jobs/42/?gh_jid=42&utm_source=linkedin&gclid=abc",
        },
    )
    assert dup_resp.status_code == 409
    detail = dup_resp.json()["detail"]
    assert detail["existing_job_id"] == job1["id"]
    assert detail["strategy"] == "normalized_url"


def test_fingerprint_deduplication_and_false_positive_prevention(
    client: TestClient, db_session: Session
) -> None:
    # Job without URL or source_id, but with complete company + title + location
    resp1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Platform Engineer",
            "company": "CloudScale",
            "location": "Seattle, WA",
        },
    )
    assert resp1.status_code == 201
    job1 = resp1.json()

    # Same normalized company, title, and location -> duplicate via fingerprint
    dup_resp = client.post(
        "/api/v1/jobs",
        json={
            "title": "  Platform   Engineer ",
            "company": "cloudscale",
            "location": "Seattle , WA",
        },
    )
    assert dup_resp.status_code == 409
    detail = dup_resp.json()["detail"]
    assert detail["existing_job_id"] == job1["id"]
    assert detail["strategy"] == "fingerprint"
    assert detail["fingerprint"] is not None

    # Different title at same company & location -> NOT duplicate
    diff_title = client.post(
        "/api/v1/jobs",
        json={
            "title": "Staff Platform Engineer",
            "company": "CloudScale",
            "location": "Seattle, WA",
        },
    )
    assert diff_title.status_code == 201

    # Different location -> NOT duplicate
    diff_loc = client.post(
        "/api/v1/jobs",
        json={
            "title": "Platform Engineer",
            "company": "CloudScale",
            "location": "Austin, TX",
        },
    )
    assert diff_loc.status_code == 201

    # Missing location on two jobs with same company & title -> NOT false-matched
    no_loc1 = client.post(
        "/api/v1/jobs",
        json={"title": "Data Engineer", "company": "NoLocCorp"},
    )
    no_loc2 = client.post(
        "/api/v1/jobs",
        json={"title": "Data Engineer", "company": "NoLocCorp"},
    )
    assert no_loc1.status_code == 201
    assert no_loc2.status_code == 201

    # Direct service check returns is_duplicate=False when location is missing
    res = check_duplicate_job(
        db_session,
        company="NoLocCorp",
        title="Data Engineer",
        location=None,
    )
    assert res.is_duplicate is False
    assert res.fingerprint is None


def test_fingerprint_canonical_json_avoids_delimiter_collision() -> None:
    fp1 = generate_job_fingerprint(
        company="Acme | Labs",
        title="Engineer",
        location="NYC",
    )
    fp2 = generate_job_fingerprint(
        company="Acme",
        title="Labs | Engineer",
        location="NYC",
    )
    assert fp1 is not None
    assert fp2 is not None
    assert fp1 != fp2


def test_update_job_self_exclusion_and_conflict_detection(
    client: TestClient, db_session: Session
) -> None:
    src = JobSource(
        name="Audit Source",
        source_type="api",
        base_url="https://audit.example",
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    j1 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Engineer 1",
            "company": "Acme",
            "source_id": src.id,
            "external_id": "ID-1",
            "url": "https://audit.example/jobs/1",
        },
    ).json()
    j2 = client.post(
        "/api/v1/jobs",
        json={
            "title": "Engineer 2",
            "company": "Acme",
            "source_id": src.id,
            "external_id": "ID-2",
            "url": "https://audit.example/jobs/2",
        },
    ).json()

    # Updating j1 with its own identity fields must NOT trigger a self-conflict
    self_update = client.put(
        f"/api/v1/jobs/{j1['id']}",
        json={
            "title": "Engineer 1 Updated",
            "source_id": src.id,
            "external_id": "ID-1",
            "url": "https://audit.example/jobs/1",
        },
    )
    assert self_update.status_code == 200

    # Updating j2 to collide with j1's source_identity -> 409 Conflict
    source_conflict = client.put(
        f"/api/v1/jobs/{j2['id']}",
        json={"external_id": "ID-1"},
    )
    assert source_conflict.status_code == 409

    # Updating j2 to collide with j1's normalized_url -> 409 Conflict
    url_conflict = client.put(
        f"/api/v1/jobs/{j2['id']}",
        json={"url": "HTTPS://audit.example/jobs/1/?utm_source=test"},
    )
    assert url_conflict.status_code == 409


def test_is_unique_violation_distinguishes_integrity_errors() -> None:
    class FakeOrig:
        def __init__(self, sqlstate: str, msg: str) -> None:
            self.sqlstate = sqlstate
            self._msg = msg

        def __str__(self) -> str:
            return self._msg

    unique_err = IntegrityError("INSERT", {}, FakeOrig("23505", "duplicate key"))
    fk_err = IntegrityError("INSERT", {}, FakeOrig("23503", "foreign key violation"))

    assert _is_unique_violation(unique_err) is True
    assert _is_unique_violation(fk_err) is False
