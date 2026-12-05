import threading
from datetime import datetime, timezone

from sqlalchemy.orm import Session

from app.models.job import IngestionRun, JobSource
from app.services.ingestion.models import IngestionResult
from app.services.ingestion.pipeline import run_source_ingestion
from app.services.ingestion.registry import default_registry

MAX_SOURCE_ERROR_LENGTH = 2000
MAX_RECORD_ERRORS = 50

_lock_guard = threading.Lock()
_active_source_ids: set[int] = set()


class SourceAlreadyRunningError(Exception):
    """Raised when an ingestion run is already active for the given source."""


class SourceDisabledError(Exception):
    """Raised when attempting to ingest a disabled source."""


class SourceConfigError(Exception):
    """Raised when a JobSource has missing or invalid configuration."""


def acquire_source_lock(source_id: int) -> bool:
    """Attempt to acquire an in-process execution lock for a source."""
    with _lock_guard:
        if source_id in _active_source_ids:
            return False
        _active_source_ids.add(source_id)
        return True


def release_source_lock(source_id: int) -> None:
    """Release the in-process execution lock for a source."""
    with _lock_guard:
        _active_source_ids.discard(source_id)


def is_source_running(source_id: int) -> bool:
    """Return True if the source currently holds the in-process execution lock."""
    with _lock_guard:
        return source_id in _active_source_ids


def validate_source_config(source: JobSource) -> None:
    """Validate source configuration before starting an ingestion run."""
    cfg = source.config or {}
    if source.source_type == "greenhouse":
        board_token = str(cfg.get("board_token") or "").strip()
        if not board_token:
            raise SourceConfigError(
                f"Greenhouse source '{source.name}' is missing 'board_token' in config."
            )


def execute_source_ingestion(
    db: Session,
    source: JobSource,
    *,
    trigger_type: str = "manual",
) -> tuple[IngestionRun, IngestionResult]:
    """Execute ingestion for a configured JobSource with locking and persistent history."""
    if not source.is_active:
        raise SourceDisabledError(
            f"Source '{source.name}' is disabled. Enable it before running ingestion."
        )

    adapter = default_registry.get(source.source_type)
    validate_source_config(source)

    if not acquire_source_lock(source.id):
        raise SourceAlreadyRunningError(
            f"Ingestion is already running for source '{source.name}' (id={source.id})."
        )

    run = IngestionRun(
        source_id=source.id,
        trigger_type=trigger_type,
        status="running",
    )
    try:
        db.add(run)
        db.commit()
        db.refresh(run)

        result = run_source_ingestion(
            db,
            adapter,
            source_db_id=source.id,
            config=source.config or {},
        )

        run.completed_at = datetime.now(timezone.utc)
        run.status = result.status
        run.total_fetched = result.total_fetched
        run.processed_count = result.processed_count
        run.created_count = result.created_count
        run.duplicate_count = result.duplicate_count
        run.skipped_count = result.skipped_count
        run.failed_count = result.failed_count
        run.duration_ms = result.duration_ms
        run.source_error = (
            result.source_error[:MAX_SOURCE_ERROR_LENGTH]
            if result.source_error
            else None
        )
        run.record_errors = [
            err.model_dump() for err in result.record_errors[:MAX_RECORD_ERRORS]
        ]
        db.commit()
        db.refresh(run)
        return run, result
    except Exception as exc:
        db.rollback()
        if run.id is not None:
            persisted_run = db.get(IngestionRun, run.id)
            if persisted_run is not None and persisted_run.status == "running":
                persisted_run.status = "failed"
                persisted_run.completed_at = datetime.now(timezone.utc)
                persisted_run.source_error = str(exc)[:MAX_SOURCE_ERROR_LENGTH]
                db.commit()
        raise
    finally:
        release_source_lock(source.id)
