"""Deterministic Job Normalization Engine.

Converts inconsistent raw job data into a canonical representation compatible
with the Job SQLAlchemy model and JobCreate schema. Independent of scraping,
network calls, FastAPI request handlers, and AI.
"""

import re
from datetime import datetime, timezone
from typing import Optional, Union
from urllib.parse import parse_qsl, urlencode, urlparse, urlunparse

from pydantic import BaseModel

from app.schemas.job import EmploymentType, JobCreate, JobStatus, WorkArrangement

_ZERO_WIDTH_RE = re.compile(r"[\u200b-\u200d\ufeff\x00-\x08\x0b\x0c\x0e-\x1f]")
_TRACKING_PARAMS = {
    "utm_source",
    "utm_medium",
    "utm_campaign",
    "utm_term",
    "utm_content",
    "fbclid",
    "gclid",
    "mc_cid",
    "mc_eid",
    "trk",
    "ref",
}

_WORK_ARRANGEMENT_MAP: dict[str, WorkArrangement] = {
    "remote": "remote",
    "work from home": "remote",
    "wfh": "remote",
    "fully remote": "remote",
    "100% remote": "remote",
    "remote job": "remote",
    "remote-first": "remote",
    "remote first": "remote",
    "telecommute": "remote",
    "hybrid": "hybrid",
    "hybrid work": "hybrid",
    "hybrid remote": "hybrid",
    "onsite": "onsite",
    "on-site": "onsite",
    "on site": "onsite",
    "in-office": "onsite",
    "in office": "onsite",
    "office-based": "onsite",
    "office based": "onsite",
}

_EMPLOYMENT_TYPE_MAP: dict[str, EmploymentType] = {
    "full-time": "full-time",
    "full time": "full-time",
    "fulltime": "full-time",
    "ft": "full-time",
    "permanent": "full-time",
    "part-time": "part-time",
    "part time": "part-time",
    "parttime": "part-time",
    "pt": "part-time",
    "contract": "contract",
    "contractor": "contract",
    "freelance": "contract",
    "consulting": "contract",
    "internship": "internship",
    "intern": "internship",
    "temporary": "other",
    "temp": "other",
    "seasonal": "other",
    "other": "other",
}


class NormalizedJobData(BaseModel):
    """Canonical normalized job representation reusable across ingestion pipelines."""

    title: str
    company: str
    description: Optional[str] = None
    location: Optional[str] = None
    remote_type: WorkArrangement = "unknown"
    employment_type: EmploymentType = "unknown"
    experience_requirement: Optional[str] = None
    salary_min: Optional[int] = None
    salary_max: Optional[int] = None
    currency: Optional[str] = None
    url: Optional[str] = None
    normalized_url: Optional[str] = None
    source_name: Optional[str] = "manual"
    external_id: Optional[str] = None
    posted_at: Optional[datetime] = None
    expires_at: Optional[datetime] = None
    status: JobStatus = "active"

    def to_job_create(self) -> JobCreate:
        """Convert to JobCreate schema for persistence."""
        return JobCreate(
            title=self.title,
            company=self.company,
            description=self.description,
            location=self.location,
            remote_type=self.remote_type,
            employment_type=self.employment_type,
            experience_requirement=self.experience_requirement,
            salary_min=self.salary_min,
            salary_max=self.salary_max,
            currency=self.currency or "USD",
            url=self.url,
            source_name=self.source_name,
            external_id=self.external_id,
            posted_at=self.posted_at,
            expires_at=self.expires_at,
            status=self.status,
        )


def _strip_control_chars(text: str) -> str:
    return _ZERO_WIDTH_RE.sub("", text)


def normalize_work_arrangement(value: Optional[str]) -> WorkArrangement:
    """Map common work arrangement strings to canonical values."""
    if not value:
        return "unknown"
    cleaned = " ".join(_strip_control_chars(value).lower().split())
    return _WORK_ARRANGEMENT_MAP.get(cleaned, "unknown")


def normalize_employment_type(value: Optional[str]) -> EmploymentType:
    """Map common employment type strings to canonical schema values."""
    if not value:
        return "unknown"
    cleaned = " ".join(_strip_control_chars(value).lower().split())
    return _EMPLOYMENT_TYPE_MAP.get(cleaned, "unknown")


def normalize_title(value: Optional[str]) -> str:
    """Clean job title whitespace/formatting while preserving seniority and specialization."""
    if not value:
        return ""
    cleaned = _strip_control_chars(value)
    return " ".join(cleaned.split())


def normalize_company(value: Optional[str]) -> str:
    """Conservatively normalize company name whitespace and all-lowercase casing."""
    if not value:
        return ""
    cleaned = " ".join(_strip_control_chars(value).split())
    if cleaned and cleaned == cleaned.lower() and len(cleaned) > 3:
        return cleaned.title()
    return cleaned


def normalize_location(value: Optional[str]) -> Optional[str]:
    """Normalize location whitespace and comma spacing without inferring geography."""
    if not value:
        return None
    cleaned = " ".join(_strip_control_chars(value).split())
    cleaned = re.sub(r"\s*,\s*", ", ", cleaned).strip(" ,")
    return cleaned or None


