"""Advanced Analytics for StockSense v0.4.

Provides financial ratio analysis, stock scoring, peer comparison,
and fundamental health assessment for Indian stocks.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from datetime import datetime
from decimal import Decimal
from enum import Enum
from typing import Any

from api.stock import StockInfo, fetch_stock_info


logger = logging.getLogger(__name__)


class HealthGrade(Enum):
    """Overall fundamental health grade."""
    EXCELLENT = "A+"
    VERY_GOOD = "A"
    GOOD = "B+"
    FAIR = "B"
    BELOW_AVERAGE = "C"
    POOR = "D"
    CRITICAL = "F"


class SignalStrength(Enum):
    """Technical/fundamental signal strength."""
    STRONG_BUY = "STRONG_BUY"
    BUY = "BUY"
    HOLD = "HOLD"
    SELL = "SELL"
    STRONG_SELL = "STRONG_SELL"


@dataclass(slots=True)
class FinancialRatios:
    """Comprehensive financial ratios for a stock."""
    # Valuation
    pe_ratio: float | None = None
    forward_pe: float | None = None
    pb_ratio: float | None = None
    ps_ratio: float | None = None
    ev_ebitda: float | None = None
    ev_revenue: float | None = None
    
    # Profitability
    roe: float | None = None
    roa: float | None = None
    roic: float | None = None
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_margin: float | None = None
    
    # Leverage
    debt_to_equity: float | None = None
    debt_to_ebitda: float | None = None
    interest_coverage: float | None = None
    current_ratio: float | None = None
    quick_ratio: float | None = None
    
    # Efficiency
    asset_turnover: float | None = None
    inventory_turnover: float | None = None
    receivables_turnover: float | None = None
    
    # Growth
    revenue_growth: float | None = None
    earnings_growth: float | None = None
    dividend_growth: float | None = None
    
    # Per share
    book_value_per_share: float | None = None
    earnings_per_share: float | None = None
    free_cash_flow_per_share: float | None = None
    dividend_per_share: float | None = None


@dataclass(slots=True)
class ScoreComponent:
    """Individual score component with weight and rationale."""
    name: str
    score: float  # 0-100
    weight: float
    rationale: str = ""


@dataclass(slots=True)
class StockScore:
    """Composite stock score with breakdown."""
    overall_score: float  # 0-100
    health_grade: HealthGrade
    signal: SignalStrength
    components: list[ScoreComponent] = field(default_factory=list)
    percentile_vs_sector: float | None = None
    percentile_vs_market: float | None = None
    generated_at: datetime = field(default_factory=datetime.now)


@dataclass(slots=True)
class PeerComparison:
    """Peer comparison result."""
    stock: StockInfo
    peers: list[StockInfo]
    metrics: dict[str, dict[str, float]]  # metric -> {stock_ticker: value}
    rankings: dict[str, int]  # metric -> rank (1 = best)
    vs_peer_avg: dict[str, float]  # metric -> % difference vs peer avg
    vs_sector_avg: dict[str, float] | None = None


@dataclass(slots=True)
class FundamentalAnalysis:
    """Complete fundamental analysis result."""
    stock: StockInfo
    ratios: FinancialRatios
    score: StockScore
    peer_comparison: PeerComparison | None = None
    key_strengths: list[str] = field(default_factory=list)
    key_concerns: list[str] = field(default_factory=list)
    red_flags: list[str] = field(default_factory=list)


# Sector benchmarks for Indian market (approximate)
SECTOR_BENCHMARKS = {
    "banking": {
        "pe_ratio": 12.0,
        "pb_ratio": 1.5,
        "roe": 15.0,
        "net_margin": 20.0,
        "debt_to_equity": 5.0,  # Banks have high D/E by nature
    },
    "it": {
        "pe_ratio": 25.0,
        "pb_ratio": 8.0,
        "roe": 25.0,
        "net_margin": 20.0,
        "debt_to_equity": 0.1,
    },
    "pharma": {
        "pe_ratio": 30.0,
        "pb_ratio": 4.0,
        "roe": 18.0,
        "net_margin": 15.0,
        "debt_to_equity": 0.3,
    },
    "auto": {
        "pe_ratio": 20.0,
        "pb_ratio": 2.5,
        "roe": 12.0,
        "net_margin": 8.0,
        "debt_to_equity": 0.5,
    },
    "fmcg": {
        "pe_ratio": 45.0,
        "pb_ratio": 12.0,
        "roe": 35.0,
        "net_margin": 15.0,
        "debt_to_equity": 0.2,
    },
    "energy": {
        "pe_ratio": 10.0,
        "pb_ratio": 1.2,
        "roe": 12.0,
        "net_margin": 8.0,
        "debt_to_equity": 0.5,
    },
    "metals": {
        "pe_ratio": 12.0,
        "pb_ratio": 1.5,
        "roe": 15.0,
        "net_margin": 10.0,
        "debt_to_equity": 0.8,
    },
    "cement": {
        "pe_ratio": 22.0,
        "pb_ratio": 2.5,
        "roe": 14.0,
        "net_margin": 12.0,
        "debt_to_equity": 0.4,
    },
    "telecom": {
        "pe_ratio": 15.0,
        "pb_ratio": 2.0,
        "roe": 8.0,
        "net_margin": 5.0,
        "debt_to_equity": 1.5,
    },
    "realty": {
        "pe_ratio": 25.0,
        "pb_ratio": 1.8,
        "roe": 10.0,
        "net_margin": 8.0,
        "debt_to_equity": 0.8,
    },
    "capital_goods": {
        "pe_ratio": 35.0,
        "pb_ratio": 4.0,
        "roe": 18.0,
        "net_margin": 10.0,
        "debt_to_equity": 0.3,
    },
    "default": {
        "pe_ratio": 20.0,
        "pb_ratio": 3.0,
        "roe": 15.0,
        "net_margin": 12.0,
        "debt_to_equity": 0.5,
    },
}


def _get_sector(stock: StockInfo) -> str:
    """Get sector for benchmarking."""
    sector = (stock.sector or "").lower()
    for key in SECTOR_BENCHMARKS:
        if key in sector or sector in key:
            return key
    return "default"


def _extract_ratios(stock: StockInfo) -> FinancialRatios:
    """Extract and compute financial ratios from StockInfo."""
    ratios = FinancialRatios()
    
    # Valuation
    ratios.pe_ratio = stock.trailing_pe
    ratios.forward_pe = stock.forward_pe
    ratios.pb_ratio = stock.price_to_book
    
    # Profitability
    if stock.return_on_equity:
        ratios.roe = stock.return_on_equity * 100
    if stock.return_on_assets:
        ratios.roa = stock.return_on_assets * 100
    if stock.gross_margin:
        ratios.gross_margin = stock.gross_margin * 100
    if stock.operating_margin:
        ratios.operating_margin = stock.operating_margin * 100
    if stock.profit_margin:
        ratios.net_margin = stock.profit_margin * 100
    
    # Leverage (if available in stock info)
    # Note: yfinance doesn't always provide these, so we compute what we can
    
    # Growth
    if stock.revenue_growth:
        ratios.revenue_growth = stock.revenue_growth * 100
    
    # Per share
    ratios.book_value_per_share = stock.book_value
    ratios.earnings_per_share = stock.trailing_eps if hasattr(stock, 'trailing_eps') else None
    ratios.dividend_per_share = stock.dividend_yield * stock.current_price / 100 if stock.dividend_yield and stock.current_price else None
    
    return ratios


def _score_valuation(ratios: FinancialRatios, sector: str) -> ScoreComponent:
    """Score valuation metrics."""
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    score = 50  # neutral
    rationale_parts = []
    
    if ratios.pe_ratio:
        pe_bench = benchmarks["pe_ratio"]
        if ratios.pe_ratio <= pe_bench * 0.7:
            score += 20
            rationale_parts.append(f"P/E ({ratios.pe_ratio:.1f}) well below sector avg ({pe_bench:.1f})")
        elif ratios.pe_ratio <= pe_bench:
            score += 10
            rationale_parts.append(f"P/E ({ratios.pe_ratio:.1f}) below sector avg ({pe_bench:.1f})")
        elif ratios.pe_ratio <= pe_bench * 1.3:
            score -= 5
            rationale_parts.append(f"P/E ({ratios.pe_ratio:.1f}) slightly above sector avg ({pe_bench:.1f})")
        elif ratios.pe_ratio <= pe_bench * 1.5:
            score -= 15
            rationale_parts.append(f"P/E ({ratios.pe_ratio:.1f}) above sector avg ({pe_bench:.1f})")
        else:
            score -= 25
            rationale_parts.append(f"P/E ({ratios.pe_ratio:.1f}) significantly above sector avg ({pe_bench:.1f})")
    
    if ratios.pb_ratio:
        pb_bench = benchmarks["pb_ratio"]
        if ratios.pb_ratio <= pb_bench * 0.7:
            score += 10
            rationale_parts.append(f"P/B ({ratios.pb_ratio:.1f}) well below sector avg ({pb_bench:.1f})")
        elif ratios.pb_ratio <= pb_bench:
            score += 5
            rationale_parts.append(f"P/B ({ratios.pb_ratio:.1f}) below sector avg ({pb_bench:.1f})")
        elif ratios.pb_ratio <= pb_bench * 1.5:
            score -= 5
            rationale_parts.append(f"P/B ({ratios.pb_ratio:.1f}) above sector avg ({pb_bench:.1f})")
        else:
            score -= 15
            rationale_parts.append(f"P/B ({ratios.pb_ratio:.1f}) significantly above sector avg ({pb_bench:.1f})")
    
    score = max(0, min(100, score))
    return ScoreComponent(
        name="Valuation",
        score=score,
        weight=0.25,
        rationale="; ".join(rationale_parts) if rationale_parts else "Limited valuation data",
    )


def _score_profitability(ratios: FinancialRatios, sector: str) -> ScoreComponent:
    """Score profitability metrics."""
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    score = 50
    rationale_parts = []
    
    if ratios.roe:
        roe_bench = benchmarks["roe"]
        if ratios.roe >= roe_bench * 1.3:
            score += 20
            rationale_parts.append(f"ROE ({ratios.roe:.1f}%) well above sector avg ({roe_bench:.1f}%)")
        elif ratios.roe >= roe_bench:
            score += 10
            rationale_parts.append(f"ROE ({ratios.roe:.1f}%) above sector avg ({roe_bench:.1f}%)")
        elif ratios.roe >= roe_bench * 0.7:
            score -= 5
            rationale_parts.append(f"ROE ({ratios.roe:.1f}%) slightly below sector avg ({roe_bench:.1f}%)")
        else:
            score -= 15
            rationale_parts.append(f"ROE ({ratios.roe:.1f}%) below sector avg ({roe_bench:.1f}%)")
    
    if ratios.net_margin:
        margin_bench = benchmarks["net_margin"]
        if ratios.net_margin >= margin_bench * 1.2:
            score += 10
            rationale_parts.append(f"Net margin ({ratios.net_margin:.1f}%) strong vs sector ({margin_bench:.1f}%)")
        elif ratios.net_margin >= margin_bench:
            score += 5
            rationale_parts.append(f"Net margin ({ratios.net_margin:.1f}%) meets sector avg ({margin_bench:.1f}%)")
        else:
            score -= 10
            rationale_parts.append(f"Net margin ({ratios.net_margin:.1f}%) below sector avg ({margin_bench:.1f}%)")
    
    if ratios.gross_margin and ratios.operating_margin:
        # Check margin stability
        if ratios.operating_margin / ratios.gross_margin > 0.5:
            score += 5
            rationale_parts.append("Good operating leverage")
    
    score = max(0, min(100, score))
    return ScoreComponent(
        name="Profitability",
        score=score,
        weight=0.30,
        rationale="; ".join(rationale_parts) if rationale_parts else "Limited profitability data",
    )


def _score_financial_health(ratios: FinancialRatios, sector: str) -> ScoreComponent:
    """Score financial health/leverage."""
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    score = 50
    rationale_parts = []
    
    if ratios.debt_to_equity is not None:
        de_bench = benchmarks["debt_to_equity"]
        if ratios.debt_to_equity <= de_bench * 0.5:
            score += 15
            rationale_parts.append(f"Low D/E ({ratios.debt_to_equity:.2f}) vs sector ({de_bench:.2f})")
        elif ratios.debt_to_equity <= de_bench:
            score += 5
            rationale_parts.append(f"D/E ({ratios.debt_to_equity:.2f}) at sector avg ({de_bench:.2f})")
        elif ratios.debt_to_equity <= de_bench * 2:
            score -= 10
            rationale_parts.append(f"Elevated D/E ({ratios.debt_to_equity:.2f}) vs sector ({de_bench:.2f})")
        else:
            score -= 20
            rationale_parts.append(f"High D/E ({ratios.debt_to_equity:.2f}) vs sector ({de_bench:.2f})")
    
    if ratios.current_ratio:
        if ratios.current_ratio >= 2.0:
            score += 10
            rationale_parts.append(f"Strong current ratio ({ratios.current_ratio:.1f})")
        elif ratios.current_ratio >= 1.5:
            score += 5
            rationale_parts.append(f"Healthy current ratio ({ratios.current_ratio:.1f})")
        elif ratios.current_ratio >= 1.0:
            score -= 5
            rationale_parts.append(f"Thin current ratio ({ratios.current_ratio:.1f})")
        else:
            score -= 15
            rationale_parts.append(f"Liquidity concern: current ratio ({ratios.current_ratio:.1f})")
    
    if ratios.interest_coverage:
        if ratios.interest_coverage >= 5:
            score += 5
            rationale_parts.append(f"Strong interest coverage ({ratios.interest_coverage:.1f}x)")
        elif ratios.interest_coverage >= 3:
            score += 2
            rationale_parts.append(f"Adequate interest coverage ({ratios.interest_coverage:.1f}x)")
        else:
            score -= 10
            rationale_parts.append(f"Weak interest coverage ({ratios.interest_coverage:.1f}x)")
    
    score = max(0, min(100, score))
    return ScoreComponent(
        name="Financial Health",
        score=score,
        weight=0.20,
        rationale="; ".join(rationale_parts) if rationale_parts else "Limited leverage data",
    )


def _score_growth(ratios: FinancialRatios) -> ScoreComponent:
    """Score growth metrics."""
    score = 50
    rationale_parts = []
    
    if ratios.revenue_growth:
        if ratios.revenue_growth >= 20:
            score += 20
            rationale_parts.append(f"High revenue growth ({ratios.revenue_growth:.1f}%)")
        elif ratios.revenue_growth >= 10:
            score += 10
            rationale_parts.append(f"Solid revenue growth ({ratios.revenue_growth:.1f}%)")
        elif ratios.revenue_growth >= 5:
            score += 5
            rationale_parts.append(f"Modest revenue growth ({ratios.revenue_growth:.1f}%)")
        elif ratios.revenue_growth >= 0:
            score -= 5
            rationale_parts.append(f"Slow revenue growth ({ratios.revenue_growth:.1f}%)")
        else:
            score -= 15
            rationale_parts.append(f"Revenue declining ({ratios.revenue_growth:.1f}%)")
    
    if ratios.earnings_growth:
        if ratios.earnings_growth >= 25:
            score += 10
            rationale_parts.append(f"High earnings growth ({ratios.earnings_growth:.1f}%)")
        elif ratios.earnings_growth >= 10:
            score += 5
            rationale_parts.append(f"Good earnings growth ({ratios.earnings_growth:.1f}%)")
        elif ratios.earnings_growth < 0:
            score -= 10
            rationale_parts.append(f"Earnings declining ({ratios.earnings_growth:.1f}%)")
    
    if ratios.dividend_growth and ratios.dividend_growth > 0:
        score += 5
        rationale_parts.append(f"Growing dividend ({ratios.dividend_growth:.1f}%)")
    
    score = max(0, min(100, score))
    return ScoreComponent(
        name="Growth",
        score=score,
        weight=0.15,
        rationale="; ".join(rationale_parts) if rationale_parts else "Limited growth data",
    )


def _score_quality(ratios: FinancialRatios, stock: StockInfo) -> ScoreComponent:
    """Score earnings quality and other factors."""
    score = 50
    rationale_parts = []
    
    # Dividend yield as quality indicator
    if stock.dividend_yield:
        if stock.dividend_yield >= 3:
            score += 10
            rationale_parts.append(f"Attractive dividend yield ({stock.dividend_yield:.1f}%)")
        elif stock.dividend_yield >= 1.5:
            score += 5
            rationale_parts.append(f"Moderate dividend yield ({stock.dividend_yield:.1f}%)")
    
    # Beta as stability indicator
    if stock.beta:
        if stock.beta < 0.8:
            score += 5
            rationale_parts.append(f"Low beta ({stock.beta:.2f}) - defensive")
        elif stock.beta <= 1.2:
            score += 2
            rationale_parts.append(f"Market-like beta ({stock.beta:.2f})")
        else:
            score -= 5
            rationale_parts.append(f"High beta ({stock.beta:.2f}) - volatile")
    
    # Market cap as stability
    if stock.market_cap:
        if stock.market_cap >= 1_00_000:  # 1 Lakh Cr+
            score += 5
            rationale_parts.append("Large cap stability")
        elif stock.market_cap >= 20_000:  # 20k Cr+
            score += 2
            rationale_parts.append("Mid cap")
    
    # Free cash flow (if available)
    if ratios.free_cash_flow_per_share and ratios.free_cash_flow_per_share > 0:
        score += 5
        rationale_parts.append("Positive free cash flow")
    
    score = max(0, min(100, score))
    return ScoreComponent(
        name="Quality",
        score=score,
        weight=0.10,
        rationale="; ".join(rationale_parts) if rationale_parts else "Limited quality indicators",
    )


def _calculate_composite_score(components: list[ScoreComponent]) -> float:
    """Calculate weighted composite score."""
    total_weight = sum(c.weight for c in components)
    if total_weight == 0:
        return 50.0
    
    weighted_sum = sum(c.score * c.weight for c in components)
    return round(weighted_sum / total_weight, 1)


def _score_to_grade(score: float) -> HealthGrade:
    """Convert score to health grade."""
    if score >= 85:
        return HealthGrade.EXCELLENT
    elif score >= 75:
        return HealthGrade.VERY_GOOD
    elif score >= 65:
        return HealthGrade.GOOD
    elif score >= 55:
        return HealthGrade.FAIR
    elif score >= 45:
        return HealthGrade.BELOW_AVERAGE
    elif score >= 35:
        return HealthGrade.POOR
    return HealthGrade.CRITICAL


def _score_to_signal(score: float, grade: HealthGrade) -> SignalStrength:
    """Convert score to signal."""
    if grade in (HealthGrade.EXCELLENT, HealthGrade.VERY_GOOD):
        return SignalStrength.BUY if score < 85 else SignalStrength.STRONG_BUY
    elif grade == HealthGrade.GOOD:
        return SignalStrength.BUY
    elif grade == HealthGrade.FAIR:
        return SignalStrength.HOLD
    elif grade == HealthGrade.BELOW_AVERAGE:
        return SignalStrength.SELL
    return SignalStrength.STRONG_SELL


def _identify_strengths_concerns(
    ratios: FinancialRatios,
    stock: StockInfo,
    sector: str,
) -> tuple[list[str], list[str], list[str]]:
    """Identify key strengths, concerns, and red flags."""
    strengths = []
    concerns = []
    red_flags = []
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    
    # Strengths
    if ratios.roe and ratios.roe > benchmarks["roe"] * 1.2:
        strengths.append(f"Exceptional ROE ({ratios.roe:.1f}%)")
    if ratios.net_margin and ratios.net_margin > benchmarks["net_margin"] * 1.2:
        strengths.append(f"High net margin ({ratios.net_margin:.1f}%)")
    if ratios.revenue_growth and ratios.revenue_growth > 15:
        strengths.append(f"Strong revenue growth ({ratios.revenue_growth:.1f}%)")
    if ratios.debt_to_equity is not None and ratios.debt_to_equity < benchmarks["debt_to_equity"] * 0.5:
        strengths.append(f"Conservative leverage (D/E: {ratios.debt_to_equity:.2f})")
    if stock.dividend_yield and stock.dividend_yield > 2.5:
        strengths.append(f"Attractive dividend yield ({stock.dividend_yield:.1f}%)")
    if stock.beta and stock.beta < 0.9:
        strengths.append(f"Low volatility (beta: {stock.beta:.2f})")
    
    # Concerns
    if ratios.pe_ratio and ratios.pe_ratio > benchmarks["pe_ratio"] * 1.5:
        concerns.append(f"Rich valuation: P/E {ratios.pe_ratio:.1f} vs sector {benchmarks['pe_ratio']:.1f}")
    if ratios.pb_ratio and ratios.pb_ratio > benchmarks["pb_ratio"] * 2:
        concerns.append(f"High P/B ({ratios.pb_ratio:.1f})")
    if ratios.revenue_growth and ratios.revenue_growth < 0:
        concerns.append(f"Revenue declining ({ratios.revenue_growth:.1f}%)")
    if ratios.net_margin and ratios.net_margin < benchmarks["net_margin"] * 0.5:
        concerns.append(f"Thin margins ({ratios.net_margin:.1f}%)")
    if stock.beta and stock.beta > 1.5:
        concerns.append(f"High volatility (beta: {stock.beta:.2f})")
    
    # Red flags
    if ratios.current_ratio and ratios.current_ratio < 1.0:
        red_flags.append(f"Liquidity risk: current ratio {ratios.current_ratio:.1f}")
    if ratios.interest_coverage and ratios.interest_coverage < 2:
        red_flags.append(f"Interest coverage risk ({ratios.interest_coverage:.1f}x)")
    if ratios.roe and ratios.roe < 0:
        red_flags.append("Negative ROE")
    if ratios.net_margin and ratios.net_margin < 0:
        red_flags.append("Net losses")
    if stock.dividend_yield and stock.dividend_yield > 10:
        red_flags.append("Suspiciously high dividend yield")
    
    return strengths, concerns, red_flags


async def _fetch_peers(stock: StockInfo, sector: str, limit: int = 5) -> list[StockInfo]:
    """Fetch peer companies in the same sector.
    
    Note: This is a placeholder. In production, you'd query a sector/peer
    database or use a financial data API with peer grouping.
    """
    # For now, return empty - peers would need a sector database
    # This could be enhanced with NSE sector lists or API data
    return []


def analyze_stock_fundamentals(
    stock: StockInfo,
    include_peers: bool = False,
) -> FundamentalAnalysis:
    """Perform comprehensive fundamental analysis on a stock."""
    sector = _get_sector(stock)
    ratios = _extract_ratios(stock)
    
    # Score components
    valuation_score = _score_valuation(ratios, sector)
    profitability_score = _score_profitability(ratios, sector)
    health_score = _score_financial_health(ratios, sector)
    growth_score = _score_growth(ratios)
    quality_score = _score_quality(ratios, stock)
    
    components = [
        valuation_score,
        profitability_score,
        health_score,
        growth_score,
        quality_score,
    ]
    
    overall_score = _calculate_composite_score(components)
    health_grade = _score_to_grade(overall_score)
    signal = _score_to_signal(overall_score, health_grade)
    
    stock_score = StockScore(
        overall_score=overall_score,
        health_grade=health_grade,
        signal=signal,
        components=components,
    )
    
    strengths, concerns, red_flags = _identify_strengths_concerns(ratios, stock, sector)
    
    peer_comparison = None
    if include_peers:
        # Placeholder for peer comparison
        pass
    
    return FundamentalAnalysis(
        stock=stock,
        ratios=ratios,
        score=stock_score,
        peer_comparison=peer_comparison,
        key_strengths=strengths,
        key_concerns=concerns,
        red_flags=red_flags,
    )


def format_fundamental_analysis(analysis: FundamentalAnalysis, verbose: bool = True) -> str:
    """Format fundamental analysis for terminal display."""
    from rich.table import Table
    from rich.text import Text
    from io import StringIO
    
    output = []
    stock = analysis.stock
    score = analysis.score
    
    # Header
    output.append(f"\n[bold bright_white]{stock.company_name}[/bold bright_white] ({stock.ticker})")
    output.append(f"[bold]Score: {score.overall_score}/100[/bold] | "
                  f"Grade: [{_grade_color(score.health_grade)}]{score.health_grade.value}[/] | "
                  f"Signal: [{_signal_color(score.signal)}]{score.signal.value}[/]")
    output.append("")
    
    # Score breakdown
    comp_table = Table(title="Score Breakdown", show_header=True, show_lines=True)
    comp_table.add_column("Component", style="bold bright_cyan")
    comp_table.add_column("Score", justify="right", style="bright_white")
    comp_table.add_column("Weight", justify="right", style="bright_black")
    comp_table.add_column("Rationale", style="bright_white")
    
    for comp in score.components:
        comp_table.add_row(
            comp.name,
            f"{comp.score:.0f}/100",
            f"{comp.weight:.0%}",
            comp.rationale[:80] + "..." if len(comp.rationale) > 80 else comp.rationale,
        )
    
    output.append("")  # Table will be printed separately
    
    # Key ratios
    ratios = analysis.ratios
    ratio_table = Table(title="Key Financial Ratios", show_header=True, show_lines=True)
    ratio_table.add_column("Metric", style="bold bright_cyan")
    ratio_table.add_column("Value", justify="right", style="bright_white")
    ratio_table.add_column("Sector Avg", justify="right", style="bright_black")
    ratio_table.add_column("Assessment", style="white")
    
    sector = _get_sector(stock)
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    
    ratio_rows = [
        ("P/E Ratio", ratios.pe_ratio, benchmarks.get("pe_ratio"), "lower is better"),
        ("Forward P/E", ratios.forward_pe, None, "lower is better"),
        ("P/B Ratio", ratios.pb_ratio, benchmarks.get("pb_ratio"), "lower is better"),
        ("ROE (%)", ratios.roe, benchmarks.get("roe"), "higher is better"),
        ("ROA (%)", ratios.roa, None, "higher is better"),
        ("Net Margin (%)", ratios.net_margin, benchmarks.get("net_margin"), "higher is better"),
        ("Gross Margin (%)", ratios.gross_margin, None, "higher is better"),
        ("Op Margin (%)", ratios.operating_margin, None, "higher is better"),
        ("D/E Ratio", ratios.debt_to_equity, benchmarks.get("debt_to_equity"), "lower is better"),
        ("Current Ratio", ratios.current_ratio, None, ">1.5 preferred"),
        ("Revenue Growth (%)", ratios.revenue_growth, None, "higher is better"),
        ("Dividend Yield (%)", stock.dividend_yield, None, "income"),
    ]
    
    for label, value, bench, note in ratio_rows:
        if value is not None:
            val_str = f"{value:.1f}" if isinstance(value, float) else str(value)
            bench_str = f"{bench:.1f}" if bench else "N/A"
            
            # Quick assessment
            if "lower is better" in note and bench:
                assess = "✓ Good" if value <= bench * 1.1 else "⚠ High"
            elif "higher is better" in note and bench:
                assess = "✓ Good" if value >= bench * 0.9 else "⚠ Low"
            elif "higher is better" in note:
                assess = "✓ Positive" if value > 0 else "⚠ Negative"
            else:
                assess = note
            
            ratio_table.add_row(label, val_str, bench_str, assess)
    
    output.append("")  # Table will be printed separately
    
    # Strengths, Concerns, Red Flags
    if analysis.key_strengths:
        output.append("[green]Key Strengths:[/green]")
        for s in analysis.key_strengths:
            output.append(f"  ✓ {s}")
        output.append("")
    
    if analysis.key_concerns:
        output.append("[yellow]Concerns:[/yellow]")
        for c in analysis.key_concerns:
            output.append(f"  ⚠ {c}")
        output.append("")
    
    if analysis.red_flags:
        output.append("[red]Red Flags:[/red]")
        for r in analysis.red_flags:
            output.append(f"  ⛔ {r}")
        output.append("")
    
    return "\n".join(output)


def _grade_color(grade: HealthGrade) -> str:
    """Get color for grade."""
    if grade in (HealthGrade.EXCELLENT, HealthGrade.VERY_GOOD):
        return "green"
    elif grade in (HealthGrade.GOOD, HealthGrade.FAIR):
        return "yellow"
    elif grade == HealthGrade.BELOW_AVERAGE:
        return "orange3"
    return "red"


def _signal_color(signal: SignalStrength) -> str:
    """Get color for signal."""
    if signal in (SignalStrength.STRONG_BUY, SignalStrength.BUY):
        return "green"
    elif signal == SignalStrength.HOLD:
        return "yellow"
    return "red"


def compare_with_peers(
    stock: StockInfo,
    peer_tickers: list[str],
) -> PeerComparison | None:
    """Compare stock with specified peer tickers."""
    peers = []
    for ticker in peer_tickers:
        try:
            peer_stock = fetch_stock_info(ticker)
            peers.append(peer_stock)
        except Exception as e:
            logger.warning(f"Failed to fetch peer {ticker}: {e}")
    
    if not peers:
        return None
    
    all_stocks = [stock] + peers
    metrics = {}
    
    # Collect metrics
    metric_names = ["pe_ratio", "pb_ratio", "roe", "net_margin", "revenue_growth", "debt_to_equity"]
    
    for metric in metric_names:
        metric_data = {}
        for s in all_stocks:
            r = _extract_ratios(s)
            val = getattr(r, metric, None)
            if val is not None:
                metric_data[s.ticker] = val
        if metric_data:
            metrics[metric] = metric_data
    
    # Calculate rankings (1 = best)
    rankings = {}
    for metric, values in metrics.items():
        # Determine if lower or higher is better
        lower_is_better = metric in ["pe_ratio", "pb_ratio", "debt_to_equity"]
        sorted_tickers = sorted(values.keys(), key=lambda t: values[t], reverse=not lower_is_better)
        for rank, ticker in enumerate(sorted_tickers, 1):
            key = f"{metric}_{ticker}"
            rankings[key] = rank
    
    # Calculate vs peer average
    vs_peer_avg = {}
    for metric, values in metrics.items():
        peer_values = {k: v for k, v in values.items() if k != stock.ticker}
        if peer_values:
            peer_avg = sum(peer_values.values()) / len(peer_values)
            if stock.ticker in values:
                diff = ((values[stock.ticker] - peer_avg) / peer_avg) * 100
                vs_peer_avg[metric] = round(diff, 1)
    
    return PeerComparison(
        stock=stock,
        peers=peers,
        metrics=metrics,
        rankings=rankings,
        vs_peer_avg=vs_peer_avg,
    )


# ============================================================
# Portfolio Risk & Correlation Analytics (v0.6 M2)
# ============================================================


@dataclass(slots=True)
class CorrelationMatrix:
    """Portfolio correlation matrix result."""
    tickers: list[str]
    matrix: list[list[float]]  # NxN correlation matrix
    period_days: int
    generated_at: datetime = field(default_factory=datetime.now)

    def get_correlation(self, ticker1: str, ticker2: str) -> float | None:
        """Get correlation between two tickers."""
        try:
            i = self.tickers.index(ticker1.upper())
            j = self.tickers.index(ticker2.upper())
            return self.matrix[i][j]
        except (ValueError, IndexError):
            return None

    def get_highly_correlated_pairs(self, threshold: float = 0.7) -> list[tuple[str, str, float]]:
        """Get pairs with correlation above threshold."""
        pairs = []
        for i, t1 in enumerate(self.tickers):
            for j, t2 in enumerate(self.tickers):
                if i < j and self.matrix[i][j] >= threshold:
                    pairs.append((t1, t2, self.matrix[i][j]))
        return sorted(pairs, key=lambda x: x[2], reverse=True)


@dataclass(slots=True)
class VaRResult:
    """Value at Risk calculation result."""
    confidence_level: float  # e.g., 0.95 for 95%
    var_absolute: float  # Absolute VaR in currency units
    var_percentage: float  # VaR as percentage of portfolio value
    method: str  # "historical", "parametric", "monte_carlo"
    period_days: int
    portfolio_value: float
    generated_at: datetime = field(default_factory=datetime.now)

    def __str__(self) -> str:
        return f"VaR ({self.confidence_level:.0%}, {self.method}): {self.var_percentage:.2f}% (₹{self.var_absolute:,.2f})"


@dataclass(slots=True)
class SectorExposure:
    """Sector exposure analysis for a portfolio."""
    sector_allocations: dict[str, float]  # sector -> percentage
    sector_values: dict[str, float]  # sector -> absolute value
    total_value: float
    concentration_risk: float  # Herfindahl-Hirschman Index (0-1)
    top_sector: str
    top_sector_pct: float
    generated_at: datetime = field(default_factory=datetime.now)

    def get_sector_allocation(self, sector: str) -> float:
        """Get allocation for a sector."""
        return self.sector_allocations.get(sector.lower(), 0.0)

    def is_overweight(self, sector: str, benchmark: float = 0.25) -> bool:
        """Check if sector allocation exceeds benchmark."""
        return self.get_sector_allocation(sector) > benchmark


@dataclass(slots=True)
class HoldingRisk:
    """Risk metrics for a single holding."""
    ticker: str
    exchange: str
    company_name: str
    weight: float  # Portfolio weight (0-1)
    beta: float | None  # Beta vs market
    var_contribution: float  # Marginal VaR contribution
    correlation_to_portfolio: float  # Correlation with portfolio returns
    volatility: float  # Annualized volatility
    max_drawdown: float | None = None


@dataclass(slots=True)
class PortfolioRisk:
    """Complete portfolio risk analysis result."""
    portfolio_value: float
    holdings_risk: list[HoldingRisk]
    correlation_matrix: CorrelationMatrix
    var_result: VaRResult
    sector_exposure: SectorExposure
    portfolio_beta: float | None
    portfolio_volatility: float
    sharpe_ratio: float | None
    sortino_ratio: float | None
    max_drawdown: float | None
    generated_at: datetime = field(default_factory=datetime.now)

    def get_top_risks(self, n: int = 5) -> list[HoldingRisk]:
        """Get top N riskiest holdings by VaR contribution."""
        return sorted(self.holdings_risk, key=lambda h: h.var_contribution, reverse=True)[:n]

    def get_concentrated_holdings(self, threshold: float = 0.15) -> list[HoldingRisk]:
        """Get holdings with weight above threshold."""
        return [h for h in self.holdings_risk if h.weight > threshold]


def _fetch_price_history(
    ticker: str,
    period_days: int = 252,
) -> list[float]:
    """Fetch historical close prices for a ticker."""
    from api.stock import fetch_historical_prices
    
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
        prices = fetch_historical_prices(ticker, period)
        if not prices:
            return []
        return [p.close for p in prices if p.close is not None]
    except Exception:
        return []


def _calculate_returns(prices: list[float]) -> list[float]:
    """Calculate daily returns from price series."""
    if len(prices) < 2:
        return []
    returns = []
    for i in range(1, len(prices)):
        if prices[i-1] > 0:
            returns.append((prices[i] - prices[i-1]) / prices[i-1])
    return returns


def _calculate_portfolio_returns(
    holdings: list[Holding],
    period_days: int = 252,
) -> tuple[list[float], dict[str, list[float]]]:
    """Calculate portfolio returns and individual holding returns.
    
    Returns:
        tuple of (portfolio_returns, holding_returns_dict)
    """
    if not holdings:
        return [], {}
    
    # Fetch price histories for all holdings
    holding_returns = {}
    for holding in holdings:
        prices = _fetch_price_history(holding.ticker, period_days)
        if prices:
            returns = _calculate_returns(prices)
            if returns:
                holding_returns[holding.ticker] = returns
    
    if not holding_returns:
        return [], {}
    
    # Align all return series to the shortest length
    min_len = min(len(r) for r in holding_returns.values())
    aligned_returns = {t: r[-min_len:] for t, r in holding_returns.items()}
    
    # Calculate portfolio weights
    total_value = sum(h.current_value or 0 for h in holdings)
    if total_value <= 0:
        return [], aligned_returns
    
    weights = {}
    for holding in holdings:
        if holding.ticker in aligned_returns:
            value = holding.current_value or 0
            weights[holding.ticker] = float(value / total_value)
    
    # Calculate portfolio returns
    portfolio_returns = []
    for i in range(min_len):
        port_ret = 0.0
        for ticker, returns in aligned_returns.items():
            if ticker in weights:
                port_ret += returns[i] * weights[ticker]
        portfolio_returns.append(port_ret)
    
    return portfolio_returns, aligned_returns


def calculate_correlation_matrix(
    holdings: list[Holding],
    period_days: int = 252,
) -> CorrelationMatrix:
    """Calculate correlation matrix for portfolio holdings."""
    import numpy as np
    
    if len(holdings) < 2:
        tickers = [h.ticker for h in holdings]
        return CorrelationMatrix(
            tickers=tickers,
            matrix=[[1.0] * len(tickers) for _ in tickers],
            period_days=period_days,
        )
    
    _, holding_returns = _calculate_portfolio_returns(holdings, period_days)
    
    if not holding_returns:
        tickers = [h.ticker for h in holdings]
        return CorrelationMatrix(
            tickers=tickers,
            matrix=[[1.0] * len(tickers) for _ in tickers],
            period_days=period_days,
        )
    
    tickers = list(holding_returns.keys())
    returns_matrix = np.array([holding_returns[t] for t in tickers])
    
    # Calculate correlation matrix
    corr_matrix = np.corrcoef(returns_matrix)
    
    # Handle NaN values (replace with 0 for self-correlation, or small value)
    corr_matrix = np.nan_to_num(corr_matrix, nan=0.0)
    np.fill_diagonal(corr_matrix, 1.0)
    
    return CorrelationMatrix(
        tickers=tickers,
        matrix=corr_matrix.tolist(),
        period_days=period_days,
    )


def calculate_var_historical(
    portfolio_returns: list[float],
    portfolio_value: float,
    confidence_level: float = 0.95,
) -> VaRResult:
    """Calculate historical Value at Risk."""
    import numpy as np
    
    if not portfolio_returns:
        return VaRResult(
            confidence_level=confidence_level,
            var_absolute=0.0,
            var_percentage=0.0,
            method="historical",
            period_days=len(portfolio_returns),
            portfolio_value=portfolio_value,
        )
    
    returns_array = np.array(portfolio_returns)
    var_percentile = (1 - confidence_level) * 100
    var_return = np.percentile(returns_array, var_percentile)
    
    var_absolute = abs(var_return * portfolio_value)
    var_percentage = abs(var_return) * 100
    
    return VaRResult(
        confidence_level=confidence_level,
        var_absolute=var_absolute,
        var_percentage=var_percentage,
        method="historical",
        period_days=len(portfolio_returns),
        portfolio_value=portfolio_value,
    )


def calculate_beta(
    holding_returns: list[float],
    market_returns: list[float],
) -> float | None:
    """Calculate beta of a holding vs market."""
    import numpy as np
    
    if not holding_returns or not market_returns:
        return None
    
    min_len = min(len(holding_returns), len(market_returns))
    if min_len < 2:
        return None
    
    h_returns = np.array(holding_returns[-min_len:])
    m_returns = np.array(market_returns[-min_len:])
    
    covariance = np.cov(h_returns, m_returns)[0, 1]
    market_variance = np.var(m_returns)
    
    if market_variance == 0:
        return None
    
    return float(covariance / market_variance)


def calculate_sharpe_ratio(
    returns: list[float],
    risk_free_rate: float = 0.07,  # 7% annual risk-free rate for India
) -> float | None:
    """Calculate annualized Sharpe ratio."""
    import numpy as np
    
    if not returns or len(returns) < 2:
        return None
    
    returns_array = np.array(returns)
    excess_returns = returns_array - (risk_free_rate / 252)  # Daily risk-free rate
    
    if np.std(excess_returns) == 0:
        return None
    
    sharpe = np.mean(excess_returns) / np.std(excess_returns) * np.sqrt(252)
    return float(sharpe)


def calculate_sortino_ratio(
    returns: list[float],
    risk_free_rate: float = 0.07,
) -> float | None:
    """Calculate annualized Sortino ratio (downside deviation only)."""
    import numpy as np
    
    if not returns or len(returns) < 2:
        return None
    
    returns_array = np.array(returns)
    excess_returns = returns_array - (risk_free_rate / 252)
    
    downside_returns = excess_returns[excess_returns < 0]
    if len(downside_returns) == 0:
        return None
    
    downside_std = np.std(downside_returns)
    if downside_std == 0:
        return None
    
    sortino = np.mean(excess_returns) / downside_std * np.sqrt(252)
    return float(sortino)


def calculate_max_drawdown(returns: list[float]) -> float | None:
    """Calculate maximum drawdown from returns series."""
    import numpy as np
    
    if not returns:
        return None
    
    returns_array = np.array(returns)
    cumulative = np.cumprod(1 + returns_array)
    running_max = np.maximum.accumulate(cumulative)
    drawdown = (cumulative - running_max) / running_max
    max_dd = np.min(drawdown)
    
    return float(abs(max_dd))


def calculate_sector_exposure(
    holdings: list[Holding],
) -> SectorExposure:
    """Calculate sector exposure and concentration risk."""
    # We need sector info - this requires fetching stock info
    # For now, use a simplified approach with hardcoded sector mapping
    # In production, you'd fetch sector from stock info
    
    sector_values: dict[str, float] = {}
    total_value = 0.0
    
    for holding in holdings:
        value = holding.current_value or 0
        if value <= 0:
            continue
        
        # Use ticker-based sector mapping (simplified)
        sector = _get_sector_from_ticker(holding.ticker)
        sector_values[sector] = sector_values.get(sector, 0) + value
        total_value += value
    
    if total_value == 0:
        return SectorExposure(
            sector_allocations={},
            sector_values={},
            total_value=0.0,
            concentration_risk=0.0,
            top_sector="",
            top_sector_pct=0.0,
        )
    
    # Calculate allocations
    sector_allocations = {
        sector: (value / total_value) * 100
        for sector, value in sector_values.items()
    }
    
    # Concentration risk (Herfindahl-Hirschman Index)
    weights = [v / total_value for v in sector_values.values()]
    hhi = sum(w * w for w in weights)
    
    # Top sector
    top_sector = max(sector_allocations.items(), key=lambda x: x[1]) if sector_allocations else ("", 0.0)
    
    return SectorExposure(
        sector_allocations=sector_allocations,
        sector_values=sector_values,
        total_value=total_value,
        concentration_risk=hhi,
        top_sector=top_sector[0],
        top_sector_pct=top_sector[1],
    )


def _get_sector_from_ticker(ticker: str) -> str:
    """Get sector from ticker (simplified mapping)."""
    # This is a placeholder - in production, fetch from stock info
    sector_map = {
        "RELIANCE": "Energy",
        "TCS": "IT",
        "INFY": "IT",
        "HDFCBANK": "Banking",
        "ICICIBANK": "Banking",
        "SBIN": "Banking",
        "HINDUNILVR": "FMCG",
        "ITC": "FMCG",
        "BHARTIARTL": "Telecom",
        "MARUTI": "Auto",
        "TATAMOTORS": "Auto",
        "SUNPHARMA": "Pharma",
        "DRREDDY": "Pharma",
        "JSWSTEEL": "Metals",
        "TATASTEEL": "Metals",
        "ULTRACEMCO": "Cement",
        "GRASIM": "Cement",
        "NTPC": "Energy",
        "POWERGRID": "Energy",
        "COALINDIA": "Energy",
        "ONGC": "Energy",
        "BPCL": "Energy",
        "HINDALCO": "Metals",
        "VEDL": "Metals",
        "BAJFINANCE": "Financial Services",
        "BAJAJFINSV": "Financial Services",
        "KOTAKBANK": "Banking",
        "AXISBANK": "Banking",
        "LT": "Capital Goods",
        "M&M": "Auto",
        "TITAN": "Consumer",
        "ASIANPAINT": "FMCG",
        "NESTLEIND": "FMCG",
        "BRITANNIA": "FMCG",
        "DABUR": "FMCG",
        "GODREJCP": "FMCG",
        "PIDILITIND": "FMCG",
        "BERGEPAINT": "FMCG",
        "HAVELLS": "Capital Goods",
        "SIEMENS": "Capital Goods",
        "ABB": "Capital Goods",
        "CROMPTON": "Capital Goods",
        "POLYCAB": "Capital Goods",
        "KEI": "Capital Goods",
        "FINPIPE": "Capital Goods",
        "ASTRAL": "Capital Goods",
        "APOLLOHOSP": "Healthcare",
        "FORTIS": "Healthcare",
        "MAXHEALTH": "Healthcare",
        "LUPIN": "Pharma",
        "CIPLA": "Pharma",
        "AUROPHARMA": "Pharma",
        "DIVISLAB": "Pharma",
        "BIOCON": "Pharma",
        "TORNTPHARM": "Pharma",
        "ALKEM": "Pharma",
        "GLENMARK": "Pharma",
        "METROPOLIS": "Healthcare",
        "DRLALPATHL": "Healthcare",
    }
    
    # Extract base ticker (remove .NS/.BO suffix)
    base_ticker = ticker.split('.')[0].upper()
    return sector_map.get(base_ticker, "Other")


def analyze_portfolio_risk(
    portfolio,
    period_days: int = 252,
    confidence_level: float = 0.95,
) -> PortfolioRisk:
    """Perform complete portfolio risk analysis."""
    from core.portfolio import Holding
    
    active_holdings = [h for h in portfolio.holdings if h.status != HoldingStatus.CLOSED and h.current_value and h.current_value > 0]
    
    if not active_holdings:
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
    
    portfolio_value = sum(h.current_value or 0 for h in active_holdings)
    
    # Calculate correlation matrix
    correlation_matrix = calculate_correlation_matrix(active_holdings, period_days)
    
    # Calculate portfolio returns
    portfolio_returns, holding_returns = _calculate_portfolio_returns(active_holdings, period_days)
    
    # Calculate VaR
    var_result = calculate_var_historical(portfolio_returns, portfolio_value, confidence_level)
    
    # Calculate sector exposure
    sector_exposure = calculate_sector_exposure(active_holdings)
    
    # Fetch market returns (Nifty 50) for beta calculation
    market_returns = _fetch_market_returns(period_days)
    
    # Calculate holding risk metrics
    holdings_risk = []
    for holding in active_holdings:
        if holding.ticker not in holding_returns:
            continue
        
        h_returns = holding_returns[holding.ticker]
        weight = float((holding.current_value or 0) / portfolio_value)
        
        # Beta vs market
        beta = calculate_beta(h_returns, market_returns) if market_returns else None
        
        # Volatility (annualized)
        import numpy as np
        volatility = float(np.std(h_returns) * np.sqrt(252)) if h_returns else 0.0
        
        # Correlation to portfolio
        correlation_to_portfolio = 0.0
        if portfolio_returns and h_returns:
            min_len = min(len(portfolio_returns), len(h_returns))
            if min_len >= 2:
                correlation_to_portfolio = float(np.corrcoef(portfolio_returns[-min_len:], h_returns[-min_len:])[0, 1])
                if np.isnan(correlation_to_portfolio):
                    correlation_to_portfolio = 0.0
        
        # VaR contribution (marginal VaR approximation)
        var_contribution = weight * var_result.var_percentage / 100 if var_result.var_percentage > 0 else 0.0
        
        # Max drawdown for holding
        max_dd = calculate_max_drawdown(h_returns)
        
        holdings_risk.append(HoldingRisk(
            ticker=holding.ticker,
            exchange=holding.exchange,
            company_name=holding.company_name,
            weight=weight,
            beta=beta,
            var_contribution=var_contribution,
            correlation_to_portfolio=correlation_to_portfolio,
            volatility=volatility,
            max_drawdown=max_dd,
        ))
    
    # Portfolio-level metrics
    portfolio_beta = None
    if market_returns and portfolio_returns:
        portfolio_beta = calculate_beta(portfolio_returns, market_returns)
    
    portfolio_volatility = float(np.std(portfolio_returns) * np.sqrt(252)) if portfolio_returns else 0.0
    sharpe_ratio = calculate_sharpe_ratio(portfolio_returns)
    sortino_ratio = calculate_sortino_ratio(portfolio_returns)
    max_drawdown = calculate_max_drawdown(portfolio_returns)
    
    return PortfolioRisk(
        portfolio_value=portfolio_value,
        holdings_risk=holdings_risk,
        correlation_matrix=correlation_matrix,
        var_result=var_result,
        sector_exposure=sector_exposure,
        portfolio_beta=portfolio_beta,
        portfolio_volatility=portfolio_volatility,
        sharpe_ratio=sharpe_ratio,
        sortino_ratio=sortino_ratio,
        max_drawdown=max_drawdown,
    )


def _fetch_market_returns(period_days: int = 252) -> list[float]:
    """Fetch Nifty 50 returns as market benchmark."""
    from api.stock import fetch_historical_prices
    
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
        prices = fetch_historical_prices("^NSEI", period)  # Nifty 50 index
        if not prices:
            return []
        closes = [p.close for p in prices if p.close is not None]
        return _calculate_returns(closes)
    except Exception:
        return []


__all__ = [
    # Existing exports
    "HealthGrade",
    "SignalStrength",
    "FinancialRatios",
    "ScoreComponent",
    "StockScore",
    "PeerComparison",
    "FundamentalAnalysis",
    "analyze_stock_fundamentals",
    "format_fundamental_analysis",
    "compare_with_peers",
    # New risk analytics exports
    "CorrelationMatrix",
    "VaRResult",
    "SectorExposure",
    "HoldingRisk",
    "PortfolioRisk",
    "calculate_correlation_matrix",
    "calculate_var_historical",
    "calculate_beta",
    "calculate_sharpe_ratio",
    "calculate_sortino_ratio",
    "calculate_max_drawdown",
    "calculate_sector_exposure",
    "analyze_portfolio_risk",
]