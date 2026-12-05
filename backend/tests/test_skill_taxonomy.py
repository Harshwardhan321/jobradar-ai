from collections.abc import Generator

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import event
from sqlalchemy.orm import Session

from app.core.database import engine, get_db
from app.main import app
from app.services.skill_normalization_service import (
    normalize_skill_list,
    resolve_skill,
)
from app.services.skill_taxonomy import (
    CANONICAL_SKILLS,
    normalize_lookup_key,
    seed_skill_taxonomy,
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


def test_seed_taxonomy_is_idempotent(db_session: Session) -> None:
    first = seed_skill_taxonomy(db_session)
    assert first["skills_created"] > 0
    assert first["aliases_created"] > 0

    second = seed_skill_taxonomy(db_session)
    assert second["skills_created"] == 0
    assert second["aliases_created"] == 0


def test_alias_and_whitespace_resolution_and_non_collisions(
    db_session: Session,
) -> None:
    seed_skill_taxonomy(db_session)

    # Alias & whitespace/case normalization
    assert resolve_skill(db_session, "  js ").canonical_name == "JavaScript"
    assert resolve_skill(db_session, "Javascript").canonical_name == "JavaScript"
    assert resolve_skill(db_session, "Postgres").canonical_name == "PostgreSQL"
    assert resolve_skill(db_session, "  k8s  ").canonical_name == "Kubernetes"
    assert resolve_skill(db_session, "Springboot").canonical_name == "Spring Boot"
    assert resolve_skill(db_session, "NodeJS").canonical_name == "Node.js"
    assert resolve_skill(db_session, "ts").canonical_name == "TypeScript"
    assert resolve_skill(db_session, "Golang").canonical_name == "Go"

    # Distinct technologies must NOT collide
    assert resolve_skill(db_session, "Java").canonical_name == "Java"
    assert resolve_skill(db_session, "JavaScript").canonical_name == "JavaScript"
    assert resolve_skill(db_session, "Spring").canonical_name == "Spring"
    assert resolve_skill(db_session, "Spring Boot").canonical_name == "Spring Boot"
    assert resolve_skill(db_session, "SQL").canonical_name == "SQL"
    assert resolve_skill(db_session, "SQL Server").canonical_name == "SQL Server"
    assert resolve_skill(db_session, "React").canonical_name == "React"
    assert resolve_skill(db_session, "React Native").canonical_name == "React Native"
    assert resolve_skill(db_session, "AWS").canonical_name == "AWS"
    assert resolve_skill(db_session, "Azure").canonical_name == "Azure"
    assert resolve_skill(db_session, "HTML").canonical_name == "HTML"
    assert resolve_skill(db_session, "CSS").canonical_name == "CSS"


def test_unknown_skill_and_batch_deduplication(db_session: Session) -> None:
    seed_skill_taxonomy(db_session)

    unresolved = resolve_skill(
        db_session, "ProprietaryInternalTool", create_if_unknown=False
    )
    assert unresolved.resolved is False
    assert unresolved.match_type == "unresolved"

    batch = normalize_skill_list(
        db_session,
        ["JS", "JavaScript", "js", "Postgres", "PostgreSQL", "ProprietaryInternalTool"],
        create_if_unknown=False,
    )
    assert batch.canonical_skills == ["JavaScript", "PostgreSQL"]
    assert batch.unresolved_skills == ["ProprietaryInternalTool"]

    created = resolve_skill(
        db_session, "ProprietaryInternalTool", create_if_unknown=True
    )
    assert created.resolved is True
    assert created.match_type == "created"
    assert created.skill_id is not None


def test_profile_skill_prevents_alias_duplicates(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    profile = client.post(
        "/api/v1/profiles",
        json={"profile_name": "Alias Test", "full_name": "Harsh"},
    ).json()

    resp1 = client.post(
        f"/api/v1/profiles/{profile['id']}/skills",
        json={"name": "JavaScript", "category": "programming_language"},
    )
    assert resp1.status_code == 201
    assert resp1.json()["name"] == "JavaScript"

    # Adding alias "JS" for the same profile must return 409 Conflict
    resp2 = client.post(
        f"/api/v1/profiles/{profile['id']}/skills",
        json={"name": "JS", "category": "programming_language"},
    )
    assert resp2.status_code == 409


def test_job_extraction_normalizes_and_preserves_buckets(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    job = client.post(
        "/api/v1/jobs",
        json={
            "title": "Backend Engineer",
            "company": "Acme",
            "description": (
                "We use Golang in some services.\n\n"
                "Requirements:\n"
                "- Proficient in Postgres and JS.\n\n"
                "Preferred:\n"
                "- Nice to have: K8s and Springboot.\n"
            ),
            "url": "https://acme.example/taxonomy-job",
        },
    ).json()

    resp = client.post(f"/api/v1/jobs/{job['id']}/extract-requirements")
    assert resp.status_code == 200
    reqs = resp.json()["requirements"]
    assert "PostgreSQL" in reqs["required_skills"]
    assert "JavaScript" in reqs["required_skills"]
    assert "Kubernetes" in reqs["preferred_skills"]
    assert "Spring Boot" in reqs["preferred_skills"]
    assert "Go" in reqs["mentioned_skills"]
    # Preferred skills must not leak into required_skills
    assert "Kubernetes" not in reqs["required_skills"]


def test_skills_catalog_and_normalize_endpoints(
    client: TestClient, db_session: Session
) -> None:
    seed_skill_taxonomy(db_session)

    list_resp = client.get("/api/v1/skills?category=database&limit=20&offset=0")
    assert list_resp.status_code == 200
    data = list_resp.json()
    assert data["total"] >= 6
    pg = next(item for item in data["items"] if item["name"] == "PostgreSQL")
    assert "Postgres" in pg["aliases"]

    detail_resp = client.get(f"/api/v1/skills/{pg['id']}")
    assert detail_resp.status_code == 200
    assert detail_resp.json()["name"] == "PostgreSQL"

    assert client.get("/api/v1/skills/999999").status_code == 404

    norm_resp = client.post(
        "/api/v1/skills/normalize",
        json={"skills": ["K8s", "Kubernetes", "UnknownFramework"]},
    )
    assert norm_resp.status_code == 200
    norm_data = norm_resp.json()
    assert norm_data["canonical_skills"] == ["Kubernetes"]
    assert norm_data["unresolved_skills"] == ["UnknownFramework"]

    # Verify pagination limit returns exact number of skills even when skills have multiple aliases
    paged = client.get("/api/v1/skills?limit=5&offset=0").json()
    assert len(paged["items"]) == 5


def test_taxonomy_has_no_alias_collisions() -> None:
    seen: dict[str, str] = {}
    for entry in CANONICAL_SKILLS:
        canon_key = normalize_lookup_key(entry.name)
        assert canon_key not in seen, f"Duplicate canonical key: {canon_key}"
        seen[canon_key] = entry.name
        for alias in entry.aliases:
            alias_key = normalize_lookup_key(alias)
            assert alias_key not in seen, (
                f"Alias collision '{alias}' ({alias_key}) between '{seen[alias_key]}' and '{entry.name}'"
            )
            seen[alias_key] = entry.name
