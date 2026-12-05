from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.models.job import IngestionRun
from app.schemas.source import IngestionRunListResponse, IngestionRunResponse

router = APIRouter(prefix="/ingestion-runs", tags=["ingestion-runs"])


@router.get("", response_model=IngestionRunListResponse)
def list_ingestion_runs(
    source_id: Optional[int] = Query(default=None),
    run_status: Optional[str] = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> IngestionRunListResponse:
    """List paginated ingestion execution history across all sources."""
    stmt = select(IngestionRun)
    count_stmt = select(func.count(IngestionRun.id))

    if source_id is not None:
        stmt = stmt.where(IngestionRun.source_id == source_id)
        count_stmt = count_stmt.where(IngestionRun.source_id == source_id)
    if run_status:
        stmt = stmt.where(IngestionRun.status == run_status)
        count_stmt = count_stmt.where(IngestionRun.status == run_status)

    total = db.scalar(count_stmt) or 0
    runs = list(
        db.scalars(
            stmt.order_by(IngestionRun.started_at.desc(), IngestionRun.id.desc())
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


@router.get("/{run_id}", response_model=IngestionRunResponse)
def get_ingestion_run(
    run_id: int, db: Session = Depends(get_db)
) -> IngestionRunResponse:
    """Retrieve a specific ingestion run record."""
    run = db.get(IngestionRun, run_id)
    if run is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"IngestionRun {run_id} not found.",
        )
    return IngestionRunResponse.model_validate(run)
