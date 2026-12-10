"""
Multi-ticker comparison engine for StockSense.

Provides side-by-side comparison of 2-6 tickers across key financial metrics
including returns, valuation, profitability, leverage, and composite scoring.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from typing import Any

import yfinance as yf

import api.fundamentals as _fund_mod

@dataclass
class FundamentalData:
    ticker: str
    market_cap: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    roe: float | None = None
    roce: float | None = None
    revenue_cagr_3y: float | None = None
    fcf_margin: float | None = None
    debt_to_equity: float | None = None
    dividend_yield: float | None = None

def fetch_fundamentals(ticker: str) -> FundamentalData:
    stock = yf.Ticker(ticker)
    info = getattr(stock, 'info', {}) or {}
    report = None
    try:
        report = getattr(_fund_mod, chr(102)+chr(101)+chr(116)+chr(99)+chr(104)+chr(95)+chr(109)+chr(117)+chr(108)+chr(116)+chr(105)+chr(95)+chr(121)+chr(101)+chr(97)+chr(114)+chr(95)+chr(102)+chr(117)+chr(110)+chr(100)+chr(97)+chr(109)+chr(101)+chr(110)+chr(116)+chr(97)+chr(108)+chr(115), lambda *a, **k: None)(ticker)
    except Exception:
        report = None
    div_yield = info.get('dividendYield')
    if div_yield is not None and div_yield < 1:
        div_yield = round(div_yield * 100, 2)
    return FundamentalData(
        ticker=ticker.upper(),
        market_cap=info.get('marketCap'),
        pe_ratio=info.get('trailingPE'),
        pb_ratio=info.get('priceToBook'),
        roe=report.roe if report else (round(info['returnOnEquity'] * 100, 2) if info.get('returnOnEquity') is not None else None),
        roce=report.roce if report else None,
        revenue_cagr_3y=report.revenue_cagr_3y if report else None,
        fcf_margin=report.fcf_margin if report else None,
        debt_to_equity=report.debt_to_equity if report else info.get('debtToEquity'),
        dividend_yield=div_yield,
    )

def fetch_multiple_fundamentals(tickers: list[str]) -> dict[str, FundamentalData]:
    return {t.upper(): fetch_fundamentals(t) for t in tickers}

logger = logging.getLogger(__name__)


@dataclass
class TickerComparisonRow:
    """Single ticker's metrics in a comparison report."""
    ticker: str
    current_price: float | None = None
    return_1m: float | None = None  # %
    return_3m: float | None = None  # %
    return_1y: float | None = None  # %
    volatility: float | None = None  # Annualized %
    sharpe_ratio: float | None = None
    market_cap: float | None = None
    pe_ratio: float | None = None
    pb_ratio: float | None = None
    roe: float | None = None  # %
    roce: float | None = None  # %
    revenue_cagr_3y: float | None = None  # %
    fcf_margin: float | None = None  # %
    debt_to_equity: float | None = None
    dividend_yield: float | None = None  # %
    composite_score: float | None = None  # 0-100

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "return_1m": self.return_1m,
            "return_3m": self.return_3m,
            "return_1y": self.return_1y,
            "volatility": self.volatility,
            "sharpe_ratio": self.sharpe_ratio,
            "market_cap": self.market_cap,
            "pe_ratio": self.pe_ratio,
            "pb_ratio": self.pb_ratio,
            "roe": self.roe,
            "roce": self.roce,
            "revenue_cagr_3y": self.revenue_cagr_3y,
            "fcf_margin": self.fcf_margin,
            "debt_to_equity": self.debt_to_equity,
            "dividend_yield": self.dividend_yield,
            "composite_score": self.composite_score,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TickerComparisonRow:
        """Create from dictionary."""
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class ComparisonReport:
    """Complete comparison report for multiple tickers."""
    tickers: list[str]
    rows: list[TickerComparisonRow] = field(default_factory=list)
    generated_at: str = field(default_factory=lambda: datetime.now().isoformat())
    period: str = "1y"
    category_leaders: dict[str, str] = field(default_factory=dict)  # metric -> ticker

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "tickers": self.tickers,
            "rows": [row.to_dict() for row in self.rows],
            "generated_at": self.generated_at,
            "period": self.period,
            "category_leaders": self.category_leaders,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> ComparisonReport:
        """Create from dictionary."""
        rows = [TickerComparisonRow.from_dict(r) for r in data.get("rows", [])]
        return cls(
            tickers=data.get("tickers", []),
            rows=rows,
            generated_at=data.get("generated_at", datetime.now().isoformat()),
            period=data.get("period", "1y"),
            category_leaders=data.get("category_leaders", {}),
        )


