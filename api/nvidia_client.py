"""NVIDIA AI client implementation using OpenAI-compatible API.

NVIDIA's inference API at integrate.api.nvidia.com/v1 is OpenAI-compatible,
so we use the openai SDK with a custom base URL.
"""

from __future__ import annotations

from dataclasses import replace
import logging
from typing import Any

from openai import OpenAI
from openai.types.chat import ChatCompletion

from api.ai_provider import AIError, AIMessage, AIResponse, BaseAIClient, register_provider
from api.rate_limiter import get_global_limiter, RateLimitConfig
from core.settings import get_settings


logger = logging.getLogger(__name__)


class NVIDIAClient(BaseAIClient):
    """NVIDIA AI client using OpenAI-compatible SDK with rate limiting."""

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        backoff_base: float = 1.0,
        rate_limit_rpm: int = 35,
    ):
        super().__init__(
            api_key=api_key,
            base_url=base_url,
            model=model,
            timeout_seconds=timeout_seconds,
            max_retries=max_retries,
            backoff_base=backoff_base,
        )
        self._client = OpenAI(
            api_key=api_key,
            base_url=base_url,
            timeout=timeout_seconds,
            max_retries=0,  # We handle retries ourselves
        )
        # Initialize rate limiter with configured RPM
        limiter_config = RateLimitConfig(requests_per_minute=rate_limit_rpm, burst_allowance=5)
        self._rate_limiter = get_global_limiter(limiter_config)

    @property
    def name(self) -> str:
        return "nvidia"

    def _make_request(
        self,
        messages: list[AIMessage],
        temperature: float,
        max_tokens: int,
    ) -> AIResponse:
        """Make a request to NVIDIA API with rate limiting."""
        # Acquire rate limit token
        if not self._rate_limiter.acquire(timeout=self._timeout):
            raise AIError(
                message="Rate limit timeout: could not acquire token within timeout",
                status_code=429,
                is_transient=True,
                retry_after=60.0,
            )

        # Convert messages to OpenAI format
        openai_messages = [
            {"role": msg.role, "content": msg.content} for msg in messages
        ]

        try:
            response: ChatCompletion = self._client.chat.completions.create(
                model=self._model,
                messages=openai_messages,
                temperature=temperature,
                max_tokens=max_tokens,
            )
        except Exception as e:
            # Classify and re-raise with rate limit info
            status_code = getattr(e, "status_code", None)
            retry_after = getattr(e, "retry_after", None)
            ai_error = self._classify_error(e, status_code)
            if retry_after is not None:
                ai_error = replace(ai_error, retry_after=retry_after)
            if status_code == 429:
                ai_error = replace(ai_error, is_transient=True, retry_after=retry_after or 60.0)
            raise ai_error

        # Extract response content
        if not response.choices or not response.choices[0].message.content:
            raise AIError(
                message="Empty response from NVIDIA API",
                status_code=500,
                is_transient=True,
            )

        content = response.choices[0].message.content

        # Build usage dict if available
        usage = None
        if response.usage:
            usage = {
                "prompt_tokens": response.usage.prompt_tokens,
                "completion_tokens": response.usage.completion_tokens,
                "total_tokens": response.usage.total_tokens,
            }

        return AIResponse(
            content=content,
            model=response.model,
            usage=usage,
            finish_reason=response.choices[0].finish_reason,
        )

    def _classify_error(self, exc: Exception, status_code: int | None = None) -> AIError:
        """Classify OpenAI SDK exceptions into AIError."""
        # Check for specific OpenAI error types
        error_type = type(exc).__name__

        # Rate limit errors
        if "RateLimitError" in error_type or status_code == 429:
            retry_after = getattr(exc, "retry_after", None)
            return AIError(
                message="Rate limit exceeded",
                status_code=429,
                is_transient=True,
                retry_after=retry_after or 60.0,
            )

        # Authentication errors
        if "AuthenticationError" in error_type or status_code == 401:
            return AIError(
                message="Invalid API key",
                status_code=401,
                is_transient=False,
            )

        # Permission errors
        if "PermissionDeniedError" in error_type or status_code == 403:
            return AIError(
                message="Permission denied",
                status_code=403,
                is_transient=False,
            )

        # Not found
        if "NotFoundError" in error_type or status_code == 404:
            return AIError(
                message="Model not found",
                status_code=404,
                is_transient=False,
            )

        # Timeout
        if "Timeout" in error_type or isinstance(exc, TimeoutError):
            return AIError(
                message=f"Request timed out after {self._timeout}s",
                status_code=408,
                is_transient=True,
            )

        # Connection errors
        if "APIConnectionError" in error_type or isinstance(exc, ConnectionError):
            return AIError(
                message="Connection failed",
                status_code=503,
                is_transient=True,
            )

        # Server errors
        if "InternalServerError" in error_type or (status_code and 500 <= status_code < 600):
            return AIError(
                message=f"Server error: {status_code}",
                status_code=status_code or 500,
                is_transient=True,
            )

        # Bad request
        if "BadRequestError" in error_type or status_code == 400:
            return AIError(
                message=f"Bad request: {exc}",
                status_code=400,
                is_transient=False,
            )

        # Default
        return AIError(
            message=str(exc),
            status_code=status_code,
            is_transient=False,
        )


# Register the provider
register_provider("nvidia", NVIDIAClient)


def create_nvidia_client_from_settings() -> NVIDIAClient | None:
    """Create NVIDIA client from global settings if configured."""
    settings = get_settings()
    if not settings.is_ai_configured:
        return None
    if settings.ai_provider != "nvidia":
        return None

    return NVIDIAClient(
        api_key=settings.ai_api_key,
        base_url=settings.ai_base_url,
        model=settings.ai_model,
        timeout_seconds=settings.ai_timeout_seconds,
        max_retries=settings.ai_max_retries,
        backoff_base=settings.ai_backoff_base,
        rate_limit_rpm=settings.ai_rate_limit_rpm,
    )