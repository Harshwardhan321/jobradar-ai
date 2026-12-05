from abc import ABC, abstractmethod
from typing import Any, Optional

from app.services.ingestion.models import RawJobRecord


class SourceFetchError(Exception):
    """Raised when a job source adapter fails to fetch jobs."""


class JobSourceAdapter(ABC):
    """Abstract contract for permitted public job source adapters."""

    @property
    @abstractmethod
    def source_id(self) -> str:
        """Unique identifier for this source adapter (e.g., 'greenhouse_public')."""

    @property
    @abstractmethod
    def display_name(self) -> str:
        """Human-readable display name for the source."""

    @property
    @abstractmethod
    def source_type(self) -> str:
        """Source category (e.g., 'ats_api', 'public_feed')."""

    @abstractmethod
    def fetch_jobs(
        self, config: Optional[dict[str, Any]] = None
    ) -> list[RawJobRecord]:
        """Fetch raw job records using permitted APIs/feeds."""
