from collections.abc import Generator
from typing import Any, Optional

import pytest
from pydantic import ValidationError
from sqlalchemy import event, select
from sqlalchemy.orm import Session

from app.core.database import engine
from app.models.job import Job, JobSource
from app.services.ingestion import (
    DuplicateAdapterError,
    JobSourceAdapter,
    RawJobRecord,
    SourceFetchError,
    SourceRegistry,
    UnknownSourceError,
    run_source_ingestion,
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


class MockGoodAdapter(JobSourceAdapter):
    def __init__(self, records: list[Any]) -> None:
        self._records = records

    @property
    def source_id(self) -> str:
        return "mock_good"

    @property
    def display_name(self) -> str:
        return "Mock Good Source"

    @property
    def source_type(self) -> str:
        return "ats_api"

    def fetch_jobs(
        self, config: Optional[dict[str, Any]] = None
    ) -> list[RawJobRecord]:
        return self._records


class MockFailingAdapter(JobSourceAdapter):
    @property
    def source_id(self) -> str:
        return "mock_failing"

    @property
    def display_name(self) -> str:
        return "Mock Failing Source"

    @property
    def source_type(self) -> str:
        return "ats_api"

    def fetch_jobs(
        self, config: Optional[dict[str, Any]] = None
    ) -> list[RawJobRecord]:
        raise SourceFetchError("Upstream API returned 503")


def test_raw_job_record_validation() -> None:
    raw = RawJobRecord(
        external_id="EXT-1",
        title="  Senior Python Engineer  ",
        company="Acme",
        metadata={"department": "Platform"},
    )
    assert raw.title == "Senior Python Engineer"
    assert raw.metadata["department"] == "Platform"

    with pytest.raises(ValidationError):
        RawJobRecord(title="   ", company="Acme")


def test_source_registry_operations() -> None:
    registry = SourceRegistry()
    adapter = MockGoodAdapter([])

    registry.register(adapter)
    assert registry.list_sources() == ["mock_good"]
    assert registry.get("mock_good") is adapter

    with pytest.raises(DuplicateAdapterError):
        registry.register(adapter)

    with pytest.raises(UnknownSourceError):
        registry.get("nonexistent_source")


def test_pipeline_normalizes_persists_and_deduplicates(db_session: Session) -> None:
    src = JobSource(
        name="mock_good",
        source_type="ats_api",
        base_url="https://mock.example",
    )
    db_session.add(src)
    db_session.commit()
    db_session.refresh(src)

    adapter = MockGoodAdapter(
        [
            RawJobRecord(
                external_id="J-1",
                title="  Senior   Backend Engineer ",
                company="acme labs",
                location="San Francisco , CA ",
                remote_type="WFH",
                employment_type="FT",
                salary_min="150,000",
                salary_max=190000,
                currency="usd",
                url="HTTPS://Mock.Example/jobs/1/?utm_source=feed",
            ),
            # Duplicate via same source_id + external_id
            RawJobRecord(
                external_id="J-1",
                title="Senior Backend Engineer",
                company="Acme Labs",
                url="https://mock.example/jobs/1-duplicate",
            ),
        ]
    )

    result = run_source_ingestion(db_session, adapter, source_db_id=src.id)
    assert result.status == "completed"
    assert result.total_fetched == 2
    assert result.processed_count == 2
    assert result.created_count == 1
    assert result.duplicate_count == 1
    assert result.failed_count == 0

    persisted = db_session.scalars(
        select(Job).where(Job.source_id == src.id)
    ).all()
    assert len(persisted) == 1
    assert persisted[0].title == "Senior Backend Engineer"
    assert persisted[0].company == "Acme Labs"
    assert persisted[0].remote_type == "remote"
    assert persisted[0].employment_type == "full-time"
    assert persisted[0].normalized_url == "https://mock.example/jobs/1"

    db_session.refresh(src)
    assert src.last_synced_at is not None


def test_pipeline_isolates_malformed_records(db_session: Session) -> None:
    adapter = MockGoodAdapter(
        [
            {"title": "", "company": "BadCo", "external_id": "BAD-1"},  # invalid
            RawJobRecord(
                external_id="BAD-SAL",
                title="Engineer",
                company="BadSalaryCo",
                salary_min=200000,
                salary_max=100000,  # invalid salary range
            ),
            RawJobRecord(
                external_id="GOOD-1",
                title="Platform Engineer",
                company="GoodCo",
                location="Remote",
                remote_type="remote",
            ),
        ]
    )

    result = run_source_ingestion(db_session, adapter)
    assert result.status == "partial"
    assert result.total_fetched == 3
    assert result.created_count == 1
    assert result.failed_count == 2
    assert len(result.record_errors) == 2
    assert result.record_errors[0].external_id == "BAD-1"
    assert result.record_errors[1].external_id == "BAD-SAL"


def test_pipeline_handles_source_level_failure(db_session: Session) -> None:
    adapter = MockFailingAdapter()
    result = run_source_ingestion(db_session, adapter)
    assert result.status == "failed"
    assert result.source_id == "mock_failing"
    assert result.total_fetched == 0
    assert result.source_error == "Upstream API returned 503"
