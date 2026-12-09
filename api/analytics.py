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