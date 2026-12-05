"""Deterministic Job Deduplication Engine.

Identifies duplicate job postings across three ordered identity strategies:
1. Source Identity: (source_id, external_id) when both are present.
2. Normalized URL Identity: normalized_url when non-empty.
3. Fingerprint Identity: SHA-256 of normalized (company, title, location) when all
   three components are present.
"""

import hashlib
import json
from typing import Literal, Optional

from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.job import Job
from app.services.normalization_service import (
    normalize_company,
    normalize_location,
    normalize_title,
    normalize_url,
)

DeduplicationStrategy = Literal["source_identity", "normalized_url", "fingerprint"]


class DeduplicationResult(BaseModel):
    """Structured result describing whether a job is a duplicate and why."""

    is_duplicate: bool
    existing_job_id: Optional[int] = None
    strategy: Optional[DeduplicationStrategy] = None
    fingerprint: Optional[str] = None


def generate_job_fingerprint(
    *,
    company: Optional[str],
    title: Optional[str],
    location: Optional[str],
) -> Optional[str]:
    """Generate a deterministic SHA-256 fingerprint from normalized company, title, and location.

    Returns None if any of the three components is missing/empty to avoid
    false-positive matches on incomplete records.
    """
    norm_company = normalize_company(company).lower()
    norm_title = normalize_title(title).lower()
    norm_location = (normalize_location(location) or "").lower()

    if not norm_company or not norm_title or not norm_location:
        return None

    canonical = json.dumps(
        [norm_company, norm_title, norm_location],
        ensure_ascii=False,
        separators=(",", ":"),
    )
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def check_duplicate_job(
    db: Session,
    *,
    source_id: Optional[int] = None,
    external_id: Optional[str] = None,
    url: Optional[str] = None,
    company: Optional[str] = None,
    title: Optional[str] = None,
    location: Optional[str] = None,
    exclude_job_id: Optional[int] = None,
) -> DeduplicationResult:
    """Check for an existing duplicate job using ordered deterministic strategies."""
    fingerprint = generate_job_fingerprint(
        company=company,
        title=title,
        location=location,
    )

    # Strategy A: Source Identity (source_id + external_id)
    clean_external_id = external_id.strip() if external_id else None
    if source_id is not None and clean_external_id:
        stmt = select(Job.id).where(
            Job.source_id == source_id,
            Job.external_id == clean_external_id,
        )
        if exclude_job_id is not None:
            stmt = stmt.where(Job.id != exclude_job_id)
        existing_id = db.scalar(stmt.limit(1))
        if existing_id is not None:
            return DeduplicationResult(
                is_duplicate=True,
                existing_job_id=existing_id,
                strategy="source_identity",
                fingerprint=fingerprint,
            )

    # Strategy B: Normalized URL Identity
    norm_url = normalize_url(url)
    if norm_url is not None:
        stmt = select(Job.id).where(Job.normalized_url == norm_url)
        if exclude_job_id is not None:
            stmt = stmt.where(Job.id != exclude_job_id)
        existing_id = db.scalar(stmt.limit(1))
        if existing_id is not None:
            return DeduplicationResult(
                is_duplicate=True,
                existing_job_id=existing_id,
                strategy="normalized_url",
                fingerprint=fingerprint,
            )

    # Strategy C: Fallback Fingerprint Identity
    if fingerprint is not None:
        stmt = select(Job.id).where(Job.dedup_hash == fingerprint)
        if exclude_job_id is not None:
            stmt = stmt.where(Job.id != exclude_job_id)
        existing_id = db.scalar(stmt.limit(1))
        if existing_id is not None:
            return DeduplicationResult(
                is_duplicate=True,
                existing_job_id=existing_id,
                strategy="fingerprint",
                fingerprint=fingerprint,
            )

    return DeduplicationResult(
        is_duplicate=False,
        fingerprint=fingerprint,
    )
