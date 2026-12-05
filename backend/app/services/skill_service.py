from sqlalchemy import select
from sqlalchemy.orm import Session, joinedload

from app.models.user import Skill, UserSkill
from app.schemas.skill import ProfileSkillResponse, SkillCreate
from app.services.profile_job_matching_service import mark_profile_matches_stale
from app.services.skill_normalization_service import resolve_skill


class DuplicateProfileSkillError(Exception):
    """Raised when a skill is already associated with the given profile."""


def _to_response(user_skill: UserSkill) -> ProfileSkillResponse:
    return ProfileSkillResponse(
        skill_id=user_skill.skill.id,
        name=user_skill.skill.name,
        category=user_skill.skill.category,
        proficiency=user_skill.proficiency,
    )


def list_profile_skills(db: Session, profile_id: int) -> list[ProfileSkillResponse]:
    """List all skills associated with a specific career profile."""
    stmt = (
        select(UserSkill)
        .options(joinedload(UserSkill.skill))
        .where(UserSkill.profile_id == profile_id)
        .order_by(UserSkill.id.asc())
    )
    rows = db.scalars(stmt).all()
    return [_to_response(row) for row in rows]


def add_skill_to_profile(
    db: Session, profile_id: int, payload: SkillCreate
) -> ProfileSkillResponse:
    """Resolve canonical skill and associate it with a profile, preventing alias duplicates."""
    try:
        resolution = resolve_skill(
            db,
            payload.name,
            create_if_unknown=True,
            default_category=payload.category,
        )
        skill = db.get(Skill, resolution.skill_id)
        if skill is None:
            raise RuntimeError("Failed to resolve canonical skill record.")

        existing = db.scalars(
            select(UserSkill).where(
                UserSkill.profile_id == profile_id,
                UserSkill.skill_id == skill.id,
            )
        ).first()
        if existing is not None:
            raise DuplicateProfileSkillError(
                f"Skill '{skill.name}' is already added to this profile."
            )

        user_skill = UserSkill(
            profile_id=profile_id,
            skill_id=skill.id,
            proficiency=payload.proficiency,
        )
        db.add(user_skill)
        mark_profile_matches_stale(db, profile_id)
        db.commit()
        db.refresh(user_skill)
        return ProfileSkillResponse(
            skill_id=skill.id,
            name=skill.name,
            category=skill.category,
            proficiency=user_skill.proficiency,
        )
    except Exception:
        db.rollback()
        raise


def remove_skill_from_profile(
    db: Session, profile_id: int, skill_id: int
) -> bool:
    """Remove a skill association from a profile without deleting the shared Skill."""
    try:
        user_skill = db.scalars(
            select(UserSkill).where(
                UserSkill.profile_id == profile_id,
                UserSkill.skill_id == skill_id,
            )
        ).first()
        if user_skill is None:
            return False

        db.delete(user_skill)
        mark_profile_matches_stale(db, profile_id)
        db.commit()
        return True
    except Exception:
        db.rollback()
        raise
