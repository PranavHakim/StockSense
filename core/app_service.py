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
    CorrelationMatrix,
    VaRResult,
    SectorExposure,
    HoldingRisk,
    PortfolioRisk,
    calculate_correlation_matrix,
    calculate_var_historical,
    calculate_beta,
    analyze_portfolio_risk,
)
from api.fundamentals import (
    MultiYearFundamentals,
    extract_multi_year_fundamentals,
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
from api.backtester import (
    StrategyType,
    BacktestResult,
    run_backtest,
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
from core.alerts import (
    Alert,
    AlertType,
    AlertCondition,
    AlertStatus,
    load_alerts,
    save_alerts,
    add_alert,
    remove_alert,
    remove_alert_by_id,
    get_alert_by_id,
    update_alert,
    check_all_alerts,
)
from core.screener_storage import (
    ScreenerCriteria,
    load_screener_presets,
    save_screener_presets,
    add_screener_preset,
    remove_screener_preset,
    get_screener_preset,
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
        from api.rate_limiter import RateLimitConfig
        rpm = getattr(self._settings, "ai_rate_limit_rpm", 30)
        self._rate_limiter = TokenBucketRateLimiter(
            RateLimitConfig(requests_per_minute=rpm)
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
    # Alerts
    # ============================================================
    def get_alerts(self) -> list[Alert]:
        """Load all alerts.

        Returns:
            List of Alert objects.
        """
        return load_alerts()

    def add_alert(self, alert: Alert) -> Alert:
        """Add a new alert.

        Args:
            alert: Alert object to add.

        Returns:
            The added Alert object.
        """
        return add_alert(alert)

    def remove_alert(self, alert: Alert) -> bool:
        """Remove an alert by object.

        Args:
            alert: Alert object to remove.

        Returns:
            True if removed, False if not found.
        """
        return remove_alert(alert)

    def remove_alert_by_id(self, alert_id: str) -> bool:
        """Remove an alert by ID.

        Args:
            alert_id: Alert ID to remove.

        Returns:
            True if removed, False if not found.
        """
        return remove_alert_by_id(alert_id)

    def get_alert_by_id(self, alert_id: str) -> Alert | None:
        """Get an alert by ID.

        Args:
            alert_id: Alert ID to find.

        Returns:
            Alert object or None if not found.
        """
        return get_alert_by_id(alert_id)

    def update_alert(self, alert: Alert) -> Alert | None:
        """Update an existing alert.

        Args:
            alert: Alert object with updated fields.

        Returns:
            Updated Alert object or None if not found.
        """
        return update_alert(alert)

    def check_alerts(self, notify: bool = True) -> list[Alert]:
        """Check all active alerts against current market data and send desktop alerts."""
        triggered = check_all_alerts()
        if notify and triggered:
            from core.notifier import send_price_alert
            for alert in triggered:
                try:
                    direction = getattr(getattr(alert, "condition", None), "value", "above")
                    send_price_alert(
                        alert.ticker,
                        getattr(alert, "triggered_price", None) or alert.target_value,
                        alert.target_value,
                        str(direction),
                    )
                except Exception:
                    pass
        return triggered

    def compare_tickers(self, tickers: list[str], period: str = "1y", preloaded_data: dict | None = None):
        """Compare 2 to 6 tickers side-by-side across returns, risk, and fundamentals."""
        from api.comparator import compare_tickers as _compare_tickers
        return _compare_tickers(tickers=tickers, period=period, preloaded_data=preloaded_data)

    def get_database(self):
        """Return the initialized SQLite Database instance."""
        from core.database import get_database
        return get_database()

    def create_price_alert(
        self,
        ticker: str,
        exchange: str,
        company_name: str,
        target_price: float,
        condition: AlertCondition,
    ) -> Alert:
        """Create a price alert.

        Args:
            ticker: Stock ticker.
            exchange: Stock exchange.
            company_name: Company name.
            target_price: Target price level.
            condition: Alert condition (ABOVE/BELOW).

        Returns:
            Created Alert object.
        """
        alert = Alert.create_price_alert(
            ticker=ticker,
            exchange=exchange,
            company_name=company_name,
            target_price=target_price,
            condition=condition,
        )
        return self.add_alert(alert)

    def create_percent_change_alert(
        self,
        ticker: str,
        exchange: str,
        company_name: str,
        threshold_pct: float,
        condition: AlertCondition,
        period: str = "1d",
    ) -> Alert:
        """Create a percent change alert.

        Args:
            ticker: Stock ticker.
            exchange: Stock exchange.
            company_name: Company name.
            threshold_pct: Percentage threshold.
            condition: Alert condition (ABOVE/BELOW).
            period: Time period (1d, 1w, 1m, etc.).

        Returns:
            Created Alert object.
        """
        alert = Alert.create_percent_change_alert(
            ticker=ticker,
            exchange=exchange,
            company_name=company_name,
            threshold_pct=threshold_pct,
            condition=condition,
            period=period,
        )
        return self.add_alert(alert)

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
        date: Any | None = None,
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

    # ============================================================
    # Portfolio Risk Analytics
    # ============================================================
    def get_portfolio_risk(
        self,
        period_days: int = 252,
        confidence_level: float = 0.95,
    ) -> PortfolioRisk:
        """Perform complete portfolio risk analysis.

        Args:
            period_days: Lookback period for calculations.
            confidence_level: VaR confidence level (e.g., 0.95 for 95%).

        Returns:
            PortfolioRisk object with complete risk metrics.
        """
        portfolio = self.get_portfolio()
        if portfolio is None:
            from api.analytics import CorrelationMatrix, VaRResult, SectorExposure
            return PortfolioRisk(
                portfolio_value=0.0,
                holdings_risk=[],
                correlation_matrix=CorrelationMatrix(tickers=[], matrix=[], period_days=period_days),
                var_result=VaRResult(confidence_level=confidence_level, var_absolute=0, var_percentage=0, method="historical", period_days=period_days, portfolio_value=0),
                sector_exposure=SectorExposure(sector_allocations={}, sector_values={}, total_value=0, concentration_risk=0, top_sector="", top_sector_pct=0),
                portfolio_beta=None,
                portfolio_volatility=0.0,
                sharpe_ratio=None,
                sortino_ratio=None,
                max_drawdown=None,
            )
        return analyze_portfolio_risk(portfolio, period_days, confidence_level)

    def get_correlation_matrix(
        self,
        period_days: int = 252,
    ) -> CorrelationMatrix:
        """Calculate correlation matrix for portfolio holdings.

        Args:
            period_days: Lookback period for calculations.

        Returns:
            CorrelationMatrix object.
        """
        portfolio = self.get_portfolio()
        if portfolio is None:
            from core.portfolio import Holding
            from api.analytics import CorrelationMatrix
            return CorrelationMatrix(tickers=[], matrix=[], period_days=period_days)
        
        from core.portfolio import Holding, HoldingStatus
        active_holdings = [h for h in portfolio.holdings if h.status != HoldingStatus.CLOSED and h.current_value and h.current_value > 0]
        return calculate_correlation_matrix(active_holdings, period_days)

    def get_sector_exposure(self) -> SectorExposure:
        """Calculate sector exposure and concentration risk.

        Returns:
            SectorExposure object.
        """
        portfolio = self.get_portfolio()
        if portfolio is None:
            from api.analytics import SectorExposure
            return SectorExposure(sector_allocations={}, sector_values={}, total_value=0, concentration_risk=0, top_sector="", top_sector_pct=0)
        
        from core.portfolio import Holding, HoldingStatus
        active_holdings = [h for h in portfolio.holdings if h.status != HoldingStatus.CLOSED and h.current_value and h.current_value > 0]
        from api.analytics import calculate_sector_exposure
        return calculate_sector_exposure(active_holdings)

    def get_holding_beta(
        self,
        ticker: str,
        period_days: int = 252,
    ) -> float | None:
        """Calculate beta for a specific holding vs market.

        Args:
            ticker: Stock ticker.
            period_days: Lookback period.

        Returns:
            Beta value or None if unavailable.
        """
        from api.stock import fetch_historical_prices
        from api.analytics import calculate_beta, _calculate_returns
        
        # Map period days to yfinance period
        if period_days <= 30:
            period = "1mo"
        elif period_days <= 90:
            period = "3mo"
        elif period_days <= 180:
            period = "6mo"
        elif period_days <= 365:
            period = "1y"
        elif period_days <= 730:
            period = "2y"
        else:
            period = "5y"
        
        try:
            holding_prices = fetch_historical_prices(ticker, period)
            market_prices = fetch_historical_prices("^NSEI", period)
            
            if not holding_prices or not market_prices:
                return None
            
            holding_closes = [p.close for p in holding_prices if p.close is not None]
            market_closes = [p.close for p in market_prices if p.close is not None]
            
            if len(holding_closes) < 2 or len(market_closes) < 2:
                return None
            
            holding_returns = _calculate_returns(holding_closes)
            market_returns = _calculate_returns(market_closes)
            
            return calculate_beta(holding_returns, market_returns)
        except Exception:
            return None


    # ============================================================
    # Stock Screener
    # ============================================================
    def run_screener(
        self,
        criteria: ScreenerCriteria,
        candidate_symbols: list[str] | None = None,
    ) -> list:
        """Run the multi-stock screener with given criteria.

        Args:
            criteria: ScreenerCriteria with filter parameters.
            candidate_symbols: Optional list of tickers to screen.
                               If None, uses built-in universe for the exchange.

        Returns:
            List of ScreenerResult objects matching the criteria.
        """
        from api.screener import run_stock_screener
        return run_stock_screener(criteria, self, candidate_symbols)

    def get_screener_presets(self) -> list[ScreenerCriteria]:
        """Get all saved screener presets (built-in + custom).

        Returns:
            List of ScreenerCriteria objects including built-in presets.
        """
        from api.screener import get_builtin_presets
        builtin = get_builtin_presets()
        custom = load_screener_presets()
        return builtin + custom

    def save_screener_preset(self, criteria: ScreenerCriteria) -> bool:
        """Save a custom screener preset.

        Args:
            criteria: ScreenerCriteria to save.

        Returns:
            True on success, False on failure.
        """
        return add_screener_preset(criteria)

    def delete_screener_preset(self, name: str) -> bool:
        """Delete a custom screener preset by name.

        Args:
            name: Name of the preset to delete.

        Returns:
            True if deleted, False if not found or built-in preset.
        """
        # Don't allow deletion of built-in presets
        from api.screener import get_builtin_presets
        builtin_names = {p.name for p in get_builtin_presets()}
        if name in builtin_names:
            return False
        return remove_screener_preset(name)

    # ============================================================
    # Multi-Year Fundamentals
    # ============================================================
    def get_fundamental_report(self, ticker: str) -> MultiYearFundamentals:
        """Fetch multi-year fundamental report for a stock.

        Args:
            ticker: Stock ticker symbol.

        Returns:
            MultiYearFundamentals with up to 4 years of data and computed ratios.
        """
        # Check cache first
        cache_key = f"fundamentals:{ticker}"
        if self._settings.cache_enabled:
            cached = self._cache.get(cache_key)
            if cached is not None:
                # Reconstruct from dict
                return MultiYearFundamentals(**cached)

        # Fetch and compute
        report = extract_multi_year_fundamentals(ticker)

        # Cache the result
        if self._settings.cache_enabled:
            # Convert to dict for caching
            cache_data = {
                "ticker": report.ticker,
                "periods": [
                    {
                        "fiscal_year": p.fiscal_year,
                        "revenue": p.revenue,
                        "operating_income": p.operating_income,
                        "net_income": p.net_income,
                        "eps": p.eps,
                        "total_assets": p.total_assets,
                        "current_assets": p.current_assets,
                        "current_liabilities": p.current_liabilities,
                        "total_debt": p.total_debt,
                        "stockholders_equity": p.stockholders_equity,
                        "operating_cash_flow": p.operating_cash_flow,
                        "capex": p.capex,
                        "free_cash_flow": p.free_cash_flow,
                        "dividends_paid": p.dividends_paid,
                    }
                    for p in report.periods
                ],
                "revenue_cagr_3y": report.revenue_cagr_3y,
                "net_income_cagr_3y": report.net_income_cagr_3y,
                "operating_profit_cagr_3y": report.operating_profit_cagr_3y,
                "eps_yoy_growth": report.eps_yoy_growth,
                "gross_margin": report.gross_margin,
                "operating_margin": report.operating_margin,
                "net_margin": report.net_margin,
                "roe": report.roe,
                "roce": report.roce,
                "latest_fcf": report.latest_fcf,
                "fcf_margin": report.fcf_margin,
                "cash_conversion_ratio": report.cash_conversion_ratio,
                "debt_to_equity": report.debt_to_equity,
                "interest_coverage": report.interest_coverage,
                "current_ratio": report.current_ratio,
                "net_debt_to_ebitda": report.net_debt_to_ebitda,
                "dividend_payout_ratio": report.dividend_payout_ratio,
                "consecutive_dividend_years": report.consecutive_dividend_years,
                "red_flags": report.red_flags,
                "strengths": report.strengths,
            }
            self._cache.set(cache_key, cache_data)

        return report

    # ============================================================
    # Strategy Backtester
    # ============================================================
    def run_strategy_backtest(
        self,
        ticker: str,
        strategy: StrategyType,
        period: str = "2y",
        initial_capital: float = 100000.0,
        commission_pct: float = 0.001,
        params: dict | None = None,
    ) -> BacktestResult:
        """Run a historical strategy backtest.

        Args:
            ticker: Stock ticker symbol (e.g., "RELIANCE.NS").
            strategy: StrategyType enum value.
            period: yfinance period string (e.g., "1y", "2y", "5y").
            initial_capital: Starting capital in currency units.
            commission_pct: Commission percentage per trade.
            params: Strategy-specific parameters (overrides defaults).

        Returns:
            BacktestResult with all metrics, trades, and equity curve.
        """
        return run_backtest(
            ticker=ticker,
            strategy=strategy,
            period=period,
            initial_capital=initial_capital,
            commission_pct=commission_pct,
            params=params,
        )


_default_service: StockSenseService | None = None


def get_service() -> StockSenseService:
    """Return a shared singleton StockSenseService instance."""
    global _default_service
    if _default_service is None:
        _default_service = StockSenseService()
    return _default_service