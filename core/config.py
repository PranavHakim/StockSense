"""Application configuration - backward compatibility layer.

This module provides the legacy globals (NEWS_API_KEY, CACHE_ENABLED, etc.)
by delegating to the new typed Settings class in core.settings.

New code should import from core.settings instead.
"""

from __future__ import annotations

from core.settings import get_settings


def _load_globals() -> None:
    """Load configuration into module globals for backward compatibility."""
    s = get_settings()

    # NewsAPI
    globals()["NEWS_API_KEY"] = s.news_api_key

    # Cache
    globals()["CACHE_ENABLED"] = s.cache_enabled
    globals()["CACHE_TTL_STOCK_SECONDS"] = s.cache_ttl_stock_seconds
    globals()["CACHE_TTL_NEWS_SECONDS"] = s.cache_ttl_news_seconds
    globals()["CACHE_TTL_MARKET_SECONDS"] = s.cache_ttl_market_seconds


# Initialize on import
_load_globals()

# Re-export for backward compatibility
__all__ = [
    "NEWS_API_KEY",
    "CACHE_ENABLED",
    "CACHE_TTL_STOCK_SECONDS",
    "CACHE_TTL_NEWS_SECONDS",
    "CACHE_TTL_MARKET_SECONDS",
]