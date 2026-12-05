from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import func, select
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import IngestionRun, JobSource
from app.schemas.source import (
    IngestionRunListResponse,
    IngestionRunResponse,
    IngestionTriggerResponse,
    JobSourceResponse,
    JobSourceScheduleUpdate,
    JobSourceUpdate,
)
from app.services.ingestion import (
    SourceAlreadyRunningError,
    SourceConfigError,
    SourceDisabledError,
    UnknownSourceError,
    execute_source_ingestion,
    is_source_running,
    scheduler_service,
)

router = APIRouter(prefix="/sources", tags=["sources"])


class GreenhouseIngestRequest(BaseModel):
    board_token: str = Field(..., min_length=1, max_length=150)
    company_name: Optional[str] = Field(default=None, max_length=200)

    @field_validator("board_token")
    @classmethod
    def clean_board_token(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("board_token cannot be empty")
        return cleaned


def _to_source_response(source: JobSource) -> JobSourceResponse:
    base = JobSourceResponse.model_validate(source)
    base.next_run_at = scheduler_service.get_next_run_time(source.id)
    base.is_running = is_source_running(source.id)
    return base


def _get_or_create_greenhouse_source(
    db: Session, board_token: str, company_name: Optional[str]
) -> JobSource:
    source_name = f"greenhouse:{board_token}"
    source_row = db.scalars(
        select(JobSource).where(JobSource.name == source_name).limit(1)
    ).first()

    config = {"board_token": board_token}
    if company_name:
        config["company_name"] = company_name.strip()

    if source_row is None:
        source_row = JobSource(
            name=source_name,
            source_type="greenhouse",
            base_url=f"https://boards-api.greenhouse.io/v1/boards/{board_token}/jobs",
            config=config,
            is_active=True,
        )
        db.add(source_row)
        db.commit()
        db.refresh(source_row)
        scheduler_service.sync_source_schedule(source_row)
    elif company_name:
        source_row.config = {**(source_row.config or {}), **config}
        db.commit()
        db.refresh(source_row)

    return source_row


@router.get("", response_model=list[JobSourceResponse])
def list_sources(db: Session = Depends(get_db)) -> list[JobSourceResponse]:
    """List all configured job sources with scheduling status."""
    try:
        sources = list(
            db.scalars(select(JobSource).order_by(JobSource.id.asc())).all()
        )
        return [_to_source_response(s) for s in sources]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while listing sources.",
        ) from exc


@router.get("/{source_id}", response_model=JobSourceResponse)
def get_source(source_id: int, db: Session = Depends(get_db)) -> JobSourceResponse:
    """Retrieve a specific configured job source."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"JobSource {source_id} not found.",
        )
    return _to_source_response(source)


@router.patch("/{source_id}", response_model=JobSourceResponse)
def update_source(
    source_id: int,
    payload: JobSourceUpdate,
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Enable/disable a job source or update its configuration."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"JobSource {source_id} not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    try:
        for field, value in updates.items():
            setattr(source, field, value)
        db.commit()
        db.refresh(source)
        scheduler_service.sync_source_schedule(source)
        return _to_source_response(source)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating source.",
        ) from exc


@router.patch("/{source_id}/schedule", response_model=JobSourceResponse)
def update_source_schedule(
    source_id: int,
    payload: JobSourceScheduleUpdate,
    db: Session = Depends(get_db),
) -> JobSourceResponse:
    """Update automatic collection schedule settings for a job source."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"JobSource {source_id} not found.",
        )

    updates = payload.model_dump(exclude_unset=True)
    try:
        for field, value in updates.items():
            setattr(source, field, value)
        db.commit()
        db.refresh(source)
        scheduler_service.sync_source_schedule(source)
        return _to_source_response(source)
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating source schedule.",
        ) from exc


@router.post("/greenhouse/ingest", response_model=IngestionTriggerResponse)
def ingest_greenhouse_board(
    payload: GreenhouseIngestRequest,
    db: Session = Depends(get_db),
) -> IngestionTriggerResponse:
    """Backward-compatible manual trigger for a public Greenhouse job board."""
    try:
        source_row = _get_or_create_greenhouse_source(
            db, payload.board_token, payload.company_name
        )
    except SQLAlchemyError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while configuring Greenhouse source.",
        ) from exc

    try:
        run, result = execute_source_ingestion(db, source_row, trigger_type="manual")
        return IngestionTriggerResponse(run_id=run.id, **result.model_dump())
    except SourceAlreadyRunningError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (SourceDisabledError, SourceConfigError, UnknownSourceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.post("/{source_id}/ingest", response_model=IngestionTriggerResponse)
def ingest_source_by_id(
    source_id: int, db: Session = Depends(get_db)
) -> IngestionTriggerResponse:
    """Manually trigger ingestion for a configured JobSource by database ID."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"JobSource {source_id} not found.",
        )

    try:
        run, result = execute_source_ingestion(db, source, trigger_type="manual")
        return IngestionTriggerResponse(run_id=run.id, **result.model_dump())
    except SourceAlreadyRunningError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except (SourceDisabledError, SourceConfigError, UnknownSourceError) as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc


@router.get("/{source_id}/runs", response_model=IngestionRunListResponse)
def list_source_runs(
    source_id: int,
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> IngestionRunListResponse:
    """List paginated ingestion execution history for a specific source."""
    source = db.get(JobSource, source_id)
    if source is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"JobSource {source_id} not found.",
        )

    total = (
        db.scalar(
            select(func.count(IngestionRun.id)).where(
                IngestionRun.source_id == source_id
            )
        )
        or 0
    )
    runs = list(
        db.scalars(
            select(IngestionRun)
            .where(IngestionRun.source_id == source_id)
            .order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return IngestionRunListResponse(
        items=[IngestionRunResponse.model_validate(r) for r in runs],
        total=total,
        limit=limit,
        offset=offset,
    )
