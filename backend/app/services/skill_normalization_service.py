"""Deterministic Skill Normalization Service (Stage 4.2)."""

from typing import Literal, Optional

from pydantic import BaseModel, Field
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import Skill, SkillAlias
from app.services.skill_taxonomy import CANONICAL_SKILLS, normalize_lookup_key

# Static fallback lookup for in-memory resolution when DB has not been seeded
_STATIC_KEY_TO_CANONICAL: dict[str, tuple[str, str]] = {}
for _entry in CANONICAL_SKILLS:
    _STATIC_KEY_TO_CANONICAL[normalize_lookup_key(_entry.name)] = (
        _entry.name,
        _entry.category,
    )
    for _alias in _entry.aliases:
        _STATIC_KEY_TO_CANONICAL[normalize_lookup_key(_alias)] = (
            _entry.name,
            _entry.category,
        )


class SkillResolution(BaseModel):
    raw_value: str
    resolved: bool
    match_type: Literal["canonical", "alias", "static", "created", "unresolved"]
    skill_id: Optional[int] = None
    canonical_name: Optional[str] = None
    normalized_key: Optional[str] = None
    category: Optional[str] = None


class SkillBatchNormalizationResult(BaseModel):
    resolutions: list[SkillResolution] = Field(default_factory=list)
    canonical_skills: list[str] = Field(default_factory=list)
    unresolved_skills: list[str] = Field(default_factory=list)


def resolve_skill(
    db: Session,
    raw: str,
    *,
    create_if_unknown: bool = False,
    default_category: str = "other",
) -> SkillResolution:
    """Resolve a single raw skill string to its canonical Skill record."""
    cleaned_raw = " ".join(raw.strip().split())
    if not cleaned_raw:
        return SkillResolution(
            raw_value=raw,
            resolved=False,
            match_type="unresolved",
        )

    key = normalize_lookup_key(cleaned_raw)

    # 1. Exact canonical lookup in DB
    skill = db.scalars(
        select(Skill)
        .where(
            (Skill.normalized_key == key) | (func.lower(Skill.name) == key)
        )
        .limit(1)
    ).first()
    if skill is not None:
        return SkillResolution(
            raw_value=cleaned_raw,
            resolved=True,
            match_type="canonical",
            skill_id=skill.id,
            canonical_name=skill.name,
            normalized_key=skill.normalized_key or key,
            category=skill.category,
        )

    # 2. Alias lookup in DB
    alias_row = db.scalars(
        select(SkillAlias).where(SkillAlias.normalized_alias == key).limit(1)
    ).first()
    if alias_row is not None and alias_row.skill is not None:
        target = alias_row.skill
        return SkillResolution(
            raw_value=cleaned_raw,
            resolved=True,
            match_type="alias",
            skill_id=target.id,
            canonical_name=target.name,
            normalized_key=target.normalized_key or normalize_lookup_key(target.name),
            category=target.category,
        )

    # 3. Static taxonomy fallback (handles unseeded DBs cleanly)
    static_hit = _STATIC_KEY_TO_CANONICAL.get(key)
    if static_hit is not None:
        canon_name, canon_cat = static_hit
        canon_key = normalize_lookup_key(canon_name)
        existing_canon = db.scalars(
            select(Skill)
            .where(
                (Skill.normalized_key == canon_key)
                | (func.lower(Skill.name) == canon_key)
            )
            .limit(1)
        ).first()
        if existing_canon is not None:
            return SkillResolution(
                raw_value=cleaned_raw,
                resolved=True,
                match_type="alias" if canon_key != key else "canonical",
                skill_id=existing_canon.id,
                canonical_name=existing_canon.name,
                normalized_key=existing_canon.normalized_key or canon_key,
                category=existing_canon.category,
            )
        if create_if_unknown:
            created = Skill(
                name=canon_name,
                normalized_key=canon_key,
                category=canon_cat,
                is_active=True,
            )
            db.add(created)
            db.flush()
            return SkillResolution(
                raw_value=cleaned_raw,
                resolved=True,
                match_type="created",
                skill_id=created.id,
                canonical_name=created.name,
                normalized_key=created.normalized_key,
                category=created.category,
            )
        return SkillResolution(
            raw_value=cleaned_raw,
            resolved=True,
            match_type="static",
            skill_id=None,
            canonical_name=canon_name,
            normalized_key=canon_key,
            category=canon_cat,
        )

    # 4. Genuinely unknown skill
    if create_if_unknown:
        created = Skill(
            name=cleaned_raw,
            normalized_key=key,
            category=default_category,
            is_active=True,
        )
        db.add(created)
        db.flush()
        return SkillResolution(
            raw_value=cleaned_raw,
            resolved=True,
            match_type="created",
            skill_id=created.id,
            canonical_name=created.name,
            normalized_key=created.normalized_key,
            category=created.category,
        )

    return SkillResolution(
        raw_value=cleaned_raw,
        resolved=False,
        match_type="unresolved",
    )


def normalize_skill_list(
    db: Session,
    raw_skills: list[str],
    *,
    create_if_unknown: bool = False,
) -> SkillBatchNormalizationResult:
    """Normalize and deduplicate a list of raw skill strings."""
    resolutions: list[SkillResolution] = []
    canonical_skills: list[str] = []
    unresolved_skills: list[str] = []
    seen_canonical: set[str] = set()
    seen_unresolved: set[str] = set()

    for raw in raw_skills:
        res = resolve_skill(db, raw, create_if_unknown=create_if_unknown)
        resolutions.append(res)
        if res.resolved and res.canonical_name:
            if res.canonical_name not in seen_canonical:
                seen_canonical.add(res.canonical_name)
                canonical_skills.append(res.canonical_name)
        else:
            cleaned = res.raw_value.strip()
            if cleaned and cleaned.lower() not in seen_unresolved:
                seen_unresolved.add(cleaned.lower())
                unresolved_skills.append(cleaned)

    return SkillBatchNormalizationResult(
        resolutions=resolutions,
        canonical_skills=canonical_skills,
        unresolved_skills=unresolved_skills,
    )
