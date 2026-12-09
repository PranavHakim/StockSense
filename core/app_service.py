"""UI-agnostic application facade for StockSense v1.0.

Provides a clean service layer wrapping all API and core modules
without any terminal/UI dependencies. All network/AI operations
should be run in background threads by the UI layer.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path
from typing import Any

from api.ai_summary import (
    AIError,
    NewsSummary,
    StockSummary,
    generate_news_summary,
    generate_stock_summary,
    is_ai_available,
)
from api.analytics import (
    FundamentalAnalysis,
    analyze_stock_fundamentals,
    compare_with_peers,
)
from api.market import (
    Commodity,
    CurrencyRate,
    MarketIndex,
    MarketMover,
    fetch_commodities,
    fetch_currency_rates,
    fetch_global_indices,
    fetch_market_movers,
    fetch_market_overview,
)
from api.news import NewsArticle, fetch_stock_news
from api.news_intelligence import (
    EnhancedNewsArticle,
    fetch_enhanced_stock_news,
    get_news_summary_stats,
)
from api.nvidia_client import create_nvidia_client_from_settings
from api.rate_limiter import TokenBucketRateLimiter
from api.stock import (
    HistoricalPrice,
    HistoricalPrices,
    QuarterlyResult,
    ShareholdingPattern,
    StockInfo,
    fetch_dividend_history,
    fetch_historical_prices,
    fetch_quarterly_results,
    fetch_shareholding_pattern,
    fetch_stock_info,
)
from api.technicals import (
    TimeframeSummary,
    TechnicalAnalysisReport,
    analyze_technicals,
    analyze_multi_timeframe,
)
from core.cache_manager import UnifiedCache, get_cache, invalidate_cache
from core.portfolio import (
    Holding,
    Portfolio,
    Transaction,
    TransactionType,
)
from core.portfolio_storage import (
    backup_portfolio,
    load_portfolio,
    restore_backup,
    save_portfolio,
)
from core.search import CompanySearchEngine, ListedCompany
from core.settings import Settings, get_settings
from core.watchlist import (
    WatchlistEntry,
    add_to_watchlist,
    is_in_watchlist,
    load_watchlist,
    remove_from_watchlist,
)


@dataclass(slots=True)
class MarketSnapshot:
    """Complete market snapshot for dashboard view."""
    overview: list[MarketIndex]
    gainers: list[MarketMover]
    losers: list[MarketMover]
    global_indices: list[MarketIndex]
    commodities: list[Commodity]
    currencies: list[CurrencyRate]


@dataclass(slots=True)
class StockDeepDive:
    """Complete stock research data."""
    stock: StockInfo
    historical_prices: list[HistoricalPrice]
    quarterly_results: list[QuarterlyResult]
    shareholding_pattern: ShareholdingPattern | None
    dividend_history: list
    fundamental_analysis: FundamentalAnalysis
    peer_comparison: Any | None = None


class StockSenseService:
    """UI-agnostic application service facade.

    All methods are synchronous and blocking. The UI layer should
    run network/AI operations in background threads (QThreadPool workers).
    """

    def __init__(self, settings: Settings | None = None):
        """Initialize service with settings.

        Args:
            settings: Optional Settings instance. If None, uses global settings.
        """
        self._settings = settings or get_settings()
        self._search_engine: CompanySearchEngine | None = None
        self._cache: UnifiedCache = get_cache(self._settings)
        self._rate_limiter = TokenBucketRateLimiter(
            rpm_limit=self._settings.ai_rate_limit_rpm,
            capacity=self._settings.ai_rate_limit_rpm,
        )

    def _get_search_engine(self) -> CompanySearchEngine:
        """Lazy-load the company search engine."""
        if self._search_engine is None:
            self._search_engine = CompanySearchEngine.load_from_csv()
        return self._search_engine

    # ============================================================
    # Company Search
    # ============================================================
    def search_companies(
        self,
        query: str,
        exchange: str | None = None,
    ) -> list[ListedCompany]:
        """Search the local company database.

        Args:
            query: Search query string.
            exchange: Optional exchange filter ("NSE" or "BSE").

        Returns:
            List of matching ListedCompany objects.
        """
        engine = self._get_search_engine()
        return engine.search(query, exchange)

    # ============================================================
    # Stock Data
    # ============================================================
    def get_stock_overview(self, ticker: str) -> StockInfo:
        """Fetch basic stock overview.

        Args:
            ticker: Stock ticker symbol (e.g., "RELIANCE.NS").

        Returns:
            StockInfo with current price and basic metrics.
        """
        return fetch_stock_info(ticker)

    def get_stock_deep_dive(
        self,
        ticker: str,
        include_peers: bool = False,
        peer_tickers: list[str] | None = None,
    ) -> StockDeepDive:
        """Fetch comprehensive stock research data.

        Args:
            ticker: Stock ticker symbol.
            include_peers: Whether to include peer comparison.
            peer_tickers: Optional list of peer tickers for comparison.

        Returns:
            StockDeepDive with all research data.
        """
        stock = fetch_stock_info(ticker)

        # Fetch all data in parallel would be ideal, but we do sequential for now
        historical_prices = fetch_historical_prices(ticker, period="1y")
        quarterly_results = fetch_quarterly_results(ticker)
        shareholding_pattern = fetch_shareholding_pattern(ticker)
        dividend_history = fetch_dividend_history(ticker)

        fundamental_analysis = analyze_stock_fundamentals(stock, include_peers=include_peers)

        peer_comparison = None
        if include_peers and peer_tickers:
            peer_comparison = compare_with_peers(stock, peer_tickers)

        return StockDeepDive(
            stock=stock,
            historical_prices=historical_prices,
            quarterly_results=quarterly_results,
            shareholding_pattern=shareholding_pattern,
            dividend_history=dividend_history,
            fundamental_analysis=fundamental_analysis,
            peer_comparison=peer_comparison,
        )

    def get_technical_analysis(
        self,
        ticker: str,
        exchange: str = "NSE",
        period: str = "1y",
        include_multi_timeframe: bool = True,
    ) -> TechnicalAnalysisReport:
        """Fetch technical analysis for a stock.

        Args:
            ticker: Stock ticker symbol.
            exchange: Exchange (NSE/BSE).
            period: Primary timeframe period ("1mo", "3mo", "6mo", "1y", "2y", "5y").
            include_multi_timeframe: Whether to include multi-timeframe analysis.

        Returns:
            TechnicalAnalysisReport with indicators, trend, momentum, and levels.
        """
        # Check cache first
        cache_key = f"technicals:{ticker}:{period}"
        if self._settings.cache_enabled:
            cached = self._cache.get(cache_key)
            if cached is not None:
                # Reconstruct from dict
                return TechnicalAnalysisReport.from_dict(cached)

        # Fetch historical prices for primary timeframe
        primary_history = fetch_historical_prices(ticker, period=period)
        primary = analyze_technicals(primary_history, period.upper())

        multi_timeframe = None
        if include_multi_timeframe:
            # Define timeframes to analyze
            timeframe_periods = {
                "Short-Term (1M)": "1mo",
                "Medium-Term (6M)": "6mo",
                "Long-Term (1Y)": "1y",
                "Long-Term (2Y)": "2y",
            }
            histories = {}
            for label, tf_period in timeframe_periods.items():
                if tf_period == period:
                    histories[label] = primary_history
                else:
                    histories[label] = fetch_historical_prices(ticker, period=tf_period)
            multi_timeframe = analyze_multi_timeframe(histories)

        # Build overall explanation
        explanation_parts = []
        if primary.trend_regime:
            explanation_parts.append(f"Primary ({period.upper()}): {primary.trend_regime.value}")
        if primary.momentum_state:
            explanation_parts.append(f"Momentum: {primary.momentum_state.value}")
        if multi_timeframe:
            trends = []
            for label, summary in multi_timeframe.items():
                if summary.trend_regime:
                    trends.append(f"{label}: {summary.trend_regime.value}")
            if trends:
                explanation_parts.append("Multi-timeframe trends: " + "; ".join(trends))

        report = TechnicalAnalysisReport(
            ticker=ticker,
            timeframe_label=period.upper(),
            primary=primary,
            multi_timeframe=multi_timeframe,
            overall_explanation=" | ".join(explanation_parts),
        )

        # Cache the result
        if self._settings.cache_enabled:
            self._cache.set(cache_key, report.to_dict())

        return report

    # ============================================================
    # Market Data
    # ============================================================
    def get_market_snapshot(self) -> MarketSnapshot:
        """Fetch complete market snapshot for dashboard.

        Returns:
            MarketSnapshot with overview, movers, global indices, commodities, currencies.
        """
        overview = fetch_market_overview()
        gainers, losers = fetch_market_movers()
        global_indices = fetch_global_indices()
        commodities = fetch_commodities()
        currencies = fetch_currency_rates()

        return MarketSnapshot(
            overview=overview,
            gainers=gainers,
            losers=losers,
            global_indices=global_indices,
            commodities=commodities,
            currencies=currencies,
        )

    # ============================================================
    # Watchlist
    # ============================================================
    def get_watchlist(self) -> list[WatchlistEntry]:
        """Load the current watchlist.

        Returns:
            List of WatchlistEntry objects.
        """
        return load_watchlist()

    def toggle_watchlist(self, stock: StockInfo) -> bool:
        """Toggle a stock in the watchlist.

        Args:
            stock: StockInfo to add/remove.

        Returns:
            True if added, False if removed.
        """
        entry = WatchlistEntry(
            name=stock.company_name,
            ticker=stock.ticker,
            exchange=stock.exchange,
        )

        if is_in_watchlist(entry):
            remove_from_watchlist(entry)
            return False  # Removed
        else:
            add_to_watchlist(entry)
            return True  # Added

    # ============================================================
    # Portfolio
    # ============================================================
    def get_portfolio(self) -> Portfolio | None:
        """Load the current portfolio.

        Returns:
            Portfolio object or None if not found.
        """
        try:
            return load_portfolio()
        except FileNotFoundError:
            return None

    def record_transaction(
        self,
        ticker: str,
        exchange: str,
        company_name: str,
        transaction_type: str,
        quantity: float,
        price_per_share: float,
        fees: float = 0.0,
        taxes: float = 0.0,
        date: datetime | None = None,
        notes: str = "",
    ) -> Portfolio:
        """Record a new transaction and save portfolio.

        Args:
            ticker: Stock ticker.
            exchange: Exchange (NSE/BSE).
            company_name: Company name.
            quantity: Number of shares.
            price_per_share: Price per share.
            fees: Transaction fees.
            taxes: Transaction taxes.
            date: Transaction date.
            notes: Optional notes.
            transaction_type: BUY or SELL.

        Returns:
            Updated Portfolio object.
        """
        portfolio = self.get_portfolio()
        if portfolio is None:
            portfolio = Portfolio.create("Default", self._settings.portfolio_currency)

        from datetime import date as date_type, datetime, timezone
        tx_date = date or datetime.now(timezone.utc)
        if type(tx_date) is date_type:
            tx_date = datetime(tx_date.year, tx_date.month, tx_date.day, tzinfo=timezone.utc)
        elif tx_date.tzinfo is None:
            tx_date = tx_date.replace(tzinfo=timezone.utc)

        transaction = Transaction(
            id=str(uuid.uuid4())[:8],
            ticker=ticker,
            exchange=exchange,
            transaction_type=transaction_type,
            quantity=quantity,
            price_per_share=price_per_share,
            fees=fees,
            taxes=taxes,
            date=tx_date,
            notes=notes,
        )

        portfolio = portfolio.add_transaction(transaction, company_name)
        save_portfolio(portfolio)
        return portfolio

    def refresh_portfolio_prices(self) -> tuple[int, int]:
        """Refresh current prices for all active holdings.

        Returns:
            Tuple of (updated_count, failed_count).
        """
        portfolio = self.get_portfolio()
        if portfolio is None:
            return (0, 0)

        active_holdings = portfolio.active_holdings
        if not active_holdings:
            return (0, 0)

        updated = 0
        failed = 0

        for holding in active_holdings:
            try:
                stock = fetch_stock_info(holding.ticker)
                portfolio = portfolio.update_holding_price(holding.ticker, holding.exchange, stock.current_price)
                updated += 1
            except Exception:
                failed += 1

        if updated:
            save_portfolio(portfolio)

        return (updated, failed)

    def backup_portfolio(self) -> Path:
        """Create a backup of the current portfolio.

        Returns:
            Path to the backup file.
        """
        return backup_portfolio()

    def restore_portfolio(self, backup_path: Path) -> Portfolio:
        """Restore portfolio from a backup file.

        Args:
            backup_path: Path to backup file.

        Returns:
            Restored Portfolio object.
        """
        portfolio = restore_backup(backup_path)
        return portfolio

    # ============================================================
    # News
    # ============================================================
    def get_stock_news(
        self,
        stock_name: str,
        ticker: str | None = None,
        count: int = 10,
        enhanced: bool = True,
        min_relevance: float = 0.1,
    ) -> list[NewsArticle] | list[EnhancedNewsArticle]:
        """Fetch news for a stock.

        Args:
            stock_name: Company name for search.
            ticker: Optional ticker for relevance filtering.
            count: Number of articles to fetch.
            enhanced: Whether to use enhanced news intelligence.
            min_relevance: Minimum relevance score (enhanced only).

        Returns:
            List of NewsArticle or EnhancedNewsArticle objects.
        """
        if enhanced:
            return fetch_enhanced_stock_news(
                stock_name,
                count,
                ticker,
                min_relevance=min_relevance,
            )
        else:
            return fetch_stock_news(stock_name, count, ticker)

    # ============================================================
    # AI Summaries
    # ============================================================
    def generate_ai_stock_summary(
        self,
        stock: StockInfo,
        articles: list[NewsArticle] | None = None,
    ) -> StockSummary | None:
        """Generate AI research summary for a stock.

        Args:
            stock: StockInfo to summarize.
            articles: Optional news articles for context.

        Returns:
            StockSummary or None if AI unavailable/error.
        """
        if not is_ai_available():
            return None

        try:
            return generate_stock_summary(stock, articles or [])
        except AIError:
            return None
        except Exception:
            return None

    def generate_ai_news_summary(
        self,
        stock_name: str,
        articles: list[NewsArticle],
    ) -> NewsSummary | None:
        """Generate AI news summary for a stock.

        Args:
            stock_name: Company name.
            articles: News articles to summarize.

        Returns:
            NewsSummary or None if AI unavailable/error.
        """
        if not is_ai_available():
            return None

        if not articles:
            return None

        try:
            return generate_news_summary(articles, stock_name)
        except AIError:
            return None
        except Exception:
            return None

    def is_ai_configured(self) -> bool:
        """Check if AI is enabled and configured with API key."""
        return self._settings.is_ai_configured

    # ============================================================
    # Cache Management
    # ============================================================
    def invalidate_cache(self, category: str | None = None) -> None:
        """Invalidate cache entries.

        Args:
            category: Optional category to invalidate. If None, clears all.
        """
        invalidate_cache(category)

    def get_cache_stats(self) -> dict[str, Any]:
        """Get cache statistics.

        Returns:
            Dictionary with memory and disk cache stats.
        """
        return self._cache.get_stats()

    # ============================================================
    # Rate Limiter Access
    # ============================================================
    @property
    def rate_limiter(self) -> TokenBucketRateLimiter:
        """Get the AI rate limiter."""
        return self._rate_limiter

    @property
    def settings(self) -> Settings:
        """Get the current settings."""
        return self._settings
