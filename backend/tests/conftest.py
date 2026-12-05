import os

# Configure isolated test database BEFORE importing app modules
os.environ["DATABASE_URL"] = (
    "postgresql+psycopg://jobradar:jobradar_dev_password@localhost:5432/jobradar_test"
)
os.environ["APP_ENV"] = "test"

from alembic import command
from alembic.config import Config
import pytest


@pytest.fixture(scope="session", autouse=True)
def apply_test_migrations() -> None:
    """Ensure the isolated jobradar_test database is migrated to head."""
    alembic_cfg = Config("alembic.ini")
    alembic_cfg.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
    command.upgrade(alembic_cfg, "head")
