import time
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import ValidationError
from sqlalchemy.orm import Session

from app.models.job import JobSource
from app.services import job_service
from app.services.ingestion.base import JobSourceAdapter
from app.services.ingestion.models import (
    IngestionResult,
    RawJobRecord,
    RecordIngestionError,
)
from app.services.job_service import DuplicateJobError, JobValidationError
from app.services.normalization_service import normalize_job_data


def run_source_ingestion(
    db: Session,
    adapter: JobSourceAdapter,
    *,
    source_db_id: Optional[int] = None,
    config: Optional[dict[str, Any]] = None,
) -> IngestionResult:
    """Execute the end-to-end ingestion pipeline for a single source adapter."""
    started = time.monotonic()

    try:
        raw_records = adapter.fetch_jobs(config)
    except Exception as exc:
        duration_ms = int((time.monotonic() - started) * 1000)
        return IngestionResult(
            source_id=adapter.source_id,
            status="failed",
            duration_ms=duration_ms,
            source_error=str(exc),
        )

    total_fetched = len(raw_records)
    processed_count = 0
    created_count = 0
    duplicate_count = 0
    skipped_count = 0
    failed_count = 0
    record_errors: list[RecordIngestionError] = []

    for idx, raw in enumerate(raw_records):
        external_id: Optional[str] = None
        try:
            record = (
                raw
                if isinstance(raw, RawJobRecord)
                else RawJobRecord.model_validate(raw)
            )
            external_id = record.external_id

            normalized = normalize_job_data(
                title=record.title,
                company=record.company,
                description=record.description,
                location=record.location,
                remote_type=record.remote_type,
                employment_type=record.employment_type,
                experience_requirement=record.experience_requirement,
                salary_min=record.salary_min,
                salary_max=record.salary_max,
                currency=record.currency,
                url=record.url,
                source_name=adapter.source_id,
                external_id=record.external_id,
                posted_at=record.posted_at,
                expires_at=record.expires_at,
            )

            job_create = normalized.to_job_create()
            job_create.source_id = source_db_id
            job_create.source_name = adapter.source_id

            job_service.create_job(db, job_create)
            created_count += 1
            processed_count += 1
        except DuplicateJobError:
            duplicate_count += 1
            processed_count += 1
        except (ValidationError, ValueError, JobValidationError, Exception) as exc:
            failed_count += 1
            if isinstance(raw, dict):
                external_id = raw.get("external_id")
            record_errors.append(
                RecordIngestionError(
                    index=idx,
                    external_id=external_id,
                    error=str(exc),
                )
            )

    if source_db_id is not None:
        source_row = db.get(JobSource, source_db_id)
        if source_row is not None:
            source_row.last_synced_at = datetime.now(timezone.utc)
            db.commit()

    duration_ms = int((time.monotonic() - started) * 1000)
    if total_fetched > 0 and failed_count == total_fetched:
        status = "failed"
    elif failed_count > 0:
        status = "partial"
    else:
        status = "completed"

    return IngestionResult(
        source_id=adapter.source_id,
        status=status,
        total_fetched=total_fetched,
        processed_count=processed_count,
        created_count=created_count,
        duplicate_count=duplicate_count,
        skipped_count=skipped_count,
        failed_count=failed_count,
        duration_ms=duration_ms,
        record_errors=record_errors,
    )
