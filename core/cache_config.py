"""Runtime cache configuration state - backward compatibility layer.

This module holds the effective cache settings after CLI flags are applied.
It delegates to the new typed Settings class in core.settings.

New code should use core.settings.get_settings() and the effective_cache_ttl_* properties.
"""

from __future__ import annotations

from core.settings import get_settings, apply_cli_overrides as _apply_cli_overrides


def _load_globals() -> None:
    """Load configuration into module globals for backward compatibility."""
    s = get_settings()

    globals()["CACHE_ENABLED"] = s.cache_enabled
    globals()["CACHE_TTL_STOCK_SECONDS"] = float(s.effective_cache_ttl_stock)
    globals()["CACHE_TTL_NEWS_SECONDS"] = float(s.effective_cache_ttl_news)
    globals()["CACHE_TTL_MARKET_SECONDS"] = float(s.effective_cache_ttl_market)


# Initialize on import
_load_globals()

# Internal flag to track if CLI override was applied
_cache_cli_overridden: bool = False


def apply_cli_overrides(
    no_cache: bool = False,
    force_refresh: bool = False,
    cache_ttl_stock: int | None = None,
    cache_ttl_news: int | None = None,
    cache_ttl_market: int | None = None,
) -> None:
    """Apply CLI flag overrides to cache configuration.

    Args:
        no_cache: If True, disable caching entirely.
        force_refresh: If True, bypass cache for this run (treat all entries as expired).
        cache_ttl_stock: Override stock data TTL in seconds.
        cache_ttl_news: Override news TTL in seconds.
        cache_ttl_market: Override market data TTL in seconds.
    """
    global CACHE_ENABLED, CACHE_TTL_STOCK_SECONDS, CACHE_TTL_NEWS_SECONDS, CACHE_TTL_MARKET_SECONDS
    global _cache_cli_overridden

    _cache_cli_overridden = True

    # Apply to global Settings instance
    new_settings = _apply_cli_overrides(
        no_cache=no_cache,
        force_refresh=force_refresh,
        cache_ttl_stock=cache_ttl_stock,
        cache_ttl_news=cache_ttl_news,
        cache_ttl_market=cache_ttl_market,
    )

    # Update module globals
    CACHE_ENABLED = new_settings.cache_enabled
    CACHE_TTL_STOCK_SECONDS = float(new_settings.effective_cache_ttl_stock)
    CACHE_TTL_NEWS_SECONDS = float(new_settings.effective_cache_ttl_news)
    CACHE_TTL_MARKET_SECONDS = float(new_settings.effective_cache_ttl_market)


def is_cli_overridden() -> bool:
    """Return True if CLI overrides have been applied."""
    return _cache_cli_overridden


def reset_to_defaults() -> None:
    """Reset to default configuration (for testing)."""
    global CACHE_ENABLED, CACHE_TTL_STOCK_SECONDS, CACHE_TTL_NEWS_SECONDS, CACHE_TTL_MARKET_SECONDS
    global _cache_cli_overridden

    from core.settings import reset_settings
    reset_settings()
    _load_globals()
    _cache_cli_overridden = False


# Re-export for backward compatibility
__all__ = [
    "CACHE_ENABLED",
    "CACHE_TTL_STOCK_SECONDS",
    "CACHE_TTL_NEWS_SECONDS",
    "CACHE_TTL_MARKET_SECONDS",
    "apply_cli_overrides",
    "is_cli_overridden",
    "reset_to_defaults",
]