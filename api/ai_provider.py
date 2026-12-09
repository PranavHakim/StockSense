"""AI provider abstraction for StockSense.

Defines a provider-neutral interface for LLM interactions so the AI backend
can be changed without rewriting application logic.
"""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Protocol, runtime_checkable


@dataclass(frozen=True, slots=True)
class AIMessage:
    """A single message in a conversation."""

    role: str  # "system", "user", "assistant"
    content: str


@dataclass(frozen=True, slots=True)
class AIResponse:
    """Response from an AI provider."""

    content: str
    model: str
    usage: dict | None = None  # token usage if available
    finish_reason: str | None = None


@dataclass(frozen=True, slots=True)
class AIError(Exception):
    """Raised when an AI request fails."""

    message: str
    status_code: int | None = None
    retry_after: float | None = None  # seconds to wait before retry
    is_transient: bool = False

    def __post_init__(self) -> None:
        Exception.__init__(self, self.message)


@runtime_checkable
class AIProvider(Protocol):
    """Protocol for AI providers.

    Implementations must be thread-safe and respect rate limits.
    """

    @property
    def name(self) -> str:
        """Provider identifier (e.g., 'nvidia', 'openai', 'anthropic')."""
        ...

    @property
    def model(self) -> str:
        """Model identifier (e.g., 'nvidia/nemotron-3-ultra')."""
        ...

    def complete(
        self,
        messages: list[AIMessage],
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> AIResponse:
        """Send a completion request and return the response.

        Args:
            messages: Conversation history
            temperature: Sampling temperature (0.0-2.0)
            max_tokens: Maximum tokens in response

        Returns:
            AIResponse with content and metadata

        Raises:
            AIError: On API errors, rate limits, or timeouts
        """
        ...

    def is_available(self) -> bool:
        """Return True if the provider is configured and available."""
        ...


class BaseAIClient(ABC):
    """Abstract base class for AI clients.

    Provides common functionality: retry logic, timeout handling,
    error classification. Subclasses implement provider-specific
    request/response formatting.
    """

    def __init__(
        self,
        api_key: str,
        base_url: str,
        model: str,
        timeout_seconds: float = 30.0,
        max_retries: int = 2,
        backoff_base: float = 1.0,
    ):
        self._api_key = api_key
        self._base_url = base_url.rstrip("/")
        self._model = model
        self._timeout = timeout_seconds
        self._max_retries = max_retries
        self._backoff_base = backoff_base

    @property
    def name(self) -> str:
        return self.__class__.__name__.replace("Client", "").lower()

    @property
    def model(self) -> str:
        return self._model

    @abstractmethod
    def _make_request(
        self,
        messages: list[AIMessage],
        temperature: float,
        max_tokens: int,
    ) -> AIResponse:
        """Make a single request to the provider.

        This is called by complete() with retry logic wrapped around it.
        Subclasses must implement the actual HTTP request.

        Raises:
            AIError: On any error (will be classified and possibly retried)
        """
        ...

    def _classify_error(self, exc: Exception, status_code: int | None = None) -> AIError:
        """Classify an exception into an AIError with retry metadata."""
        # Default classification - subclasses can override
        if isinstance(exc, TimeoutError):
            return AIError(
                message=f"Request timed out after {self._timeout}s",
                status_code=408,
                is_transient=True,
            )
        if isinstance(exc, ConnectionError):
            return AIError(
                message="Connection failed",
                status_code=503,
                is_transient=True,
            )
        # HTTP status codes
        if status_code == 429:
            return AIError(
                message="Rate limit exceeded",
                status_code=429,
                is_transient=True,
                retry_after=60.0,  # default, override if Retry-After header present
            )
        if status_code and 500 <= status_code < 600:
            return AIError(
                message=f"Server error: {status_code}",
                status_code=status_code,
                is_transient=True,
            )
        if status_code and 400 <= status_code < 500:
            return AIError(
                message=f"Client error: {status_code}",
                status_code=status_code,
                is_transient=False,
            )
        return AIError(
            message=str(exc),
            status_code=status_code,
            is_transient=False,
        )

    def _calculate_backoff(self, attempt: int, retry_after: float | None = None) -> float:
        """Calculate backoff time with jitter."""
        import random
        if retry_after is not None:
            base = retry_after
        else:
            base = self._backoff_base * (2 ** attempt)
        # Add jitter: 0.5x to 1.5x
        return base * (0.5 + random.random())

    def complete(
        self,
        messages: list[AIMessage],
        temperature: float = 0.2,
        max_tokens: int = 1024,
    ) -> AIResponse:
        """Send a completion request with retry logic."""
        import time

        last_error: AIError | None = None

        for attempt in range(self._max_retries + 1):
            try:
                return self._make_request(messages, temperature, max_tokens)
            except AIError as e:
                last_error = e
                if not e.is_transient or attempt == self._max_retries:
                    raise
                backoff = self._calculate_backoff(attempt, e.retry_after)
                time.sleep(backoff)
            except Exception as e:
                last_error = self._classify_error(e)
                if not last_error.is_transient or attempt == self._max_retries:
                    raise last_error
                backoff = self._calculate_backoff(attempt)
                time.sleep(backoff)

        # Should not reach here, but safety net
        assert last_error is not None
        raise last_error

    def is_available(self) -> bool:
        """Check if client is configured with valid credentials."""
        return bool(self._api_key and self._api_key.strip())


# Provider registry for dynamic selection
_PROVIDER_REGISTRY: dict[str, type[BaseAIClient]] = {}


def register_provider(name: str, client_class: type[BaseAIClient]) -> None:
    """Register an AI provider implementation."""
    _PROVIDER_REGISTRY[name.lower()] = client_class


def get_provider_class(name: str) -> type[BaseAIClient] | None:
    """Get a provider class by name."""
    return _PROVIDER_REGISTRY.get(name.lower())


def create_ai_client(
    provider: str,
    api_key: str,
    base_url: str,
    model: str,
    timeout_seconds: float = 30.0,
    max_retries: int = 2,
    backoff_base: float = 1.0,
) -> BaseAIClient:
    """Factory function to create an AI client by provider name."""
    client_class = get_provider_class(provider)
    if client_class is None:
        raise ValueError(f"Unknown AI provider: {provider}. Available: {list(_PROVIDER_REGISTRY.keys())}")
    return client_class(
        api_key=api_key,
        base_url=base_url,
        model=model,
        timeout_seconds=timeout_seconds,
        max_retries=max_retries,
        backoff_base=backoff_base,
    )