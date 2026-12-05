"""Single-process APScheduler service for automated job collection.

Uses an in-memory APScheduler BackgroundScheduler and reconstructs schedules
from PostgreSQL JobSource records on application startup. Not safe for
multi-worker API deployments without an external distributed lock/scheduler.
"""

import logging
from collections.abc import Callable
from datetime import datetime
from typing import Optional

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.interval import IntervalTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.database import SessionLocal
from app.models.job import JobSource
from app.services.ingestion.executor import (
    SourceAlreadyRunningError,
    SourceConfigError,
    SourceDisabledError,
    execute_source_ingestion,
)

logger = logging.getLogger(__name__)

DEFAULT_INTERVAL_MINUTES = 360  # 6 hours
MIN_INTERVAL_MINUTES = 5
MAX_INTERVAL_MINUTES = 10080  # 7 days


class IngestionSchedulerService:
    """Manages APScheduler lifecycle and per-source interval jobs."""

    def __init__(
        self, db_factory: Callable[[], Session] = SessionLocal
    ) -> None:
        self._db_factory = db_factory
        self._scheduler: Optional[BackgroundScheduler] = None

    @property
    def is_running(self) -> bool:
        return self._scheduler is not None and self._scheduler.running

    @staticmethod
    def _job_id(source_id: int) -> str:
        return f"source_ingestion:{source_id}"

    def start(self) -> None:
        """Initialize, reconstruct schedules from PostgreSQL, and start APScheduler."""
        if self.is_running:
            return

        self._scheduler = BackgroundScheduler(timezone="UTC")
        self.rebuild_schedules()
        self._scheduler.start()
        logger.info("Ingestion scheduler started.")

    def shutdown(self) -> None:
        """Shut down APScheduler cleanly if running."""
        if self._scheduler is not None:
            if self._scheduler.running:
                self._scheduler.shutdown(wait=False)
            self._scheduler = None
            logger.info("Ingestion scheduler shut down.")

    def rebuild_schedules(self) -> int:
        """Load all active, schedule-enabled sources and register interval jobs."""
        if self._scheduler is None:
            return 0

        self._scheduler.remove_all_jobs()
        scheduled_count = 0

        with self._db_factory() as db:
            sources = list(
                db.scalars(
                    select(JobSource).where(
                        JobSource.is_active.is_(True),
                        JobSource.schedule_enabled.is_(True),
                    )
                ).all()
            )
            for source in sources:
                self.sync_source_schedule(source)
                scheduled_count += 1

        logger.info("Rebuilt %d scheduled source job(s).", scheduled_count)
        return scheduled_count

    def sync_source_schedule(self, source: JobSource) -> None:
        """Register, update, or remove a source's scheduled job based on its state."""
        if self._scheduler is None:
            return

        job_id = self._job_id(source.id)
        if not source.is_active or not source.schedule_enabled:
            self.remove_source_schedule(source.id)
            return

        interval_minutes = max(
            MIN_INTERVAL_MINUTES,
            min(MAX_INTERVAL_MINUTES, source.collection_interval_minutes),
        )
        self._scheduler.add_job(
            self._run_scheduled_source,
            trigger=IntervalTrigger(minutes=interval_minutes),
            args=[source.id],
            id=job_id,
            name=f"Ingest {source.name}",
            max_instances=1,
            coalesce=True,
            replace_existing=True,
        )

    def remove_source_schedule(self, source_id: int) -> None:
        """Remove a scheduled job for a source if it exists."""
        if self._scheduler is None:
            return
        job_id = self._job_id(source_id)
        if self._scheduler.get_job(job_id) is not None:
            self._scheduler.remove_job(job_id)

    def get_next_run_time(self, source_id: int) -> Optional[datetime]:
        """Return the next scheduled run time for a source, if scheduled."""
        if self._scheduler is None:
            return None
        job = self._scheduler.get_job(self._job_id(source_id))
        return job.next_run_time if job is not None else None

    def _run_scheduled_source(self, source_id: int) -> None:
        """Execute a scheduled ingestion run safely without crashing the scheduler."""
        try:
            with self._db_factory() as db:
                source = db.get(JobSource, source_id)
                if source is None or not source.is_active or not source.schedule_enabled:
                    logger.info("Skipping scheduled run for inactive/missing source %s.", source_id)
                    return

                _, result = execute_source_ingestion(
                    db, source, trigger_type="scheduled"
                )
                logger.info(
                    "Scheduled run for source %s (%s): status=%s created=%d dup=%d failed=%d",
                    source.id,
                    source.name,
                    result.status,
                    result.created_count,
                    result.duplicate_count,
                    result.failed_count,
                )
        except SourceAlreadyRunningError:
            logger.warning(
                "Skipped scheduled run for source %s because a run is already active.",
                source_id,
            )
        except (SourceDisabledError, SourceConfigError) as exc:
            logger.warning("Scheduled run skipped for source %s: %s", source_id, exc)
        except Exception:
            logger.exception("Unexpected error during scheduled run for source %s.", source_id)


scheduler_service = IngestionSchedulerService()
