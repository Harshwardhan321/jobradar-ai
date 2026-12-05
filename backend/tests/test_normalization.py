from datetime import datetime, timezone

import pytest

from app.services.normalization_service import (
    normalize_company,
    normalize_date,
    normalize_description,
    normalize_employment_type,
    normalize_job_data,
    normalize_location,
    normalize_salary,
    normalize_title,
    normalize_url,
    normalize_work_arrangement,
)


def test_normalize_work_arrangement() -> None:
    assert normalize_work_arrangement("work from home") == "remote"
    assert normalize_work_arrangement("  WFH ") == "remote"
    assert normalize_work_arrangement("Fully Remote") == "remote"
    assert normalize_work_arrangement("Remote Job") == "remote"
    assert normalize_work_arrangement("Hybrid Work") == "hybrid"
    assert normalize_work_arrangement("office-based") == "onsite"
    assert normalize_work_arrangement("On-Site") == "onsite"
    assert normalize_work_arrangement("on site") == "onsite"
    assert normalize_work_arrangement("flexible maybe") == "unknown"
    assert normalize_work_arrangement(None) == "unknown"
    assert normalize_work_arrangement("") == "unknown"


def test_normalize_employment_type() -> None:
    assert normalize_employment_type("Full Time") == "full-time"
    assert normalize_employment_type("FT") == "full-time"
    assert normalize_employment_type("Part time") == "part-time"
    assert normalize_employment_type("PT") == "part-time"
    assert normalize_employment_type("Intern") == "internship"
    assert normalize_employment_type("Contractor") == "contract"
    assert normalize_employment_type("Temporary") == "other"
    assert normalize_employment_type("unknown-type") == "unknown"
    assert normalize_employment_type(None) == "unknown"


def test_normalize_title() -> None:
    assert normalize_title(" Senior   Software Engineer ") == "Senior Software Engineer"
    assert (
        normalize_title("Software Engineer - Backend\u200b")
        == "Software Engineer - Backend"
    )
    assert normalize_title("Staff Principal DevOps / Platform") == "Staff Principal DevOps / Platform"
    assert normalize_title(None) == ""


def test_normalize_company() -> None:
    assert normalize_company("  Acme   Labs Inc. ") == "Acme Labs Inc."
    assert normalize_company("IBM") == "IBM"
    assert normalize_company("acme labs") == "Acme Labs"
    assert normalize_company(None) == ""


def test_normalize_location() -> None:
    assert normalize_location("  San Francisco ,  CA , USA ") == "San Francisco, CA, USA"
    assert normalize_location("   ") is None
    assert normalize_location(None) is None


def test_normalize_description() -> None:
    raw = "Line one  with   spaces\r\n\r\n\r\nLine two\r\n  Line three  "
    assert normalize_description(raw) == "Line one with spaces\n\nLine two\nLine three"
    assert normalize_description("   \n\r ") is None
    assert normalize_description(None) is None


def test_normalize_url() -> None:
    assert (
        normalize_url("  HTTPS://Careers.Example.COM/jobs/123/?utm_source=x&gh_jid=42 ")
        == "https://careers.example.com/jobs/123?gh_jid=42"
    )
    assert normalize_url("https://example.com/jobs/") == "https://example.com/jobs"
    assert normalize_url("not-a-url") is None
    assert normalize_url("ftp://example.com/file") is None
    assert normalize_url(None) is None


def test_normalize_date() -> None:
    dt = normalize_date("2026-11-30T12:00:00Z")
    assert dt == datetime(2026, 11, 30, 12, 0, 0, tzinfo=timezone.utc)

    naive_dt = normalize_date(datetime(2026, 11, 30, 8, 0))
    assert naive_dt == datetime(2026, 11, 30, 8, 0, tzinfo=timezone.utc)

    # Ambiguous slash dates are not guessed
    assert normalize_date("01/02/2026") is None
    assert normalize_date("invalid-date") is None
    assert normalize_date(None) is None


def test_normalize_salary() -> None:
    assert normalize_salary("150,000", "190000", "usd") == (150000, 190000, "USD")
    assert normalize_salary("ambiguous", None, None) == (None, None, None)

    with pytest.raises(ValueError):
        normalize_salary(200000, 100000, "USD")


def test_normalize_job_data_and_idempotency() -> None:
    first = normalize_job_data(
        title="  Senior   Backend Engineer - Python ",
        company="linearity labs",
        description="Build APIs.\r\n\r\n\r\nScale systems.",
        location="San Francisco , CA ",
        remote_type="WFH",
        employment_type="FT",
        salary_min="160,000",
        salary_max=200000,
        currency="usd",
        url="HTTPS://Example.com/jobs/1/?utm_campaign=fall&id=1",
        posted_at="2026-11-30",
    )

    assert first.title == "Senior Backend Engineer - Python"
    assert first.company == "Linearity Labs"
    assert first.location == "San Francisco, CA"
    assert first.remote_type == "remote"
    assert first.employment_type == "full-time"
    assert first.salary_min == 160000
    assert first.salary_max == 200000
    assert first.currency == "USD"
    assert first.normalized_url == "https://example.com/jobs/1?id=1"

    # Idempotency: normalizing the normalized output yields identical result
    second = normalize_job_data(
        title=first.title,
        company=first.company,
        description=first.description,
        location=first.location,
        remote_type=first.remote_type,
        employment_type=first.employment_type,
        salary_min=first.salary_min,
        salary_max=first.salary_max,
        currency=first.currency,
        url=first.url,
        posted_at=first.posted_at,
    )
    assert second == first
