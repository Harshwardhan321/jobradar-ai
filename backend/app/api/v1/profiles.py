from fastapi import APIRouter, Depends, File, HTTPException, Query, Response, UploadFile, status
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.schemas.match import (
    BatchMatchRequest,
    BatchMatchResponse,
    MatchSortOption,
    ProfileJobMatchResult,
    ProfileMatchListResponse,
)
from app.schemas.profile import (
    ProfileCreate,
    ProfileResponse,
    ProfileUpdate,
    ResumeUploadResponse,
)
from app.schemas.readiness import ProfileReadinessResponse
from app.schemas.skill import ProfileSkillResponse, SkillCreate
from app.services import (
    job_service,
    profile_job_matching_service,
    profile_service,
    readiness_service,
    resume_service,
    skill_service,
)
from app.services.resume_service import MAX_RESUME_SIZE_BYTES, ResumeProcessingError
from app.services.skill_service import DuplicateProfileSkillError

router = APIRouter(prefix="/profiles", tags=["profiles"])


@router.get("", response_model=list[ProfileResponse])
def list_profiles(db: Session = Depends(get_db)) -> list[ProfileResponse]:
    """Return all career profiles."""
    try:
        profiles = profile_service.list_profiles(db)
        return [ProfileResponse.model_validate(p) for p in profiles]
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while listing profiles",
        ) from exc


@router.get("/active", response_model=ProfileResponse)
def get_active_profile(db: Session = Depends(get_db)) -> ProfileResponse:
    """Return the currently active career profile."""
    try:
        profile = profile_service.get_active_profile(db)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while retrieving active profile",
        ) from exc

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="No active career profile found",
        )
    return ProfileResponse.model_validate(profile)


@router.get("/{profile_id}", response_model=ProfileResponse)
def get_profile(profile_id: int, db: Session = Depends(get_db)) -> ProfileResponse:
    """Return a specific career profile by ID."""
    try:
        profile = profile_service.get_profile(db, profile_id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while retrieving profile",
        ) from exc

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )
    return ProfileResponse.model_validate(profile)


@router.post("", response_model=ProfileResponse, status_code=status.HTTP_201_CREATED)
def create_profile(
    payload: ProfileCreate, db: Session = Depends(get_db)
) -> ProfileResponse:
    """Create a new career profile."""
    try:
        profile = profile_service.create_profile(db, payload)
        return ProfileResponse.model_validate(profile)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while creating profile",
        ) from exc


@router.put("/{profile_id}", response_model=ProfileResponse)
def update_profile(
    profile_id: int, payload: ProfileUpdate, db: Session = Depends(get_db)
) -> ProfileResponse:
    """Update an existing career profile."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        updated = profile_service.update_profile(db, profile, payload)
        return ProfileResponse.model_validate(updated)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while updating profile",
        ) from exc


@router.patch("/{profile_id}/activate", response_model=ProfileResponse)
def activate_profile(profile_id: int, db: Session = Depends(get_db)) -> ProfileResponse:
    """Activate the selected profile and deactivate all other profiles."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        activated = profile_service.activate_profile(db, profile)
        return ProfileResponse.model_validate(activated)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while activating profile",
        ) from exc


@router.delete("/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_profile(profile_id: int, db: Session = Depends(get_db)) -> Response:
    """Delete a career profile safely."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        profile_service.delete_profile(db, profile)
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while deleting profile",
        ) from exc


@router.post("/{profile_id}/resume", response_model=ResumeUploadResponse)
async def upload_profile_resume(
    profile_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
) -> ResumeUploadResponse:
    """Upload a PDF resume, extract its text in memory, and save it to the profile."""
    try:
        profile = profile_service.get_profile(db, profile_id)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while retrieving profile",
        ) from exc

    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )

    file_bytes = await file.read(MAX_RESUME_SIZE_BYTES + 1)
    await file.close()

    try:
        extracted_text = resume_service.extract_pdf_text(file_bytes)
    except ResumeProcessingError as exc:
        raise HTTPException(
            status_code=exc.status_code,
            detail=exc.message,
        ) from exc

    try:
        profile_service.update_resume_text(db, profile, extracted_text)
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving extracted resume text",
        ) from exc

    return ResumeUploadResponse(
        profile_id=profile.id,
        status="extracted",
        filename=file.filename or "resume.pdf",
        character_count=len(extracted_text),
        preview=resume_service.build_resume_preview(extracted_text),
    )


@router.get("/{profile_id}/skills", response_model=list[ProfileSkillResponse])
def list_profile_skills(
    profile_id: int, db: Session = Depends(get_db)
) -> list[ProfileSkillResponse]:
    """List all skills associated with a career profile."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        return skill_service.list_profile_skills(db, profile_id)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while listing profile skills",
        ) from exc


