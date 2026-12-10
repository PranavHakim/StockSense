"""API module exports for StockSense (lazy-loaded to prevent circular imports)."""

from importlib import import_module

_EXPORTS = {
    # Analytics - Fundamental
    "HealthGrade": "api.analytics",
    "SignalStrength": "api.analytics",
    "FinancialRatios": "api.analytics",
    "ScoreComponent": "api.analytics",
    "StockScore": "api.analytics",
    "PeerComparison": "api.analytics",
    "FundamentalAnalysis": "api.analytics",
    "analyze_stock_fundamentals": "api.analytics",
    "format_fundamental_analysis": "api.analytics",
    "compare_with_peers": "api.analytics",
    # Analytics - Portfolio Risk
    "CorrelationMatrix": "api.analytics",
    "VaRResult": "api.analytics",
    "SectorExposure": "api.analytics",
    "HoldingRisk": "api.analytics",
    "PortfolioRisk": "api.analytics",
    "calculate_correlation_matrix": "api.analytics",
    "calculate_var_historical": "api.analytics",
    "calculate_beta": "api.analytics",
    "calculate_sharpe_ratio": "api.analytics",
    "calculate_sortino_ratio": "api.analytics",
    "calculate_max_drawdown": "api.analytics",
    "calculate_sector_exposure": "api.analytics",
    "analyze_portfolio_risk": "api.analytics",
    # Fundamentals - Multi-Year
    "AnnualFinancialPeriod": "api.fundamentals",
    "MultiYearFundamentals": "api.fundamentals",
    "extract_multi_year_fundamentals": "api.fundamentals",
    "enrich_financial_ratios": "api.fundamentals",
    "get_fundamental_report": "api.fundamentals",
    # Market
    "Commodity": "api.market",
    "CurrencyRate": "api.market",
    "MarketIndex": "api.market",
    "MarketMover": "api.market",
    "fetch_commodities": "api.market",
    "fetch_currency_rates": "api.market",
    "fetch_global_indices": "api.market",
    "fetch_market_movers": "api.market",
    "fetch_market_overview": "api.market",
    # News
    "NewsArticle": "api.news",
    "fetch_stock_news": "api.news",
    # News Intelligence
    "EnhancedNewsArticle": "api.news_intelligence",
    "fetch_enhanced_stock_news": "api.news_intelligence",
    "get_news_summary_stats": "api.news_intelligence",
    # Stock
    "HistoricalPrice": "api.stock",
    "HistoricalPrices": "api.stock",
    "QuarterlyResult": "api.stock",
    "ShareholdingPattern": "api.stock",
    "StockInfo": "api.stock",
    "fetch_dividend_history": "api.stock",
    "fetch_historical_prices": "api.stock",
    "fetch_quarterly_results": "api.stock",
    "fetch_shareholding_pattern": "api.stock",
    "fetch_stock_info": "api.stock",
    # Technicals
    "TimeframeSummary": "api.technicals",
    "TechnicalAnalysisReport": "api.technicals",
    "analyze_technicals": "api.technicals",
    "analyze_multi_timeframe": "api.technicals",
    # Screener
    "ScreenerCriteria": "api.screener",
    "ScreenerResult": "api.screener",
    "run_stock_screener": "api.screener",
    "get_builtin_presets": "api.screener",
    "get_default_universe": "api.screener",
    "format_screener_result": "api.screener",
    # Backtester
    "StrategyType": "api.backtester",
    "BacktestTrade": "api.backtester",
    "EquityPoint": "api.backtester",
    "BacktestResult": "api.backtester",
    "run_backtest": "api.backtester",
}

__all__ = list(_EXPORTS.keys())


def __getattr__(name: str):
    if name in _EXPORTS:
        module = import_module(_EXPORTS[name])
        return getattr(module, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")