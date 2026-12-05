import html
from html.parser import HTMLParser
from typing import Any, Optional, Union

import httpx
from pydantic import ValidationError

from app.services.ingestion.base import JobSourceAdapter, SourceFetchError
from app.services.ingestion.models import RawJobRecord

GREENHOUSE_API_BASE = "https://boards-api.greenhouse.io/v1/boards"
DEFAULT_TIMEOUT_SECONDS = 15.0


class _HTMLTextExtractor(HTMLParser):
    """Minimal HTML-to-plain-text extractor preserving block line breaks."""

    _BLOCK_TAGS = {"p", "br", "li", "div", "h1", "h2", "h3", "h4", "ul", "ol"}

    def __init__(self) -> None:
        super().__init__()
        self._parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, Optional[str]]]) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag.lower() in self._BLOCK_TAGS:
            self._parts.append("\n")

    def handle_data(self, data: str) -> None:
        self._parts.append(data)

    def get_text(self) -> str:
        return "".join(self._parts).strip()


def _html_to_text(raw_html: Optional[str]) -> Optional[str]:
    if not raw_html:
        return None
    unescaped = html.unescape(raw_html)
    parser = _HTMLTextExtractor()
    parser.feed(unescaped)
    parser.close()
    text = parser.get_text()
    return text or None


class GreenhouseAdapter(JobSourceAdapter):
    """Adapter for Greenhouse's publicly accessible Job Board API."""

    def __init__(self, timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS) -> None:
        self._timeout = timeout_seconds

    @property
    def source_id(self) -> str:
        return "greenhouse"

    @property
    def display_name(self) -> str:
        return "Greenhouse Public Job Board"

    @property
    def source_type(self) -> str:
        return "ats_api"

    def fetch_jobs(
        self, config: Optional[dict[str, Any]] = None
    ) -> list[RawJobRecord]:
        cfg = config or {}
        board_token = str(cfg.get("board_token") or "").strip()
        if not board_token:
            raise SourceFetchError(
                "Greenhouse 'board_token' is required in source configuration."
            )

        company_name = str(cfg.get("company_name") or "").strip() or (
            board_token.replace("-", " ").title()
        )
        endpoint = f"{GREENHOUSE_API_BASE}/{board_token}/jobs"

        try:
            response = httpx.get(
                endpoint,
                params={"content": "true"},
                timeout=self._timeout,
                headers={"Accept": "application/json"},
            )
            response.raise_for_status()
        except httpx.TimeoutException as exc:
            raise SourceFetchError(
                f"Greenhouse API request timed out for board '{board_token}'."
            ) from exc
        except httpx.HTTPStatusError as exc:
            status_code = exc.response.status_code
            if status_code == 404:
                raise SourceFetchError(
                    f"Greenhouse board '{board_token}' was not found (HTTP 404)."
                ) from exc
            if status_code == 429:
                raise SourceFetchError(
                    f"Greenhouse API rate limit exceeded for board '{board_token}' (HTTP 429)."
                ) from exc
            raise SourceFetchError(
                f"Greenhouse API returned HTTP {status_code} for board '{board_token}'."
            ) from exc
        except httpx.RequestError as exc:
            raise SourceFetchError(
                f"Network error contacting Greenhouse API: {exc}"
            ) from exc

        try:
            payload = response.json()
        except ValueError as exc:
            raise SourceFetchError(
                "Greenhouse API returned invalid JSON."
            ) from exc

        if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
            raise SourceFetchError(
                "Unexpected Greenhouse API response structure: expected object with 'jobs' list."
            )

        records: list[Union[RawJobRecord, dict[str, Any]]] = []
        for item in payload["jobs"]:
            if not isinstance(item, dict):
                records.append({"title": "", "company": company_name})
                continue

            raw_id = item.get("id")
            external_id = str(raw_id) if raw_id is not None else None

            loc_obj = item.get("location")
            location_name: Optional[str] = None
            if isinstance(loc_obj, dict):
                loc_val = loc_obj.get("name")
                if isinstance(loc_val, str):
                    location_name = loc_val

            description = _html_to_text(
                item.get("content") if isinstance(item.get("content"), str) else None
            )

            metadata: dict[str, Any] = {
                "board_token": board_token,
            }
            if isinstance(item.get("departments"), list):
                metadata["departments"] = [
                    d.get("name")
                    for d in item["departments"]
                    if isinstance(d, dict) and d.get("name")
                ]
            if isinstance(item.get("offices"), list):
                metadata["offices"] = [
                    o.get("name")
                    for o in item["offices"]
                    if isinstance(o, dict) and o.get("name")
                ]

            raw_dict: dict[str, Any] = {
                "external_id": external_id,
                "title": str(item.get("title") or ""),
                "company": company_name,
                "location": location_name,
                "description": description,
                "url": item.get("absolute_url")
                if isinstance(item.get("absolute_url"), str)
                else None,
                "posted_at": item.get("updated_at") or item.get("first_published"),
                "metadata": metadata,
            }
            try:
                records.append(RawJobRecord(**raw_dict))
            except ValidationError:
                records.append(raw_dict)

        return records
