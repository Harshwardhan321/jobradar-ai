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


def _build_pdf_bytes(text: str) -> bytes:
    """Build a minimal valid PDF 1.4 document with optional text."""
    stream_content = (
        f"BT /F1 12 Tf 72 720 Td ({text}) Tj ET".encode("latin-1")
        if text
        else b""
    )
    objects = [
        b"1 0 obj\n<< /Type /Catalog /Pages 2 0 R >>\nendobj\n",
        b"2 0 obj\n<< /Type /Pages /Kids [3 0 R] /Count 1 >>\nendobj\n",
        (
            b"3 0 obj\n<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] "
            b"/Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>\nendobj\n"
        ),
        b"4 0 obj\n<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>\nendobj\n",
        (
            f"5 0 obj\n<< /Length {len(stream_content)} >>\nstream\n".encode("latin-1")
            + stream_content
            + b"\nendstream\nendobj\n"
        ),
    ]

    header = b"%PDF-1.4\n"
    body = bytearray(header)
    offsets = [0]
    for obj in objects:
        offsets.append(len(body))
        body.extend(obj)

    xref_offset = len(body)
    body.extend(f"xref\n0 {len(offsets)}\n".encode("latin-1"))
    body.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        body.extend(f"{offset:010d} 00000 n \n".encode("latin-1"))

    body.extend(
        (
            f"trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\n"
            f"startxref\n{xref_offset}\n%%EOF\n"
        ).encode("latin-1")
    )
    return bytes(body)


def _create_profile(client: TestClient, name: str = "Resume Test Profile") -> dict:
    resp = client.post(
        "/api/v1/profiles",
        json={
            "profile_name": name,
            "full_name": "Harsh",
            "headline": "Backend Engineer",
            "target_roles": ["Backend Engineer"],
        },
    )
    assert resp.status_code == 201
    return resp.json()


def test_upload_resume_success_and_replace(client: TestClient) -> None:
    profile = _create_profile(client)
    pdf_v1 = _build_pdf_bytes("Harsh Senior Python Engineer")

    resp1 = client.post(
        f"/api/v1/profiles/{profile['id']}/resume",
        files={"file": ("resume_v1.pdf", pdf_v1, "application/pdf")},
    )
    assert resp1.status_code == 200
    data1 = resp1.json()
    assert data1["profile_id"] == profile["id"]
    assert data1["status"] == "extracted"
    assert data1["filename"] == "resume_v1.pdf"
    assert data1["character_count"] > 0
    assert "Harsh Senior Python Engineer" in data1["preview"]

    # Verify persisted on profile and other fields preserved
    fetched1 = client.get(f"/api/v1/profiles/{profile['id']}").json()
    assert "Harsh Senior Python Engineer" in fetched1["resume_text"]
    assert fetched1["headline"] == "Backend Engineer"

    # Replace resume
    pdf_v2 = _build_pdf_bytes("Harsh Staff AI Platform Engineer")
    resp2 = client.post(
        f"/api/v1/profiles/{profile['id']}/resume",
        files={"file": ("resume_v2.pdf", pdf_v2, "application/pdf")},
    )
    assert resp2.status_code == 200
    fetched2 = client.get(f"/api/v1/profiles/{profile['id']}").json()
    assert "Staff AI Platform Engineer" in fetched2["resume_text"]
    assert "Senior Python Engineer" not in fetched2["resume_text"]


def test_upload_resume_profile_isolation(client: TestClient) -> None:
    p1 = _create_profile(client, "Profile One")
    p2 = _create_profile(client, "Profile Two")

    pdf_bytes = _build_pdf_bytes("Profile One Resume Text")
    resp = client.post(
        f"/api/v1/profiles/{p1['id']}/resume",
        files={"file": ("p1.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 200

    p2_fetched = client.get(f"/api/v1/profiles/{p2['id']}").json()
    assert p2_fetched["resume_text"] is None


def test_upload_resume_non_pdf_rejected(client: TestClient) -> None:
    profile = _create_profile(client)
    resp = client.post(
        f"/api/v1/profiles/{profile['id']}/resume",
        files={"file": ("fake.pdf", b"Not actually a PDF", "application/pdf")},
    )
    assert resp.status_code == 400
    assert "valid PDF" in resp.json()["detail"]


def test_upload_resume_malformed_pdf(client: TestClient) -> None:
    profile = _create_profile(client)
    resp = client.post(
        f"/api/v1/profiles/{profile['id']}/resume",
        files={"file": ("broken.pdf", b"%PDF-1.4\ncorrupted-bytes", "application/pdf")},
    )
    assert resp.status_code == 400


def test_upload_resume_textless_pdf(client: TestClient) -> None:
    profile = _create_profile(client)
    blank_pdf = _build_pdf_bytes("")
    resp = client.post(
        f"/api/v1/profiles/{profile['id']}/resume",
        files={"file": ("scanned.pdf", blank_pdf, "application/pdf")},
    )
    assert resp.status_code == 422
    assert "OCR is not enabled" in resp.json()["detail"]


def test_upload_resume_missing_profile(client: TestClient) -> None:
    pdf_bytes = _build_pdf_bytes("Valid Resume")
    resp = client.post(
        "/api/v1/profiles/999999/resume",
        files={"file": ("resume.pdf", pdf_bytes, "application/pdf")},
    )
    assert resp.status_code == 404
