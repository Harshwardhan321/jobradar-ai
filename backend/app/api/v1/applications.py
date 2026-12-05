from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.application import (
    ApplicationCreate,
    ApplicationListResponse,
    ApplicationResponse,
    ApplicationStatus,
    ApplicationUpdate,
)
from app.services import application_service
from app.services.application_service import (
    ApplicationNotFoundError,
    ApplicationTargetNotFoundError,
    DuplicateApplicationError,
)

router = APIRouter(prefix="/profiles", tags=["applications"])


@router.get("/{profile_id}/applications", response_model=ApplicationListResponse)
def list_applications_endpoint(
    profile_id: int,
    status_filter: Optional[ApplicationStatus] = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ApplicationListResponse:
    """List applications scoped to a specific career profile."""
    try:
        return application_service.list_applications(
            db, profile_id, status=status_filter, limit=limit, offset=offset
        )
    except ApplicationTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while listing applications",
        ) from exc


@router.get(
    "/{profile_id}/applications/{application_id}",
    response_model=ApplicationResponse,
)
def get_application_endpoint(
    profile_id: int,
    application_id: int,
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Retrieve a single application scoped to a profile."""
    try:
        return application_service.get_application(db, profile_id, application_id)
    except (ApplicationTargetNotFoundError, ApplicationNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while fetching application",
        ) from exc


@router.post(
    "/{profile_id}/applications",
    response_model=ApplicationResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_application_endpoint(
    profile_id: int,
    payload: ApplicationCreate,
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Create a profile-scoped application and synchronize match priority."""
    try:
        return application_service.create_application(db, profile_id, payload)
    except ApplicationTargetNotFoundError as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except DuplicateApplicationError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail=str(exc)
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating application",
        ) from exc


@router.patch(
    "/{profile_id}/applications/{application_id}",
    response_model=ApplicationResponse,
)
def update_application_endpoint(
    profile_id: int,
    application_id: int,
    payload: ApplicationUpdate,
    db: Session = Depends(get_db),
) -> ApplicationResponse:
    """Update application status, notes, or applied_at and synchronize priority."""
    try:
        return application_service.update_application(
            db, profile_id, application_id, payload
        )
    except (ApplicationTargetNotFoundError, ApplicationNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating application",
        ) from exc


@router.delete(
    "/{profile_id}/applications/{application_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def delete_application_endpoint(
    profile_id: int,
    application_id: int,
    db: Session = Depends(get_db),
) -> Response:
    """Delete an application and restore untracked priority ranking."""
    try:
        application_service.delete_application(db, profile_id, application_id)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except (ApplicationTargetNotFoundError, ApplicationNotFoundError) as exc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while deleting application",
        ) from exc
