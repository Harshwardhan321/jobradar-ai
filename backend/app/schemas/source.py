from datetime import datetime
from typing import Any, Optional

from pydantic import BaseModel, ConfigDict, Field

from app.services.ingestion.models import IngestionResult


class JobSourceUpdate(BaseModel):
    is_active: Optional[bool] = None
    base_url: Optional[str] = Field(default=None, min_length=1, max_length=500)
    config: Optional[dict[str, Any]] = None


class JobSourceScheduleUpdate(BaseModel):
    schedule_enabled: Optional[bool] = None
    collection_interval_minutes: Optional[int] = Field(
        default=None, ge=5, le=10080
    )


class JobSourceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    source_type: str
    base_url: str
    config: Optional[dict[str, Any]] = None
    is_active: bool
    schedule_enabled: bool
    collection_interval_minutes: int
    last_synced_at: Optional[datetime] = None
    next_run_at: Optional[datetime] = None
    is_running: bool = False
    created_at: datetime
    updated_at: datetime


class IngestionTriggerResponse(IngestionResult):
    run_id: int


class IngestionRunResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    source_id: int
    trigger_type: str
    started_at: datetime
    completed_at: Optional[datetime] = None
    status: str
    total_fetched: int
    processed_count: int
    created_count: int
    duplicate_count: int
    skipped_count: int
    failed_count: int
    duration_ms: int
    source_error: Optional[str] = None
    record_errors: Optional[list[dict[str, Any]]] = None


class IngestionRunListResponse(BaseModel):
    items: list[IngestionRunResponse]
    total: int
    limit: int
    offset: int
