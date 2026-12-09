"""Application configuration with typed settings.

Provides a centralized Settings object loaded from environment variables
with sensible defaults. Replaces module-level globals in core.config and
core.cache_config.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from dotenv import load_dotenv

load_dotenv()


def _get_env(key: str, default: str) -> str:
    """Get environment variable with default."""
    return os.getenv(key, default)


def _get_env_int(key: str, default: int) -> int:
    """Get environment variable as int with default."""
    try:
        return int(os.getenv(key, str(default)))
    except ValueError:
        return default


def _get_env_float(key: str, default: float) -> float:
    """Get environment variable as float with default."""
    try:
        return float(os.getenv(key, str(default)))
    except ValueError:
        return default


def _get_env_bool(key: str, default: bool) -> bool:
    """Get environment variable as bool with default."""
    val = os.getenv(key, str(default)).lower()
    return val in {"1", "true", "yes", "on"}


@dataclass(frozen=True, slots=True)
class Settings:
    """Complete application configuration loaded from environment.

    All settings have sensible defaults and can be overridden via
    environment variables. The frozen dataclass ensures configuration
    is immutable after loading.
    """

    # ============================================================
    # Application metadata
    # ============================================================
    app_version: str = "v0.5.0-dev"
    app_name: str = "StockSense"

    # ============================================================
    # Paths
    # ============================================================
    data_dir: Path = field(default_factory=lambda: Path("data"))
    cache_dir: Path = field(default_factory=lambda: Path("cache"))
    reports_dir: Path = field(default_factory=lambda: Path("reports"))
    logs_dir: Path = field(default_factory=lambda: Path("logs"))
    portfolio_dir: Path = field(default_factory=lambda: Path("portfolio"))

    # ============================================================
    # NewsAPI Configuration
    # ============================================================
    news_api_key: str = field(default_factory=lambda: _get_env("NEWS_API_KEY", ""))
    news_api_timeout_connect: float = field(default_factory=lambda: _get_env_float("NEWS_API_TIMEOUT_CONNECT", 10.0))
    news_api_timeout_read: float = field(default_factory=lambda: _get_env_float("NEWS_API_TIMEOUT_READ", 15.0))
    news_api_max_retries: int = field(default_factory=lambda: _get_env_int("NEWS_API_MAX_RETRIES", 2))
    news_api_backoff_base: float = field(default_factory=lambda: _get_env_float("NEWS_API_BACKOFF_BASE", 1.0))

    # ============================================================
    # Cache Configuration
    # ============================================================
    cache_enabled: bool = field(default_factory=lambda: _get_env_bool("STOCKSENSE_CACHE_ENABLED", True))
    cache_ttl_stock_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_TTL_STOCK", 300))
    cache_ttl_news_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_TTL_NEWS", 600))
    cache_ttl_market_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_TTL_MARKET", 120))
    cache_ttl_portfolio_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_TTL_PORTFOLIO", 60))

    # Cache Manager (tiered storage)
    cache_max_memory_entries: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_MAX_MEM_ENTRIES", 1000))
    cache_max_memory_mb: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_MAX_MEM_MB", 50))
    cache_max_disk_entries: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_MAX_DISK_ENTRIES", 5000))
    cache_max_disk_mb: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_MAX_DISK_MB", 200))
    cache_disk_cache_dir: Path = field(default_factory=lambda: Path("cache") / "disk")
    cache_stale_grace_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_CACHE_STALE_GRACE", 3600))

    # ============================================================
    # AI Configuration
    # ============================================================
    ai_enabled: bool = field(default_factory=lambda: _get_env_bool("STOCKSENSE_AI_ENABLED", False))
    ai_provider: Literal["nvidia", "openai", "anthropic"] = field(
        default_factory=lambda: _get_env("STOCKSENSE_AI_PROVIDER", "nvidia").lower()  # type: ignore[return-value]
    )
    ai_api_key: str = field(default_factory=lambda: _get_env("STOCKSENSE_AI_API_KEY", ""))
    ai_base_url: str = field(default_factory=lambda: _get_env("STOCKSENSE_AI_BASE_URL", "https://integrate.api.nvidia.com/v1"))
    ai_model: str = field(default_factory=lambda: _get_env("STOCKSENSE_AI_MODEL", "nvidia/nemotron-3-ultra"))
    ai_timeout_seconds: float = field(default_factory=lambda: _get_env_float("STOCKSENSE_AI_TIMEOUT", 30.0))
    ai_max_retries: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_AI_MAX_RETRIES", 2))
    ai_backoff_base: float = field(default_factory=lambda: _get_env_float("STOCKSENSE_AI_BACKOFF_BASE", 1.0))
    ai_rate_limit_rpm: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_AI_RATE_LIMIT_RPM", 35))
    ai_temperature: float = field(default_factory=lambda: _get_env_float("STOCKSENSE_AI_TEMPERATURE", 0.2))
    ai_max_tokens: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_AI_MAX_TOKENS", 1024))

    # ============================================================
    # Market Data Configuration
    # ============================================================
    market_timeout_seconds: float = field(default_factory=lambda: _get_env_float("STOCKSENSE_MARKET_TIMEOUT", 15.0))
    market_max_retries: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_MARKET_MAX_RETRIES", 2))

    # ============================================================
    # Portfolio Configuration
    # ============================================================
    portfolio_currency: str = field(default_factory=lambda: _get_env("STOCKSENSE_PORTFOLIO_CURRENCY", "INR"))
    portfolio_price_stale_threshold_seconds: int = field(default_factory=lambda: _get_env_int("STOCKSENSE_PORTFOLIO_STALE_THRESHOLD", 300))

    # ============================================================
    # CLI overrides (runtime, not persisted)
    # ============================================================
    cli_no_cache: bool = False
    cli_force_refresh: bool = False
    cli_cache_ttl_stock: int | None = None
    cli_cache_ttl_news: int | None = None
    cli_cache_ttl_market: int | None = None

    def with_cli_overrides(
        self,
        no_cache: bool = False,
        force_refresh: bool = False,
        cache_ttl_stock: int | None = None,
        cache_ttl_news: int | None = None,
        cache_ttl_market: int | None = None,
    ) -> Settings:
        """Return a new Settings instance with CLI overrides applied."""
        return Settings(
            app_version=self.app_version,
            app_name=self.app_name,
            data_dir=self.data_dir,
            cache_dir=self.cache_dir,
            reports_dir=self.reports_dir,
            logs_dir=self.logs_dir,
            portfolio_dir=self.portfolio_dir,
            news_api_key=self.news_api_key,
            news_api_timeout_connect=self.news_api_timeout_connect,
            news_api_timeout_read=self.news_api_timeout_read,
            news_api_max_retries=self.news_api_max_retries,
            news_api_backoff_base=self.news_api_backoff_base,
            cache_enabled=False if no_cache else self.cache_enabled,
            cache_ttl_stock_seconds=0 if force_refresh else (cache_ttl_stock or self.cache_ttl_stock_seconds),
            cache_ttl_news_seconds=0 if force_refresh else (cache_ttl_news or self.cache_ttl_news_seconds),
            cache_ttl_market_seconds=0 if force_refresh else (cache_ttl_market or self.cache_ttl_market_seconds),
            cache_ttl_portfolio_seconds=self.cache_ttl_portfolio_seconds,
            cache_max_memory_entries=self.cache_max_memory_entries,
            cache_max_memory_mb=self.cache_max_memory_mb,
            cache_max_disk_entries=self.cache_max_disk_entries,
            cache_max_disk_mb=self.cache_max_disk_mb,
            cache_disk_cache_dir=self.cache_disk_cache_dir,
            cache_stale_grace_seconds=self.cache_stale_grace_seconds,
            ai_enabled=self.ai_enabled,
            ai_provider=self.ai_provider,
            ai_api_key=self.ai_api_key,
            ai_base_url=self.ai_base_url,
            ai_model=self.ai_model,
            ai_timeout_seconds=self.ai_timeout_seconds,
            ai_max_retries=self.ai_max_retries,
            ai_backoff_base=self.ai_backoff_base,
            ai_rate_limit_rpm=self.ai_rate_limit_rpm,
            ai_temperature=self.ai_temperature,
            ai_max_tokens=self.ai_max_tokens,
            market_timeout_seconds=self.market_timeout_seconds,
            market_max_retries=self.market_max_retries,
            portfolio_currency=self.portfolio_currency,
            portfolio_price_stale_threshold_seconds=self.portfolio_price_stale_threshold_seconds,
            cli_no_cache=no_cache,
            cli_force_refresh=force_refresh,
            cli_cache_ttl_stock=cache_ttl_stock,
            cli_cache_ttl_news=cache_ttl_news,
            cli_cache_ttl_market=cache_ttl_market,
        )

    @property
    def effective_cache_ttl_stock(self) -> int:
        """Effective stock cache TTL considering CLI overrides."""
        if self.cli_no_cache or self.cli_force_refresh:
            return 0
        if self.cli_cache_ttl_stock is not None:
            return self.cli_cache_ttl_stock
        return self.cache_ttl_stock_seconds

    @property
    def effective_cache_ttl_news(self) -> int:
        """Effective news cache TTL considering CLI overrides."""
        if self.cli_no_cache or self.cli_force_refresh:
            return 0
        if self.cli_cache_ttl_news is not None:
            return self.cli_cache_ttl_news
        return self.cache_ttl_news_seconds

    @property
    def effective_cache_ttl_market(self) -> int:
        """Effective market cache TTL considering CLI overrides."""
        if self.cli_no_cache or self.cli_force_refresh:
            return 0
        if self.cli_cache_ttl_market is not None:
            return self.cli_cache_ttl_market
        return self.cache_ttl_market_seconds

    @property
    def is_ai_configured(self) -> bool:
        """Return True if AI is enabled and API key is present."""
        return self.ai_enabled and bool(self.ai_api_key.strip())


# Global settings instance (loaded once at startup)
_SETTINGS: Settings | None = None


def get_settings() -> Settings:
    """Get the global Settings instance, loading on first call."""
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = Settings()
    return _SETTINGS


def reset_settings() -> None:
    """Reset the global settings (mainly for testing)."""
    global _SETTINGS
    _SETTINGS = None



    @property
    def portfolio_file_path(self) -> Path:
        """Compatibility alias for portfolio JSON file path."""
        return getattr(self, "portfolio_path", Path("data/portfolio.json"))

def apply_cli_overrides(
    no_cache: bool = False,
    force_refresh: bool = False,
    cache_ttl_stock: int | None = None,
    cache_ttl_news: int | None = None,
    cache_ttl_market: int | None = None,
) -> Settings:
    """Apply CLI overrides to global settings and return new instance."""
    global _SETTINGS
    base = get_settings()
    _SETTINGS = base.with_cli_overrides(
        no_cache=no_cache,
        force_refresh=force_refresh,
        cache_ttl_stock=cache_ttl_stock,
        cache_ttl_news=cache_ttl_news,
        cache_ttl_market=cache_ttl_market,
    )
    return _SETTINGS
