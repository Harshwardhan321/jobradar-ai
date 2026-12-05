import json
from typing import Optional, Type, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.core.config import settings
from app.services.ai.provider import AIProvider, AIProviderError

T = TypeVar("T", bound=BaseModel)


class OpenAIProvider(AIProvider):
    """OpenAI-compatible Chat Completions provider with structured JSON validation."""

    def __init__(
        self,
        *,
        api_key: Optional[str] = None,
        model: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        max_retries: Optional[int] = None,
    ) -> None:
        self._api_key = api_key if api_key is not None else settings.ai_api_key
        self._model = model or settings.ai_model
        self._base_url = (base_url or settings.ai_base_url).rstrip("/")
        self._timeout_seconds = (
            timeout_seconds
            if timeout_seconds is not None
            else settings.ai_timeout_seconds
        )
        self._max_retries = (
            max(0, min(5, max_retries))
            if max_retries is not None
            else max(0, min(5, settings.ai_max_retries))
        )

    @property
    def provider_name(self) -> str:
        return "openai"

    @property
    def model_name(self) -> str:
        return self._model

    def generate_structured_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        schema: Type[T],
    ) -> T:
        if not self._api_key or not self._api_key.strip():
            raise AIProviderError(
                "AI_API_KEY is not configured.",
                retryable=False,
                status_code=503,
            )

        endpoint = f"{self._base_url}/chat/completions"
        headers = {
            "Authorization": f"Bearer {self._api_key.strip()}",
            "Content-Type": "application/json",
        }
        body = {
            "model": self._model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }

        last_error: Optional[AIProviderError] = None
        for attempt in range(self._max_retries + 1):
            try:
                response = httpx.post(
                    endpoint,
                    headers=headers,
                    json=body,
                    timeout=self._timeout_seconds,
                )
                if response.status_code == 429 or response.status_code >= 500:
                    last_error = AIProviderError(
                        f"AI provider returned HTTP {response.status_code}.",
                        retryable=True,
                        status_code=response.status_code,
                    )
                    if attempt < self._max_retries:
                        continue
                    raise last_error

                if response.status_code >= 400:
                    raise AIProviderError(
                        f"AI provider rejected request with HTTP {response.status_code}.",
                        retryable=False,
                        status_code=response.status_code,
                    )

                payload = response.json()
                content = payload["choices"][0]["message"]["content"]
                parsed = json.loads(content) if isinstance(content, str) else content
                return schema.model_validate(parsed)

            except httpx.TimeoutException as exc:
                last_error = AIProviderError(
                    "AI provider request timed out.",
                    retryable=True,
                    status_code=504,
                )
                if attempt < self._max_retries:
                    continue
                raise last_error from exc
            except httpx.RequestError as exc:
                last_error = AIProviderError(
                    f"Network error contacting AI provider: {exc}",
                    retryable=True,
                    status_code=502,
                )
                if attempt < self._max_retries:
                    continue
                raise last_error from exc
            except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
                raise AIProviderError(
                    f"AI provider returned malformed JSON payload: {exc}",
                    retryable=False,
                    status_code=502,
                ) from exc
            except ValidationError as exc:
                raise AIProviderError(
                    f"AI provider output failed schema validation: {exc}",
                    retryable=False,
                    status_code=502,
                ) from exc

        raise last_error or AIProviderError("AI provider request failed.")


def get_ai_provider() -> AIProvider:
    """Factory returning the configured AIProvider instance."""
    provider_key = settings.ai_provider.strip().lower()
    if provider_key == "openai":
        return OpenAIProvider()
    raise AIProviderError(
        f"Unsupported AI provider '{settings.ai_provider}'.",
        retryable=False,
        status_code=500,
    )
