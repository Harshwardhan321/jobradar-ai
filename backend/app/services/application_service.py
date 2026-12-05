"""Profile-scoped Application Tracking & Priority Synchronization Service (Stage 4.7.2)."""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, joinedload

from app.models.job import Job
from app.models.match import Application, JobMatch
from app.models.user import UserProfile
from app.schemas.application import (
    ApplicationCreate,
    ApplicationJobSummary,
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationUpdate,
)
from app.schemas.match import EligibilityStatus
from app.services.priority_scoring_service import (
    compute_priority_score,
    refresh_profile_priority_ranks,
)
from app.services.profile_job_matching_service import MATCHING_VERSION

APPLIED_STATUSES: frozenset[str] = frozenset({"applied", "interviewing", "offer"})


class ApplicationNotFoundError(Exception):
    """Raised when an application does not exist for the requested profile."""


class ApplicationTargetNotFoundError(Exception):
    """Raised when the referenced profile or job does not exist."""


class DuplicateApplicationError(Exception):
    """Raised when creating a duplicate (profile_id, job_id) application."""


def _to_response(app: Application) -> ApplicationResponse:
    job_summary = (
        ApplicationJobSummary.model_validate(app.job) if app.job is not None else None
    )
    return ApplicationResponse(
        id=app.id,
        profile_id=app.profile_id,
        job_id=app.job_id,
        status=app.status,  # type: ignore[arg-type]
        notes=app.notes,
        applied_at=app.applied_at,
        created_at=app.created_at,
        updated_at=app.updated_at,
        job_summary=job_summary,
    )


def _extract_eligibility_status(job_match: JobMatch) -> EligibilityStatus:
    if isinstance(job_match.match_details, dict):
        ea = job_match.match_details.get("eligibility_assessment")
        if isinstance(ea, dict):
            status = ea.get("status")
            if status in (
                "likely_eligible",
                "potential_concern",
                "likely_ineligible",
                "insufficient_information",
            ):
                return status  # type: ignore[return-value]
    return "insufficient_information"


def sync_match_priority_for_application(
    db: Session,
    *,
    profile_id: int,
    job_id: int,
    application_status: Optional[str],
) -> None:
    """Recompute priority_score, ranking_factors, and profile ranks for (profile_id, job_id)."""
    job_match = db.scalars(
        select(JobMatch)
        .options(joinedload(JobMatch.job))
        .where(JobMatch.profile_id == profile_id, JobMatch.job_id == job_id)
        .limit(1)
    ).first()
    if job_match is None:
        return

    job = job_match.job or db.get(Job, job_id)
    if job is None:
        return

    elig_status = _extract_eligibility_status(job_match)
    ranking_factors = compute_priority_score(
        job=job,
        match_score=job_match.match_score,
        eligibility_status=elig_status,
        application_status=application_status,
    )
    job_match.priority_score = ranking_factors.priority_score
    job_match.ranking_factors = ranking_factors.model_dump(mode="json")

    refresh_profile_priority_ranks(
        db, profile_id, current_matching_version=MATCHING_VERSION
    )


def _ensure_profile_exists(db: Session, profile_id: int) -> None:
    exists = db.scalar(
        select(UserProfile.id).where(UserProfile.id == profile_id).limit(1)
    )
    if exists is None:
        raise ApplicationTargetNotFoundError(f"Profile {profile_id} not found")


