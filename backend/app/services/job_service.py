from datetime import datetime, timedelta, timezone
from typing import Optional

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models.job import Job, JobSource
from app.models.match import Application, JobMatch
from app.schemas.job import JobCreate, JobSortOption, JobStatsResponse, JobUpdate
from app.services.deduplication_service import (
    DeduplicationResult,
    check_duplicate_job,
    generate_job_fingerprint,
)
from app.services.profile_job_matching_service import mark_job_matches_stale
from app.services.normalization_service import (
    normalize_company,
    normalize_description,
    normalize_location,
    normalize_title,
    normalize_url,
)


class DuplicateJobError(Exception):
    """Raised when a duplicate job is detected by the deduplication engine."""

    def __init__(
        self,
        message: str = "Duplicate job detected.",
        result: Optional[DeduplicationResult] = None,
    ) -> None:
        super().__init__(message)
        self.result = result


class JobValidationError(Exception):
    """Raised when cross-field or reference validation fails."""


def _is_unique_violation(exc: IntegrityError) -> bool:
    orig = getattr(exc, "orig", None)
    sqlstate = getattr(orig, "sqlstate", None) or getattr(orig, "pgcode", None)
    if sqlstate == "23505":
        return True
    msg = str(orig or exc).lower()
    return "unique constraint" in msg or "duplicate key" in msg