def normalize_description(value: Optional[str]) -> Optional[str]:
    """Normalize line endings and excessive whitespace while preserving paragraphs."""
    if not value:
        return None
    cleaned = _strip_control_chars(value)
    cleaned = cleaned.replace("\r\n", "\n").replace("\r", "\n")
    lines = [re.sub(r"[ \t]+", " ", line).strip() for line in cleaned.split("\n")]
    normalized = "\n".join(lines)
    normalized = re.sub(r"\n{3,}", "\n\n", normalized).strip()
    return normalized or None


def normalize_url(value: Optional[str]) -> Optional[str]:
    """Normalize HTTP/HTTPS URLs and strip common tracking parameters."""
    if not value:
        return None
    cleaned = _strip_control_chars(value).strip()
    if not cleaned:
        return None

    parsed = urlparse(cleaned)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc.lower()
    if scheme not in {"http", "https"} or not netloc:
        return None

    path = parsed.path.rstrip("/") or ""
    filtered_params = [
        (k, v)
        for k, v in parse_qsl(parsed.query, keep_blank_values=True)
        if k.lower() not in _TRACKING_PARAMS
    ]
    query = urlencode(filtered_params)
    return urlunparse((scheme, netloc, path, "", query, ""))


def normalize_date(value: Optional[Union[datetime, str]]) -> Optional[datetime]:
    """Parse unambiguous ISO-8601 / YYYY-MM-DD dates into UTC-aware datetimes."""
    if value is None:
        return None
    if isinstance(value, datetime):
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    if isinstance(value, str):
        cleaned = _strip_control_chars(value).strip()
        if not cleaned:
            return None
        if cleaned.endswith("Z"):
            cleaned = f"{cleaned[:-1]}+00:00"
        try:
            dt = datetime.fromisoformat(cleaned)
        except ValueError:
            try:
                dt = datetime.strptime(cleaned, "%Y/%m/%d")
            except ValueError:
                return None
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    return None


def _parse_salary_number(value: Optional[Union[int, float, str]]) -> Optional[int]:
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        if value < 0:
            raise ValueError("Salary cannot be negative")
        return int(round(value))
    if isinstance(value, str):
        cleaned = _strip_control_chars(value).strip().replace(",", "").replace(" ", "")
        if not cleaned or not re.fullmatch(r"\d+(\.\d+)?", cleaned):
            return None
        return int(round(float(cleaned)))
    return None


def normalize_salary(
    salary_min: Optional[Union[int, float, str]] = None,
    salary_max: Optional[Union[int, float, str]] = None,
    currency: Optional[str] = None,
) -> tuple[Optional[int], Optional[int], Optional[str]]:
    """Normalize numeric salary bounds and currency without guessing missing values."""
    norm_min = _parse_salary_number(salary_min)
    norm_max = _parse_salary_number(salary_max)

    if norm_min is not None and norm_max is not None and norm_max < norm_min:
        raise ValueError("salary_max must be greater than or equal to salary_min")

    norm_currency: Optional[str] = None
    if currency:
        c = _strip_control_chars(currency).strip().upper()
        if c:
            norm_currency = c[:10]

    return norm_min, norm_max, norm_currency


def normalize_job_data(
    *,
    title: str,
    company: str,
    description: Optional[str] = None,
    location: Optional[str] = None,
    remote_type: Optional[str] = None,
    employment_type: Optional[str] = None,
    experience_requirement: Optional[str] = None,
    salary_min: Optional[Union[int, float, str]] = None,
    salary_max: Optional[Union[int, float, str]] = None,
    currency: Optional[str] = None,
    url: Optional[str] = None,
    source_name: Optional[str] = "manual",
    external_id: Optional[str] = None,
    posted_at: Optional[Union[datetime, str]] = None,
    expires_at: Optional[Union[datetime, str]] = None,
    status: JobStatus = "active",
) -> NormalizedJobData:
    """Normalize raw job attributes into a deterministic canonical representation."""
    norm_min, norm_max, norm_currency = normalize_salary(
        salary_min=salary_min,
        salary_max=salary_max,
        currency=currency,
    )
    norm_url = normalize_url(url)
    clean_exp = (
        " ".join(_strip_control_chars(experience_requirement).split())
        if experience_requirement
        else None
    )

    return NormalizedJobData(
        title=normalize_title(title),
        company=normalize_company(company),
        description=normalize_description(description),
        location=normalize_location(location),
        remote_type=normalize_work_arrangement(remote_type),
        employment_type=normalize_employment_type(employment_type),
        experience_requirement=clean_exp or None,
        salary_min=norm_min,
        salary_max=norm_max,
        currency=norm_currency,
        url=norm_url,
        normalized_url=norm_url,
        source_name=(source_name.strip() if source_name else None) or "manual",
        external_id=external_id.strip() if external_id else None,
        posted_at=normalize_date(posted_at),
        expires_at=normalize_date(expires_at),
        status=status,
    )
