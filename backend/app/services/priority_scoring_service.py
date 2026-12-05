"""Deterministic Application Priority Scoring & Ranking Service (Stage 4.5.3).

Calculates profile-specific application priority_score (0-100 or None) and
refreshes profile-scoped priority_rank without modifying match_score or
match_details compatibility evidence.
"""

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.models.match import Application, JobMatch
from app.schemas.match import ActionState, EligibilityStatus, RankingFactors

RANKING_VERSION = "1.0.0"

SUPPRESSED_APPLICATION_STATUSES: frozenset[str] = frozenset(
    {"applied", "interviewing", "offer", "rejected", "withdrawn", "archived"}
)

ELIGIBILITY_MULTIPLIERS: dict[EligibilityStatus, float] = {
    "likely_eligible": 1.00,
    "insufficient_information": 0.90,
    "potential_concern": 0.80,
    "likely_ineligible": 0.30,
}


def compute_freshness(
    posted_at: Optional[datetime],
    *,
    now_utc: Optional[datetime] = None,
) -> tuple[str, Optional[float], Optional[float]]:
    """Compute freshness_status ('known'|'unknown'), posted_age_days, freshness_score."""
    if posted_at is None:
        return "unknown", None, None

    now = now_utc or datetime.now(timezone.utc)
    posted = (
        posted_at.replace(tzinfo=timezone.utc)
        if posted_at.tzinfo is None
        else posted_at.astimezone(timezone.utc)
    )

    delta_seconds = (now - posted).total_seconds()
    # Future > 24h ahead -> unknown
    if delta_seconds < -86400.0:
        return "unknown", None, None

    # Future within 24h -> clamp age to 0
    age_days = 0.0 if delta_seconds < 0.0 else delta_seconds / 86400.0

    # Older than 3650 days -> unknown
    if age_days > 3650.0:
        return "unknown", None, None

    if age_days <= 3.0:
        freshness_score = 1.00
    elif age_days <= 7.0:
        freshness_score = 0.80
    elif age_days <= 14.0:
        freshness_score = 0.55
    elif age_days <= 30.0:
        freshness_score = 0.25
    else:
        freshness_score = 0.00

    return "known", round(age_days, 2), freshness_score


def compute_priority_score(
    *,
    job: Job,
    match_score: Optional[float],
    eligibility_status: EligibilityStatus,
    application_status: Optional[str],
    now_utc: Optional[datetime] = None,
) -> RankingFactors:
    """Compute deterministic priority_score and explainable RankingFactors."""
    now = now_utc or datetime.now(timezone.utc)
    freshness_status, posted_age_days, freshness_score = compute_freshness(
        job.posted_at, now_utc=now
    )

    expires_at_utc: Optional[datetime] = None
    if job.expires_at is not None:
        expires_at_utc = (
            job.expires_at.replace(tzinfo=timezone.utc)
            if job.expires_at.tzinfo is None
            else job.expires_at.astimezone(timezone.utc)
        )

    # 1. Job lifecycle gate (archived, expired, or expires_at in the past)
    if job.status in ("archived", "expired"):
        return RankingFactors(
            priority_score=0.0,
            action_state="closed",
            gate_reason=f"job_status:{job.status}",
            freshness_status=freshness_status,  # type: ignore[arg-type]
            posted_age_days=posted_age_days,
            freshness_score=freshness_score,
            ranking_version=RANKING_VERSION,
            ranked_at=now,
        )
    if expires_at_utc is not None and expires_at_utc <= now:
        return RankingFactors(
            priority_score=0.0,
            action_state="closed",
            gate_reason="job_expired",
            freshness_status=freshness_status,  # type: ignore[arg-type]
            posted_age_days=posted_age_days,
            freshness_score=freshness_score,
            ranking_version=RANKING_VERSION,
            ranked_at=now,
        )

    # 2. Application lifecycle gate
    norm_app_status = application_status.strip().lower() if application_status else None
    if norm_app_status in SUPPRESSED_APPLICATION_STATUSES:
        return RankingFactors(
            priority_score=0.0,
            action_state="already_handled",
            gate_reason=f"application_status:{norm_app_status}",
            freshness_status=freshness_status,  # type: ignore[arg-type]
            posted_age_days=posted_age_days,
            freshness_score=freshness_score,
            ranking_version=RANKING_VERSION,
            ranked_at=now,
        )

    # 3. Null match_score gate
    if match_score is None:
        return RankingFactors(
            priority_score=None,
            action_state="insufficient_evidence",
            gate_reason="match_score_null",
            freshness_status=freshness_status,  # type: ignore[arg-type]
            posted_age_days=posted_age_days,
            freshness_score=freshness_score,
            ranking_version=RANKING_VERSION,
            ranked_at=now,
        )

    # 4. Active priority calculation
    if freshness_score is not None:
        f_eff = round(freshness_score * min(1.0, match_score / 50.0), 4)
        base_priority = round(0.85 * match_score + 0.15 * (100.0 * f_eff), 4)
    else:
        f_eff = None
        base_priority = round(match_score, 4)

    elig_mult = ELIGIBILITY_MULTIPLIERS[eligibility_status]
    saved_bonus = 2.0 if norm_app_status == "saved" else 0.0
    action_state: ActionState = "saved" if norm_app_status == "saved" else "active"

    raw_priority = base_priority * elig_mult + saved_bonus
    final_priority = round(max(0.0, min(100.0, raw_priority)), 2)

    return RankingFactors(
        priority_score=final_priority,
        action_state=action_state,
        gate_reason=None,
        freshness_status=freshness_status,  # type: ignore[arg-type]
        posted_age_days=posted_age_days,
        freshness_score=freshness_score,
        effective_freshness=f_eff,
        base_priority=base_priority,
        eligibility_multiplier=elig_mult,
        saved_bonus=saved_bonus,
        ranking_version=RANKING_VERSION,
        ranked_at=now,
    )


def get_application_status(db: Session, profile_id: int, job_id: int) -> Optional[str]:
    """Fetch persisted Application.status for (profile_id, job_id) if present."""
    return db.scalar(
        select(Application.status)
        .where(Application.profile_id == profile_id, Application.job_id == job_id)
        .limit(1)
    )


def refresh_profile_priority_ranks(
    db: Session,
    profile_id: int,
    *,
    current_matching_version: str,
) -> None:
    """Recompute priority_rank strictly for one profile's eligible current matches."""
    rows = list(
        db.scalars(
            select(JobMatch).where(JobMatch.profile_id == profile_id)
        ).all()
    )

    eligible: list[JobMatch] = []
    for row in rows:
        factors = row.ranking_factors if isinstance(row.ranking_factors, dict) else {}
        is_eligible = (
            not row.is_stale
            and row.matching_version == current_matching_version
            and row.priority_score is not None
            and factors.get("action_state") in ("active", "saved")
            and factors.get("ranking_version") == RANKING_VERSION
        )
        if is_eligible:
            eligible.append(row)
        else:
            row.priority_rank = None

    eligible.sort(
        key=lambda r: (
            -float(r.priority_score if r.priority_score is not None else -1.0),
            -float(r.match_score if r.match_score is not None else -1.0),
            -(r.evaluated_at.timestamp() if r.evaluated_at is not None else 0.0),
            r.id,
        )
    )
    for idx, row in enumerate(eligible, start=1):
        row.priority_rank = idx
