"""Core module exports for StockSense (lazy-loaded to prevent circular imports)."""

from importlib import import_module

_EXPORTS = {
    "StockSenseService": "core.app_service",
    "get_service": "core.app_service",
    "get_cached": "core.cache",
    "set_cached": "core.cache",
    "clear_cache": "core.cache",
    "CacheManager": "core.cache_manager",
    "get_cache_manager": "core.cache_manager",
    "APP_NAME": "core.metadata",
    "APP_VERSION": "core.metadata",
    "APP_AUTHOR": "core.metadata",
    "Portfolio": "core.portfolio",
    "Holding": "core.portfolio",
    "Transaction": "core.portfolio",
    "PortfolioStorage": "core.portfolio_storage",
    "ListedCompany": "core.search",
    "search_companies": "core.search",
    "load_settings": "core.settings",
    "save_settings": "core.settings",
    "WatchlistItem": "core.watchlist",
    "WatchlistAlert": "core.watchlist",
    "WatchlistStorage": "core.watchlist",
    "PriceAlert": "core.watchlist",
    "AlertCondition": "core.watchlist",
    "AlertStatus": "core.watchlist",
    "ScreenerCriteria": "core.screener_storage",
    "load_screener_presets": "core.screener_storage",
    "save_screener_presets": "core.screener_storage",
    "add_screener_preset": "core.screener_storage",
    "remove_screener_preset": "core.screener_storage",
    "get_screener_preset": "core.screener_storage",
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name: str):
    if name in _EXPORTS:
        module = import_module(_EXPORTS[name])
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