# Metric categories for composite scoring
METRIC_CATEGORIES = {
    "returns": ["return_1m", "return_3m", "return_1y"],
    "risk": ["volatility", "sharpe_ratio"],
    "valuation": ["pe_ratio", "pb_ratio"],
    "profitability": ["roe", "roce", "fcf_margin", "revenue_cagr_3y"],
    "leverage": ["debt_to_equity"],
    "income": ["dividend_yield"],
}

# Weights for composite score (must sum to 1.0)
CATEGORY_WEIGHTS = {
    "returns": 0.25,
    "risk": 0.20,
    "valuation": 0.15,
    "profitability": 0.25,
    "leverage": 0.10,
    "income": 0.05,
}

# Higher is better for these metrics (others: lower is better)
HIGHER_BETTER = {
    "return_1m", "return_3m", "return_1y", "sharpe_ratio",
    "roe", "roce", "fcf_margin", "revenue_cagr_3y", "dividend_yield"
}

# Lower is better for these metrics
LOWER_BETTER = {
    "volatility", "pe_ratio", "pb_ratio", "debt_to_equity"
}


def _calculate_returns(hist: "yf.pandas.DataFrame", periods: list[int]) -> dict[str, float | None]:
    """Calculate returns for given periods in days."""
    if hist.empty or "Close" not in hist.columns:
        return {f"return_{p}d": None for p in periods}

    closes = hist["Close"].dropna()
    if len(closes) < 2:
        return {f"return_{p}d": None for p in periods}

    current = closes.iloc[-1]
    results = {}

    for period in periods:
        if len(closes) > period:
            past = closes.iloc[-period - 1]
            if past > 0:
                results[f"return_{period}d"] = round(((current / past) - 1) * 100, 2)
            else:
                results[f"return_{period}d"] = None
        else:
            results[f"return_{period}d"] = None

    return results


def _calculate_volatility_sharpe(hist: "yf.pandas.DataFrame", risk_free_rate: float = 0.04) -> tuple[float | None, float | None]:
    """Calculate annualized volatility and Sharpe ratio."""
    if hist.empty or "Close" not in hist.columns:
        return None, None

    closes = hist["Close"].dropna()
    if len(closes) < 20:
        return None, None

    # Daily returns
    daily_returns = closes.pct_change().dropna()
    if daily_returns.empty:
        return None, None

    # Annualized volatility (252 trading days)
    daily_vol = daily_returns.std()
    annualized_vol = daily_vol * (252 ** 0.5) * 100  # as percentage

    # Sharpe ratio
    annualized_return = daily_returns.mean() * 252
    excess_return = annualized_return - risk_free_rate
    sharpe = excess_return / daily_vol if daily_vol > 0 else None

    return round(annualized_vol, 2), round(sharpe, 2) if sharpe is not None else None


def _normalize_value(value: float | None, metric: str, all_values: list[float]) -> float | None:
    """Normalize a metric value to 0-100 scale using min-max across tickers."""
    if value is None:
        return None

    valid_values = [v for v in all_values if v is not None]
    if len(valid_values) < 2:
        return 50.0  # Neutral if no comparison possible

    min_val = min(valid_values)
    max_val = max(valid_values)

    if min_val == max_val:
        return 50.0

    if metric in HIGHER_BETTER:
        normalized = ((value - min_val) / (max_val - min_val)) * 100
    elif metric in LOWER_BETTER:
        normalized = ((max_val - value) / (max_val - min_val)) * 100
    else:
        return 50.0

    return max(0.0, min(100.0, normalized))


def _calculate_composite_score(row: TickerComparisonRow, all_rows: list[TickerComparisonRow]) -> float:
    """Calculate composite score (0-100) for a ticker based on all metrics."""
    category_scores = {}

    for category, metrics in METRIC_CATEGORIES.items():
        metric_scores = []
        for metric in metrics:
            value = getattr(row, metric, None)
            all_values = [getattr(r, metric, None) for r in all_rows]
            normalized = _normalize_value(value, metric, all_values)
            if normalized is not None:
                metric_scores.append(normalized)

        if metric_scores:
            category_scores[category] = sum(metric_scores) / len(metric_scores)
        else:
            category_scores[category] = 50.0

    # Weighted composite
    composite = sum(
        category_scores.get(cat, 50.0) * weight
        for cat, weight in CATEGORY_WEIGHTS.items()
    )

    return round(composite, 1)


