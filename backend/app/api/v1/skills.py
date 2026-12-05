from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.database import get_db
from app.models.user import Skill
from app.schemas.skill import (
    CanonicalSkillListResponse,
    CanonicalSkillResponse,
    SkillNormalizeRequest,
)
from app.services.skill_normalization_service import (
    SkillBatchNormalizationResult,
    normalize_skill_list,
)

router = APIRouter(prefix="/skills", tags=["skills"])


def _to_canonical_response(skill: Skill) -> CanonicalSkillResponse:
    return CanonicalSkillResponse(
        id=skill.id,
        name=skill.name,
        normalized_key=skill.normalized_key,
        category=skill.category,
        description=skill.description,
        is_active=skill.is_active,
        aliases=[a.alias for a in skill.aliases],
    )


@router.get("", response_model=CanonicalSkillListResponse)
def list_canonical_skills(
    q: Optional[str] = Query(default=None),
    category: Optional[str] = Query(default=None),
    is_active: Optional[bool] = Query(default=True),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> CanonicalSkillListResponse:
    """Search and filter canonical skills."""
    stmt = select(Skill).options(selectinload(Skill.aliases))
    count_stmt = select(func.count(Skill.id))

    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(Skill.name.ilike(pattern))
        count_stmt = count_stmt.where(Skill.name.ilike(pattern))
    if category and category.strip():
        stmt = stmt.where(Skill.category == category.strip())
        count_stmt = count_stmt.where(Skill.category == category.strip())
    if is_active is not None:
        stmt = stmt.where(Skill.is_active.is_(is_active))
        count_stmt = count_stmt.where(Skill.is_active.is_(is_active))

    total = db.scalar(count_stmt) or 0
    rows = list(
        db.scalars(
            stmt.order_by(Skill.name.asc()).limit(limit).offset(offset)
        ).all()
    )
    return CanonicalSkillListResponse(
        items=[_to_canonical_response(s) for s in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.post("/normalize", response_model=SkillBatchNormalizationResult)
def normalize_skills_endpoint(
    payload: SkillNormalizeRequest,
    db: Session = Depends(get_db),
) -> SkillBatchNormalizationResult:
    """Normalize a list of raw skill strings against the canonical taxonomy."""
    result = normalize_skill_list(
        db, payload.skills, create_if_unknown=payload.create_if_unknown
    )
    if payload.create_if_unknown:
        db.commit()
    return result


@router.get("/{skill_id}", response_model=CanonicalSkillResponse)
def get_canonical_skill(
    skill_id: int, db: Session = Depends(get_db)
) -> CanonicalSkillResponse:
    """Retrieve a canonical skill and its aliases."""
    skill = db.scalars(
        select(Skill)
        .options(selectinload(Skill.aliases))
        .where(Skill.id == skill_id)
        .limit(1)
    ).first()
    if skill is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Skill {skill_id} not found",
        )
    return _to_canonical_response(skill)