def create_job(db: Session, payload: JobCreate) -> Job:
    """Create a job in the shared job pool after running deduplication checks."""
    if payload.source_id is not None:
        source = db.get(JobSource, payload.source_id)
        if source is None:
            raise JobValidationError(f"JobSource {payload.source_id} does not exist.")

    norm_url = normalize_url(payload.url)
    dedup_result = check_duplicate_job(
        db,
        source_id=payload.source_id,
        external_id=payload.external_id,
        url=payload.url,
        company=payload.company,
        title=payload.title,
        location=payload.location,
    )
    if dedup_result.is_duplicate:
        raise DuplicateJobError(
            f"Duplicate job detected via {dedup_result.strategy} "
            f"(existing_job_id={dedup_result.existing_job_id}).",
            result=dedup_result,
        )

    data = payload.model_dump()
    data["title"] = normalize_title(data["title"])
    data["company"] = normalize_company(data["company"])
    data["location"] = normalize_location(data.get("location"))
    data["description"] = normalize_description(data.get("description"))

    try:
        job = Job(
            **data,
            normalized_url=norm_url,
            dedup_hash=dedup_result.fingerprint or "",
        )
        db.add(job)
        db.commit()
        db.refresh(job)
        return job
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_violation(exc):
            raise DuplicateJobError(
                "Duplicate job detected by database uniqueness constraint."
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise


_SORT_ORDER_MAP: dict[JobSortOption, tuple] = {
    "newest": (Job.ingested_at.desc(), Job.id.desc()),
    "oldest": (Job.ingested_at.asc(), Job.id.asc()),
    "recently_updated": (Job.updated_at.desc(), Job.id.desc()),
    "title_asc": (func.lower(Job.title).asc(), Job.id.asc()),
    "company_asc": (func.lower(Job.company).asc(), Job.id.asc()),
}


def list_jobs(
    db: Session,
    *,
    search: Optional[str] = None,
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: Optional[str] = None,
    status: Optional[str] = None,
    remote_type: Optional[str] = None,
    employment_type: Optional[str] = None,
    source_name: Optional[str] = None,
    sort_by: JobSortOption = "newest",
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[Job], int]:
    """List jobs with keyword search, database filters, sorting, and pagination."""
    stmt = select(Job)
    count_stmt = select(func.count(Job.id))

    if search and search.strip():
        pattern = f"%{search.strip()}%"
        search_filter = or_(
            Job.title.ilike(pattern),
            Job.company.ilike(pattern),
            Job.location.ilike(pattern),
            Job.description.ilike(pattern),
        )
        stmt = stmt.where(search_filter)
        count_stmt = count_stmt.where(search_filter)

    if title and title.strip():
        pattern = f"%{title.strip()}%"
        stmt = stmt.where(Job.title.ilike(pattern))
        count_stmt = count_stmt.where(Job.title.ilike(pattern))
    if company and company.strip():
        pattern = f"%{company.strip()}%"
        stmt = stmt.where(Job.company.ilike(pattern))
        count_stmt = count_stmt.where(Job.company.ilike(pattern))
    if location and location.strip():
        pattern = f"%{location.strip()}%"
        stmt = stmt.where(Job.location.ilike(pattern))
        count_stmt = count_stmt.where(Job.location.ilike(pattern))
    if status:
        stmt = stmt.where(Job.status == status)
        count_stmt = count_stmt.where(Job.status == status)
    if remote_type:
        stmt = stmt.where(Job.remote_type == remote_type)
        count_stmt = count_stmt.where(Job.remote_type == remote_type)
    if employment_type:
        stmt = stmt.where(Job.employment_type == employment_type)
        count_stmt = count_stmt.where(Job.employment_type == employment_type)
    if source_name and source_name.strip():
        pattern = f"%{source_name.strip()}%"
        stmt = stmt.where(Job.source_name.ilike(pattern))
        count_stmt = count_stmt.where(Job.source_name.ilike(pattern))

    order_clauses = _SORT_ORDER_MAP[sort_by]
    total = db.scalar(count_stmt) or 0
    items = list(
        db.scalars(
            stmt.order_by(*order_clauses)
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return items, total


def get_job_stats(db: Session) -> JobStatsResponse:
    """Compute real-time job pool statistics directly from PostgreSQL."""
    total_jobs = db.scalar(select(func.count(Job.id))) or 0

    status_rows = db.execute(
        select(Job.status, func.count(Job.id)).group_by(Job.status)
    ).all()
    status_counts = {row[0]: int(row[1]) for row in status_rows}

    remote_rows = db.execute(
        select(Job.remote_type, func.count(Job.id)).group_by(Job.remote_type)
    ).all()
    remote_counts = {row[0]: int(row[1]) for row in remote_rows}

    emp_rows = db.execute(
        select(Job.employment_type, func.count(Job.id)).group_by(Job.employment_type)
    ).all()
    emp_counts = {row[0]: int(row[1]) for row in emp_rows}

    cutoff_7d = datetime.now(timezone.utc) - timedelta(days=7)
    recent_jobs_7d = (
        db.scalar(
            select(func.count(Job.id)).where(Job.ingested_at >= cutoff_7d)
        )
        or 0
    )

    return JobStatsResponse(
        total_jobs=total_jobs,
        active_jobs=status_counts.get("active", 0),
        expired_jobs=status_counts.get("expired", 0),
        archived_jobs=status_counts.get("archived", 0),
        remote_jobs=remote_counts.get("remote", 0),
        hybrid_jobs=remote_counts.get("hybrid", 0),
        onsite_jobs=remote_counts.get("onsite", 0),
        unknown_arrangement_jobs=remote_counts.get("unknown", 0),
        recent_jobs_7d=recent_jobs_7d,
        employment_type_breakdown=emp_counts,
    )


def get_job(db: Session, job_id: int) -> Optional[Job]:
    """Retrieve a single job by ID."""
    return db.get(Job, job_id)


def update_job(db: Session, job: Job, payload: JobUpdate) -> Job:
    """Update an existing job while preserving unchanged fields."""
    updates = payload.model_dump(exclude_unset=True)

    new_min = updates.get("salary_min", job.salary_min)
    new_max = updates.get("salary_max", job.salary_max)
    if new_min is not None and new_max is not None and new_max < new_min:
        raise JobValidationError(
            "salary_max must be greater than or equal to salary_min."
        )

    if "source_id" in updates and updates["source_id"] is not None:
        if db.get(JobSource, updates["source_id"]) is None:
            raise JobValidationError(
                f"JobSource {updates['source_id']} does not exist."
            )

    if "source_id" in updates or "external_id" in updates:
        new_source_id = updates.get("source_id", job.source_id)
        new_external_id = updates.get("external_id", job.external_id)
        if new_source_id is not None and new_external_id and new_external_id.strip():
            dup_source = check_duplicate_job(
                db,
                source_id=new_source_id,
                external_id=new_external_id,
                exclude_job_id=job.id,
            )
            if dup_source.is_duplicate and dup_source.strategy == "source_identity":
                raise DuplicateJobError(
                    f"Another job already uses this source_id and external_id "
                    f"(existing_job_id={dup_source.existing_job_id}).",
                    result=dup_source,
                )

    if "url" in updates:
        norm_url = normalize_url(updates["url"])
        if norm_url is not None:
            dup_url = check_duplicate_job(
                db,
                url=updates["url"],
                exclude_job_id=job.id,
            )
            if dup_url.is_duplicate and dup_url.strategy == "normalized_url":
                raise DuplicateJobError(
                    f"Another job with this URL already exists "
                    f"(existing_job_id={dup_url.existing_job_id}).",
                    result=dup_url,
                )
        updates["normalized_url"] = norm_url

    try:
        for field, value in updates.items():
            setattr(job, field, value)

        if any(k in updates for k in ("company", "title", "location")):
            job.dedup_hash = (
                generate_job_fingerprint(
                    company=job.company,
                    title=job.title,
                    location=job.location,
                )
                or ""
            )

        if any(k in updates for k in ("title", "description")):
            job.extraction_status = "pending"
            job.extracted_requirements = None
            job.extraction_version = None
            job.extracted_at = None
            job.ai_analysis_status = "pending"
            job.ai_analysis = None
            job.ai_analysis_version = None
            job.ai_provider = None
            job.ai_model = None
            job.ai_analyzed_at = None
            job.ai_analysis_error = None

        if any(
            k in updates
            for k in (
                "title",
                "description",
                "location",
                "remote_type",
                "employment_type",
                "status",
                "posted_at",
                "expires_at",
            )
        ):
            mark_job_matches_stale(db, job.id)

        db.commit()
        db.refresh(job)
        return job
    except IntegrityError as exc:
        db.rollback()
        if _is_unique_violation(exc):
            raise DuplicateJobError(
                "Duplicate job detected by database uniqueness constraint."
            ) from exc
        raise
    except Exception:
        db.rollback()
        raise


def delete_or_archive_job(db: Session, job: Job) -> tuple[str, str]:
    """Archive job if it has match/application history; otherwise delete it safely."""
    has_matches = (
        db.scalar(
            select(func.count(JobMatch.id)).where(JobMatch.job_id == job.id)
        )
        or 0
    ) > 0
    has_applications = (
        db.scalar(
            select(func.count(Application.id)).where(Application.job_id == job.id)
        )
        or 0
    ) > 0

    try:
        if has_matches or has_applications:
            job.status = "archived"
            mark_job_matches_stale(db, job.id)
            db.commit()
            return "archived", job.status

        db.delete(job)
        db.commit()
        return "deleted", "deleted"
    except Exception:
        db.rollback()
        raise
