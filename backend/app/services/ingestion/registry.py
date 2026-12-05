from app.services.ingestion.base import JobSourceAdapter


class DuplicateAdapterError(Exception):
    """Raised when registering an adapter with an already-registered source_id."""


class UnknownSourceError(Exception):
    """Raised when requesting an unregistered source_id."""


class SourceRegistry:
    """In-memory registry for JobSourceAdapter instances."""

    def __init__(self) -> None:
        self._adapters: dict[str, JobSourceAdapter] = {}

    def register(self, adapter: JobSourceAdapter) -> None:
        if adapter.source_id in self._adapters:
            raise DuplicateAdapterError(
                f"Adapter '{adapter.source_id}' is already registered."
            )
        self._adapters[adapter.source_id] = adapter

    def get(self, source_id: str) -> JobSourceAdapter:
        adapter = self._adapters.get(source_id)
        if adapter is None:
            raise UnknownSourceError(f"No adapter registered for '{source_id}'.")
        return adapter

    def list_sources(self) -> list[str]:
        return sorted(self._adapters.keys())

    def unregister(self, source_id: str) -> None:
        self._adapters.pop(source_id, None)


def create_default_registry() -> SourceRegistry:
    """Create and populate the default SourceRegistry with built-in adapters."""
    from app.services.ingestion.adapters.greenhouse import GreenhouseAdapter

    registry = SourceRegistry()
    registry.register(GreenhouseAdapter())
    return registry


default_registry = create_default_registry()
