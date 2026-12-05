from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.ai_analysis import JobAIAnalysisResponse, JobAnalyzeRequest
from app.schemas.extraction import (
    BatchExtractionRequest,
    BatchExtractionResponse,
    JobExtractionResponse,
)
from app.schemas.job import (
    EmploymentType,
    JobCreate,
    JobDeleteResponse,
    JobListResponse,
    JobResponse,
    JobSortOption,
    JobStatsResponse,
    JobStatus,
    JobUpdate,
    WorkArrangement,
)
from app.services import (
    job_ai_analysis_service,
    job_extraction_service,
    job_service,
)
from app.services.ai import AIProviderError
from app.services.job_ai_analysis_service import AIAnalysisInputError
from app.services.job_service import DuplicateJobError, JobValidationError

router = APIRouter(prefix="/jobs", tags=["jobs"])


@router.post("", response_model=JobResponse, status_code=status.HTTP_201_CREATED)
def create_job(
    payload: JobCreate, db: Session = Depends(get_db)
) -> JobResponse:
    """Create a job manually in the shared job pool."""
    try:
        job = job_service.create_job(db, payload)
        return JobResponse.model_validate(job)
    except DuplicateJobError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(exc),
                "existing_job_id": exc.result.existing_job_id if exc.result else None,
                "strategy": exc.result.strategy if exc.result else None,
                "fingerprint": exc.result.fingerprint if exc.result else None,
            },
        ) from exc
    except JobValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating job",
        ) from exc


@router.get("/stats", response_model=JobStatsResponse)
def get_job_stats(db: Session = Depends(get_db)) -> JobStatsResponse:
    """Return dashboard statistics derived from stored jobs."""
    try:
        return job_service.get_job_stats(db)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while computing job statistics",
        ) from exc


@router.get("", response_model=JobListResponse)
def list_jobs(
    search: Optional[str] = Query(default=None),
    title: Optional[str] = Query(default=None),
    company: Optional[str] = Query(default=None),
    location: Optional[str] = Query(default=None),
    job_status: Optional[JobStatus] = Query(default=None, alias="status"),
    remote_type: Optional[WorkArrangement] = Query(default=None),
    employment_type: Optional[EmploymentType] = Query(default=None),
    source_name: Optional[str] = Query(default=None),
    sort_by: JobSortOption = Query(default="newest"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> JobListResponse:
    """List jobs with search, filters, sorting, and pagination."""
    try:
        items, total = job_service.list_jobs(
            db,
            search=search,
            title=title,
            company=company,
            location=location,
            status=job_status,
            remote_type=remote_type,
            employment_type=employment_type,
            source_name=source_name,
            sort_by=sort_by,
            limit=limit,
            offset=offset,
        )
        return JobListResponse(
            items=[JobResponse.model_validate(j) for j in items],
            total=total,
            limit=limit,
            offset=offset,
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while listing jobs",
        ) from exc


@router.get("/{job_id}", response_model=JobResponse)
def get_job(job_id: int, db: Session = Depends(get_db)) -> JobResponse:
    """Retrieve a specific job by ID."""
    try:
        job = job_service.get_job(db, job_id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while retrieving job",
        ) from exc

    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    return JobResponse.model_validate(job)


@router.put("/{job_id}", response_model=JobResponse)
def update_job(
    job_id: int, payload: JobUpdate, db: Session = Depends(get_db)
) -> JobResponse:
    """Update an existing job while preserving unchanged fields."""
    try:
        job = job_service.get_job(db, job_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job {job_id} not found",
            )
        updated = job_service.update_job(db, job, payload)
        return JobResponse.model_validate(updated)
    except HTTPException:
        raise
    except DuplicateJobError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail={
                "message": str(exc),
                "existing_job_id": exc.result.existing_job_id if exc.result else None,
                "strategy": exc.result.strategy if exc.result else None,
                "fingerprint": exc.result.fingerprint if exc.result else None,
            },
        ) from exc
    except JobValidationError as exc:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating job",
        ) from exc


@router.delete("/{job_id}", response_model=JobDeleteResponse)
def delete_job(job_id: int, db: Session = Depends(get_db)) -> JobDeleteResponse:
    """Archive a job if it has match/application history; otherwise delete it."""
    try:
        job = job_service.get_job(db, job_id)
        if job is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Job {job_id} not found",
            )
        action, final_status = job_service.delete_or_archive_job(db, job)
        return JobDeleteResponse(id=job_id, action=action, status=final_status)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while deleting job",
        ) from exc


@router.post("/extract-requirements/batch", response_model=BatchExtractionResponse)
def extract_requirements_batch(
    payload: BatchExtractionRequest,
    db: Session = Depends(get_db),
) -> BatchExtractionResponse:
    """Deterministically extract requirements for a bounded batch of jobs."""
    try:
        return job_extraction_service.extract_batch_jobs(db, payload)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error during batch requirement extraction",
        ) from exc


@router.post("/{job_id}/extract-requirements", response_model=JobExtractionResponse)
def extract_job_requirements_endpoint(
    job_id: int,
    db: Session = Depends(get_db),
) -> JobExtractionResponse:
    """Extract and persist structured requirements for a single job."""
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    try:
        return job_extraction_service.extract_and_persist_job(db, job)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving extracted requirements",
        ) from exc


@router.get("/{job_id}/requirements", response_model=JobExtractionResponse)
def get_job_requirements_endpoint(
    job_id: int,
    db: Session = Depends(get_db),
) -> JobExtractionResponse:
    """Retrieve persisted extracted requirements for a job."""
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    return job_extraction_service.get_job_extraction(job)


@router.post("/{job_id}/analyze", response_model=JobAIAnalysisResponse)
def analyze_job_endpoint(
    job_id: int,
    payload: Optional[JobAnalyzeRequest] = None,
    db: Session = Depends(get_db),
) -> JobAIAnalysisResponse:
    """Explicitly trigger AI job analysis for a single job."""
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    force = payload.force if payload is not None else False
    try:
        return job_ai_analysis_service.analyze_job(db, job, force=force)
    except AIAnalysisInputError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc
    except AIProviderError as exc:
        raise HTTPException(
            status_code=exc.status_code or status.HTTP_502_BAD_GATEWAY,
            detail=exc.message,
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving AI job analysis",
        ) from exc


@router.get("/{job_id}/analysis", response_model=JobAIAnalysisResponse)
def get_job_analysis_endpoint(
    job_id: int,
    db: Session = Depends(get_db),
) -> JobAIAnalysisResponse:
    """Retrieve persisted AI analysis and status for a job."""
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    return job_ai_analysis_service.get_job_analysis(job)
