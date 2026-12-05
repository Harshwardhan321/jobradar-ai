from fastapi.testclient import TestClient
from sqlalchemy import inspect, text

from app.core.config import settings
from app.core.database import SessionLocal, engine
from app.main import app

client = TestClient(app)


def test_settings_loaded() -> None:
    assert settings.app_name == "JobRadar AI"
    assert settings.database_url.startswith("postgresql+psycopg://")


def test_postgres_connectivity() -> None:
    with SessionLocal() as db:
        result = db.execute(text("SELECT 1")).scalar_one()
        assert result == 1


def test_alembic_tables_exist() -> None:
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    expected_tables = {
        "user_profiles",
        "skills",
        "user_skills",
        "job_sources",
        "jobs",
        "job_skills",
        "job_matches",
        "applications",
        "alembic_version",
    }
    assert expected_tables.issubset(tables)


def test_health_endpoint() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == "ok"
    assert data["database"] == "connected"
    assert data["environment"] == settings.app_env
