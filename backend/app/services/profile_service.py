from typing import Optional

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models.user import UserProfile
from app.schemas.profile import ProfileCreate, ProfileUpdate
from app.services.profile_job_matching_service import mark_profile_matches_stale


def list_profiles(db: Session) -> list[UserProfile]:
    """Return all career profiles ordered by ID."""
    stmt = select(UserProfile).order_by(UserProfile.id.asc())
    return list(db.scalars(stmt).all())


def get_profile(db: Session, profile_id: int) -> Optional[UserProfile]:
    """Return a single career profile by ID, or None if not found."""
    return db.get(UserProfile, profile_id)


def get_active_profile(db: Session) -> Optional[UserProfile]:
    """Return the currently active career profile, or None if none is active."""
    stmt = select(UserProfile).where(UserProfile.is_active.is_(True)).limit(1)
    return db.scalars(stmt).first()


def _deactivate_other_profiles(db: Session, exclude_id: Optional[int] = None) -> None:
    stmt = update(UserProfile).where(UserProfile.is_active.is_(True))
    if exclude_id is not None:
        stmt = stmt.where(UserProfile.id != exclude_id)
    stmt = stmt.values(is_active=False)
    db.execute(stmt)


def create_profile(db: Session, payload: ProfileCreate) -> UserProfile:
    """Create a new career profile. Ensures at most one active profile."""
    try:
        if payload.is_active:
            _deactivate_other_profiles(db)

        profile = UserProfile(**payload.model_dump())
        db.add(profile)
        db.commit()
        db.refresh(profile)
        return profile
    except Exception:
        db.rollback()
        raise


def update_profile(
    db: Session, profile: UserProfile, payload: ProfileUpdate
) -> UserProfile:
    """Update an existing career profile."""
    updates = payload.model_dump(exclude_unset=True)
    try:
        if updates.get("is_active") is True:
            _deactivate_other_profiles(db, exclude_id=profile.id)

        for field, value in updates.items():
            setattr(profile, field, value)

        if any(
            k in updates
            for k in (
                "years_of_experience",
                "target_roles",
                "preferred_locations",
                "remote_preference",
                "education",
                "work_experience",
                "search_preferences",
            )
        ):
            mark_profile_matches_stale(db, profile.id)

        db.commit()
        db.refresh(profile)
        return profile
    except Exception:
        db.rollback()
        raise


def activate_profile(db: Session, profile: UserProfile) -> UserProfile:
    """Activate the target profile and deactivate all others atomically."""
    try:
        _deactivate_other_profiles(db, exclude_id=profile.id)
        profile.is_active = True
        db.commit()
        db.refresh(profile)
        return profile
    except Exception:
        db.rollback()
        raise


def delete_profile(db: Session, profile: UserProfile) -> None:
    """Delete a profile and its profile-scoped dependents (preserving shared jobs)."""
    try:
        db.delete(profile)
        db.commit()
    except Exception:
        db.rollback()
        raise


def update_resume_text(
    db: Session, profile: UserProfile, resume_text: str
) -> UserProfile:
    """Save extracted resume text to a specific profile without altering other fields."""
    try:
        profile.resume_text = resume_text
        db.commit()
        db.refresh(profile)
        return profile
    except Exception:
        db.rollback()
        raise