@router.post(
    "/{profile_id}/skills",
    response_model=ProfileSkillResponse,
    status_code=status.HTTP_201_CREATED,
)
def add_profile_skill(
    profile_id: int, payload: SkillCreate, db: Session = Depends(get_db)
) -> ProfileSkillResponse:
    """Add a skill to a career profile."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        return skill_service.add_skill_to_profile(db, profile_id, payload)
    except HTTPException:
        raise
    except DuplicateProfileSkillError as exc:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=str(exc),
        ) from exc
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while adding skill",
        ) from exc


@router.delete(
    "/{profile_id}/skills/{skill_id}",
    status_code=status.HTTP_204_NO_CONTENT,
)
def remove_profile_skill(
    profile_id: int, skill_id: int, db: Session = Depends(get_db)
) -> Response:
    """Remove a skill from a career profile without deleting shared skills."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        removed = skill_service.remove_skill_from_profile(db, profile_id, skill_id)
        if not removed:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Skill {skill_id} not found on profile {profile_id}",
            )
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while removing skill",
        ) from exc


@router.get("/{profile_id}/readiness", response_model=ProfileReadinessResponse)
def get_profile_readiness(
    profile_id: int, db: Session = Depends(get_db)
) -> ProfileReadinessResponse:
    """Evaluate profile readiness for job discovery and matching."""
    try:
        profile = profile_service.get_profile(db, profile_id)
        if profile is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Profile {profile_id} not found",
            )
        return readiness_service.evaluate_profile_readiness(db, profile)
    except HTTPException:
        raise
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while evaluating profile readiness",
        ) from exc


@router.post(
    "/{profile_id}/jobs/{job_id}/match",
    response_model=ProfileJobMatchResult,
)
def evaluate_profile_job_match_endpoint(
    profile_id: int,
    job_id: int,
    db: Session = Depends(get_db),
) -> ProfileJobMatchResult:
    """Evaluate and persist matching evidence for a profile and job."""
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    try:
        return profile_job_matching_service.evaluate_and_persist_match(
            db, profile, job
        )
    except SQLAlchemyError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Database error while saving job match",
        ) from exc


@router.get(
    "/{profile_id}/jobs/{job_id}/match",
    response_model=ProfileJobMatchResult,
)
def get_profile_job_match_endpoint(
    profile_id: int,
    job_id: int,
    db: Session = Depends(get_db),
) -> ProfileJobMatchResult:
    """Retrieve persisted matching evidence and freshness status."""
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )
    job = job_service.get_job(db, job_id)
    if job is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )
    match = profile_job_matching_service.get_persisted_match(
        db, profile_id, job_id
    )
    if match is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No match evaluation found for profile {profile_id} and job {job_id}",
        )
    return match


@router.get("/{profile_id}/matches", response_model=ProfileMatchListResponse)
def list_profile_matches_endpoint(
    profile_id: int,
    only_current: bool = Query(default=False),
    sort_by: MatchSortOption = Query(default="evaluated_at"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ProfileMatchListResponse:
    """List persisted match evaluations for a specific profile."""
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )
    return profile_job_matching_service.list_profile_matches(
        db,
        profile_id,
        only_current=only_current,
        sort_by=sort_by,
        limit=limit,
        offset=offset,
    )


@router.post(
    "/{profile_id}/matches/evaluate-batch",
    response_model=BatchMatchResponse,
)
def evaluate_profile_matches_batch_endpoint(
    profile_id: int,
    payload: BatchMatchRequest,
    db: Session = Depends(get_db),
) -> BatchMatchResponse:
    """Evaluate a bounded batch of active jobs for a profile."""
    profile = profile_service.get_profile(db, profile_id)
    if profile is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Profile {profile_id} not found",
        )
    return profile_job_matching_service.evaluate_batch_for_profile(
        db, profile, payload
    )