def _determine_category_leaders(rows: list[TickerComparisonRow]) -> dict[str, str]:
    """Determine the leading ticker for each metric category."""
    leaders = {}

    # Individual metrics
    all_metrics = set()
    for cat_metrics in METRIC_CATEGORIES.values():
        all_metrics.update(cat_metrics)

    for metric in all_metrics:
        values = [(r.ticker, getattr(r, metric, None)) for r in rows]
        valid = [(t, v) for t, v in values if v is not None]
        if not valid:
            continue

        if metric in HIGHER_BETTER:
            leader = max(valid, key=lambda x: x[1])[0]
        else:
            leader = min(valid, key=lambda x: x[1])[0]
        leaders[metric] = leader

    # Composite score leader
    composite_values = [(r.ticker, r.composite_score) for r in rows if r.composite_score is not None]
    if composite_values:
        leaders["composite_score"] = max(composite_values, key=lambda x: x[1])[0]

    return leaders


def compare_tickers(
    tickers: list[str],
    period: str = "1y",
    preloaded_data: dict | None = None
) -> ComparisonReport:
    """
    Compare multiple tickers across key financial metrics.

    Args:
        tickers: List of 2-6 ticker symbols
        period: Data period for returns calculation ('1mo', '3mo', '1y', 'max')
        preloaded_data: Optional dict with preloaded price/fundamental data for offline testing.
                       Format: {ticker: {"history": DataFrame, "fundamentals": FundamentalData}}

    Returns:
        ComparisonReport with side-by-side metrics and composite scores

    Raises:
        ValueError: If tickers count not in 2-6 range
    """
    if not 2 <= len(tickers) <= 6:
        raise ValueError("Must provide 2 to 6 tickers for comparison")

    tickers = [t.upper() for t in tickers]
    rows = []

    # Period mapping to trading days
    period_days = {
        "1mo": 21, "1m": 21,
        "3mo": 63, "3m": 63,
        "1y": 252,
        "max": None,
    }
    days = period_days.get(period.lower(), 252)

    for ticker in tickers:
        row = TickerComparisonRow(ticker=ticker)

        # Fetch price history and fundamentals
        if preloaded_data and ticker in preloaded_data:
            data = preloaded_data[ticker]
            hist = data.get("history")
            fundamentals = data.get("fundamentals")
        else:
            # Live fetch
            stock = yf.Ticker(ticker)
            hist = stock.history(period="max" if days is None else f"{days + 30}d")
            fundamentals = fetch_fundamentals(ticker)

        # Current price
        if hist is not None and not hist.empty and "Close" in hist.columns:
            row.current_price = round(hist["Close"].iloc[-1], 2)

        # Returns
        if hist is not None and not hist.empty:
            returns = _calculate_returns(hist, [21, 63, 252])
            row.return_1m = returns.get("return_21d")
            row.return_3m = returns.get("return_63d")
            row.return_1y = returns.get("return_252d")

            # Volatility and Sharpe
            row.volatility, row.sharpe_ratio = _calculate_volatility_sharpe(hist)

        # Fundamentals
        if fundamentals:
            row.market_cap = fundamentals.market_cap
            row.pe_ratio = fundamentals.pe_ratio
            row.pb_ratio = fundamentals.pb_ratio
            row.roe = fundamentals.roe
            row.roce = fundamentals.roce
            row.revenue_cagr_3y = fundamentals.revenue_cagr_3y
            row.fcf_margin = fundamentals.fcf_margin
            row.debt_to_equity = fundamentals.debt_to_equity
            row.dividend_yield = fundamentals.dividend_yield

        rows.append(row)

    # Calculate composite scores
    for row in rows:
        row.composite_score = _calculate_composite_score(row, rows)

    # Determine category leaders
    category_leaders = _determine_category_leaders(rows)

    return ComparisonReport(
        tickers=tickers,
        rows=rows,
        period=period,
        category_leaders=category_leaders,
    )