def list_applications(
    db: Session,
    profile_id: int,
    *,
    status: Optional[ApplicationStatus] = None,
    limit: int = 20,
    offset: int = 0,
) -> ApplicationListResponse:
    """List applications scoped to a single profile with eager-loaded job summary."""
    _ensure_profile_exists(db, profile_id)

    stmt = (
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.profile_id == profile_id)
    )
    count_stmt = select(func.count(Application.id)).where(
        Application.profile_id == profile_id
    )

    if status is not None:
        stmt = stmt.where(Application.status == status)
        count_stmt = count_stmt.where(Application.status == status)

    total = db.scalar(count_stmt) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Application.updated_at.desc(), Application.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return ApplicationListResponse(
        items=[_to_response(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


def get_application(
    db: Session, profile_id: int, application_id: int
) -> ApplicationResponse:
    """Retrieve a single application strictly scoped to profile_id."""
    _ensure_profile_exists(db, profile_id)
    row = db.scalars(
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.id == application_id, Application.profile_id == profile_id)
        .limit(1)
    ).first()
    if row is None:
        raise ApplicationNotFoundError(
            f"Application {application_id} not found for profile {profile_id}"
        )
    return _to_response(row)


def create_application(
    db: Session, profile_id: int, payload: ApplicationCreate
) -> ApplicationResponse:
    """Create a profile-scoped application and synchronize JobMatch priority atomically."""
    _ensure_profile_exists(db, profile_id)

    job = db.get(Job, payload.job_id)
    if job is None:
        raise ApplicationTargetNotFoundError(f"Job {payload.job_id} not found")

    existing = db.scalar(
        select(Application.id)
        .where(
            Application.profile_id == profile_id,
            Application.job_id == payload.job_id,
        )
        .limit(1)
    )
    if existing is not None:
        raise DuplicateApplicationError(
            f"Application already exists for profile {profile_id} and job {payload.job_id}"
        )

    applied_at = payload.applied_at
    if applied_at is None and payload.status in APPLIED_STATUSES:
        applied_at = datetime.now(timezone.utc)

    app_row = Application(
        profile_id=profile_id,
        job_id=payload.job_id,
        status=payload.status,
        notes=payload.notes,
        applied_at=applied_at,
    )

    try:
        db.add(app_row)
        db.flush()
        sync_match_priority_for_application(
            db,
            profile_id=profile_id,
            job_id=payload.job_id,
            application_status=app_row.status,
        )
        db.commit()
        db.refresh(app_row)
        # Ensure job relationship is populated for response
        _ = app_row.job
        return _to_response(app_row)
    except IntegrityError as exc:
        db.rollback()
        raise DuplicateApplicationError(
            f"Application already exists for profile {profile_id} and job {payload.job_id}"
        ) from exc
    except Exception:
        db.rollback()
        raise


def update_application(
    db: Session,
    profile_id: int,
    application_id: int,
    payload: ApplicationUpdate,
) -> ApplicationResponse:
    """Update application status/notes/applied_at and synchronize priority atomically."""
    _ensure_profile_exists(db, profile_id)
    app_row = db.scalars(
        select(Application)
        .options(joinedload(Application.job))
        .where(Application.id == application_id, Application.profile_id == profile_id)
        .limit(1)
    ).first()
    if app_row is None:
        raise ApplicationNotFoundError(
            f"Application {application_id} not found for profile {profile_id}"
        )

    fields_set = payload.model_fields_set
    if "status" in fields_set and payload.status is not None:
        app_row.status = payload.status
    if "notes" in fields_set:
        app_row.notes = payload.notes

    if "applied_at" in fields_set:
        app_row.applied_at = payload.applied_at
    elif (
        "status" in fields_set
        and payload.status in APPLIED_STATUSES
        and app_row.applied_at is None
    ):
        app_row.applied_at = datetime.now(timezone.utc)

    try:
        db.flush()
        sync_match_priority_for_application(
            db,
            profile_id=profile_id,
            job_id=app_row.job_id,
            application_status=app_row.status,
        )
        db.commit()
        db.refresh(app_row)
        return _to_response(app_row)
    except Exception:
        db.rollback()
        raise


def delete_application(db: Session, profile_id: int, application_id: int) -> None:
    """Delete application and recompute priority as untracked atomically."""
    _ensure_profile_exists(db, profile_id)
    app_row = db.scalars(
        select(Application)
        .where(Application.id == application_id, Application.profile_id == profile_id)
        .limit(1)
    ).first()
    if app_row is None:
        raise ApplicationNotFoundError(
            f"Application {application_id} not found for profile {profile_id}"
        )

    job_id = app_row.job_id
    try:
        db.delete(app_row)
        db.flush()
        sync_match_priority_for_application(
            db,
            profile_id=profile_id,
            job_id=job_id,
            application_status=None,
        )
        db.commit()
    except Exception:
        db.rollback()
        raise
