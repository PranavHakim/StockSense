"""Multi-Year Fundamentals & Enrichment Engine for StockSense.

Extracts, computes, and enriches multi-year financial statement data from Yahoo Finance.
Provides deterministic unit-testable functions that work with pandas DataFrames directly.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass(slots=True)
class AnnualFinancialPeriod:
    """Annual financial statement period data."""

    fiscal_year: str
    revenue: float | None = None
    operating_income: float | None = None
    net_income: float | None = None
    eps: float | None = None
    total_assets: float | None = None
    current_assets: float | None = None
    current_liabilities: float | None = None
    total_debt: float | None = None
    stockholders_equity: float | None = None
    operating_cash_flow: float | None = None
    capex: float | None = None
    free_cash_flow: float | None = None
    dividends_paid: float | None = None


@dataclass(slots=True)
class MultiYearFundamentals:
    """Multi-year fundamental analysis result with computed ratios and signals."""

    ticker: str
    periods: list[AnnualFinancialPeriod] = field(default_factory=list)

    # Growth (percentages, e.g. 15.2 for 15.2%)
    revenue_cagr_3y: float | None = None
    net_income_cagr_3y: float | None = None
    operating_profit_cagr_3y: float | None = None
    eps_yoy_growth: float | None = None

    # Profitability & Capital Efficiency (latest period)
    gross_margin: float | None = None
    operating_margin: float | None = None
    net_margin: float | None = None
    roe: float | None = None
    roce: float | None = None  # EBIT / (Total Assets - Current Liabilities) * 100

    # Cash Flow Quality
    latest_fcf: float | None = None
    fcf_margin: float | None = None
    cash_conversion_ratio: float | None = None  # Operating Cash Flow / Net Income

    # Solvency & Liquidity
    debt_to_equity: float | None = None
    interest_coverage: float | None = None  # EBIT / abs(Interest Expense)
    current_ratio: float | None = None
    net_debt_to_ebitda: float | None = None

    # Dividends
    dividend_payout_ratio: float | None = None  # abs(Dividends Paid) / Net Income * 100
    consecutive_dividend_years: int = 0

    # Signals
    red_flags: list[str] = field(default_factory=list)
    strengths: list[str] = field(default_factory=list)


def _get_row(df: Any, possible_names: list[str]) -> Any | None:
    """Safely get a row from a DataFrame trying multiple possible index names."""
    if df is None or df.empty:
        return None
    for name in possible_names:
        if name in df.index:
            return df.loc[name]
    return None


def _safe_get(series: Any, period: str) -> float | None:
    """Safely extract a float value from a Series for a given period."""
    if series is None:
        return None
    try:
        val = series.get(period)
        if val is None:
            return None
        # Handle pandas NA
        import pandas as pd
        if pd.isna(val):
            return None
        return float(val)
    except (ValueError, TypeError, AttributeError, KeyError):
        return None


def _compute_cagr(latest: float | None, oldest: float | None, years: int) -> float | None:
    """Compute CAGR safely: (latest/oldest)^(1/years) - 1."""
    if latest is None or oldest is None:
        return None
    if oldest <= 0 or latest <= 0 or years < 1:
        return None
    return ((latest / oldest) ** (1.0 / years) - 1.0) * 100.0


def extract_multi_year_fundamentals(
    ticker: str,
    income_stmt=None,
    balance_sheet=None,
    cashflow=None,
    dividends=None,
) -> MultiYearFundamentals:
    """Extract and compute multi-year fundamentals from Yahoo Finance DataFrames.

    When DataFrames are passed directly, compute from them without network calls.
    When None, fetch via yfinance.Ticker(ticker) (lazy-imported).

    Args:
        ticker: Stock ticker symbol.
        income_stmt: Income statement DataFrame (index=row labels, columns=periods).
        balance_sheet: Balance sheet DataFrame.
        cashflow: Cash flow statement DataFrame.
        dividends: Dividends Series/DataFrame.

    Returns:
        MultiYearFundamentals with up to 4 years of data (oldest -> newest).
    """
    import pandas as pd

    # Lazy import yfinance only when needed
    if income_stmt is None or balance_sheet is None or cashflow is None:
        import yfinance as yf

        tk = yf.Ticker(ticker)
        if income_stmt is None:
            income_stmt = tk.income_stmt
        if balance_sheet is None:
            balance_sheet = tk.balance_sheet
        if cashflow is None:
            cashflow = tk.cashflow
        if dividends is None:
            dividends = tk.dividends

    report = MultiYearFundamentals(ticker=ticker)

    # Get available periods (columns) - they're typically timestamps
    all_periods = set()
    for df in [income_stmt, balance_sheet, cashflow]:
        if df is not None and not df.empty:
            all_periods.update(df.columns)

    # Sort periods (newest first typically), take up to 4
    sorted_periods = sorted(all_periods, reverse=True)[:4]
    # We want oldest -> newest for display
    periods_chronological = list(reversed(sorted_periods))

    # Extract annual periods
    for period in periods_chronological:
        fiscal_year = str(period.year) if hasattr(period, "year") else str(period)

        # Income Statement
        rev_row = _get_row(income_stmt, ["Total Revenue", "Operating Revenue", "Revenue"])
        op_inc_row = _get_row(income_stmt, ["Operating Income", "EBIT", "Operating Profit"])
        net_inc_row = _get_row(income_stmt, ["Net Income", "Net Income Common Stockholders", "Net Income Applicable To Common Shares"])
        eps_row = _get_row(income_stmt, ["Diluted EPS", "Basic EPS", "Earnings Per Share"])

        # Balance Sheet
        total_assets_row = _get_row(balance_sheet, ["Total Assets"])
        curr_assets_row = _get_row(balance_sheet, ["Current Assets", "Total Current Assets"])
        curr_liab_row = _get_row(balance_sheet, ["Current Liabilities", "Total Current Liabilities"])
        total_debt_row = _get_row(balance_sheet, ["Total Debt", "Long Term Debt", "Total Debt And Capital Lease Obligation"])
        equity_row = _get_row(balance_sheet, ["Stockholders Equity", "Total Stockholder Equity", "Common Stock Equity", "Total Equity Gross Minority Interest"])

        # Cash Flow
        ocf_row = _get_row(cashflow, ["Operating Cash Flow", "Cash Flow From Continuing Operating Activities", "Cash Flow From Operations"])
        capex_row = _get_row(cashflow, ["Capital Expenditure", "Capital Expenditures", "Purchase Of Property Plant Equipment"])
        interest_row = _get_row(income_stmt, ["Interest Expense", "Interest Expense Non Operating"])

        period_data = AnnualFinancialPeriod(
            fiscal_year=fiscal_year,
            revenue=_safe_get(rev_row, period),
            operating_income=_safe_get(op_inc_row, period),
            net_income=_safe_get(net_inc_row, period),
            eps=_safe_get(eps_row, period),
            total_assets=_safe_get(total_assets_row, period),
            current_assets=_safe_get(curr_assets_row, period),
            current_liabilities=_safe_get(curr_liab_row, period),
            total_debt=_safe_get(total_debt_row, period),
            stockholders_equity=_safe_get(equity_row, period),
            operating_cash_flow=_safe_get(ocf_row, period),
            capex=_safe_get(capex_row, period),
            free_cash_flow=None,  # Computed below
            dividends_paid=None,  # Computed from dividends
        )

        # Compute FCF
        if period_data.operating_cash_flow is not None and period_data.capex is not None:
            period_data.free_cash_flow = period_data.operating_cash_flow + period_data.capex  # capex is negative

        # Dividends for this fiscal year
        if dividends is not None and not dividends.empty:
            # Dividends index is typically DatetimeIndex
            try:
                div_for_year = dividends[dividends.index.year == int(fiscal_year)]
                if not div_for_year.empty:
                    period_data.dividends_paid = -abs(float(div_for_year.sum()))  # Negative = cash outflow
            except (ValueError, TypeError, AttributeError):
                pass

        report.periods.append(period_data)

    # Need at least 2 periods for YoY, 4 for 3Y CAGR
    if len(report.periods) >= 2:
        latest = report.periods[-1]
        previous = report.periods[-2]
        oldest = report.periods[0]

        # EPS YoY growth
        if latest.eps is not None and previous.eps is not None and previous.eps != 0:
            report.eps_yoy_growth = ((latest.eps - previous.eps) / abs(previous.eps)) * 100.0

        # 3Y CAGRs (need 4 periods for 3 years of growth)
        if len(report.periods) >= 4:
            report.revenue_cagr_3y = _compute_cagr(latest.revenue, oldest.revenue, 3)
            report.net_income_cagr_3y = _compute_cagr(latest.net_income, oldest.net_income, 3)
            report.operating_profit_cagr_3y = _compute_cagr(latest.operating_income, oldest.operating_income, 3)

        # Profitability & Capital Efficiency (latest period)
        if latest.revenue and latest.revenue > 0:
            if latest.operating_income is not None:
                report.gross_margin = (latest.operating_income / latest.revenue) * 100.0  # Note: using operating as proxy if gross not available
            if latest.net_income is not None:
                report.net_margin = (latest.net_income / latest.revenue) * 100.0
            if latest.operating_income is not None:
                report.operating_margin = (latest.operating_income / latest.revenue) * 100.0

        # ROE
        if latest.net_income is not None and latest.stockholders_equity is not None and latest.stockholders_equity > 0:
            report.roe = (latest.net_income / latest.stockholders_equity) * 100.0

        # ROCE = EBIT / (Total Assets - Current Liabilities) * 100
        if latest.operating_income is not None and latest.total_assets is not None and latest.current_liabilities is not None:
            capital_employed = latest.total_assets - latest.current_liabilities
            if capital_employed > 0:
                report.roce = (latest.operating_income / capital_employed) * 100.0

        # Cash Flow Quality
        report.latest_fcf = latest.free_cash_flow
        if latest.free_cash_flow is not None and latest.revenue is not None and latest.revenue > 0:
            report.fcf_margin = (latest.free_cash_flow / latest.revenue) * 100.0
        if latest.operating_cash_flow is not None and latest.net_income is not None and latest.net_income != 0:
            report.cash_conversion_ratio = latest.operating_cash_flow / latest.net_income

        # Solvency & Liquidity
        if latest.total_debt is not None and latest.stockholders_equity is not None and latest.stockholders_equity > 0:
            report.debt_to_equity = latest.total_debt / latest.stockholders_equity

        if latest.operating_income is not None and interest_row is not None:
            interest_exp = _safe_get(interest_row, period)
            if interest_exp is not None and interest_exp != 0:
                report.interest_coverage = latest.operating_income / abs(interest_exp)

        if latest.current_assets is not None and latest.current_liabilities is not None and latest.current_liabilities > 0:
            report.current_ratio = latest.current_assets / latest.current_liabilities

        # Net Debt / EBITDA (approximate using operating_income as EBITDA proxy)
        if latest.total_debt is not None and latest.operating_income is not None and latest.operating_income > 0:
            # Simplified: assume cash not available, use total_debt as net_debt proxy
            report.net_debt_to_ebitda = latest.total_debt / latest.operating_income

        # Dividends
        if latest.dividends_paid is not None and latest.net_income is not None and latest.net_income > 0:
            report.dividend_payout_ratio = (abs(latest.dividends_paid) / latest.net_income) * 100.0

        # Consecutive dividend years
        consecutive = 0
        for p in reversed(report.periods):
            if p.dividends_paid is not None and p.dividends_paid < 0:  # Negative = paid
                consecutive += 1
            else:
                break
        report.consecutive_dividend_years = consecutive

    # Detect red flags and strengths
    _detect_signals(report)

    return report


def _detect_signals(report: MultiYearFundamentals) -> None:
    """Populate red_flags and strengths based on computed ratios."""
    _lp_cf = report.periods[-1] if report.periods else None
    if (report.cash_conversion_ratio is not None and report.cash_conversion_ratio < 0.80) or (
        _lp_cf is not None and _lp_cf.operating_cash_flow is not None and _lp_cf.operating_cash_flow <= 0
    ):
        cc_str = f" ({report.cash_conversion_ratio:.2f}x)" if report.cash_conversion_ratio is not None else " (Negative/Zero OCF)"
        report.red_flags.append(f"Low cash conversion{cc_str}")
    _lp_div = report.periods[-1] if report.periods else None
    if (report.dividend_payout_ratio is not None and report.dividend_payout_ratio > 90.0) or (
        _lp_div is not None and abs(_lp_div.dividends_paid or 0) > 0 and (_lp_div.net_income is None or _lp_div.net_income <= 0)
    ):
        payout_str = f" ({report.dividend_payout_ratio:.1f}%)" if report.dividend_payout_ratio is not None else " (Paid during net loss)"
        report.red_flags.append(f"Unsustainable dividend payout{payout_str}")
    _lp = report.periods[-1] if report.periods else None
    if (report.debt_to_equity is not None and report.debt_to_equity > 1.0) or (
        _lp is not None and (_lp.total_debt or 0) > 0 and (_lp.stockholders_equity is None or _lp.stockholders_equity <= 0)
    ):
        report.red_flags.append(f"High leverage (D/E {report.debt_to_equity:.2f}x)" if report.debt_to_equity is not None else "High leverage (Negative Equity)")
    if report.current_ratio is not None and report.current_ratio >= 1.5:
        report.strengths.append(f"Strong liquidity (Current Ratio {report.current_ratio:.2f}x)")
    latest = report.periods[-1] if report.periods else None
    if (report.roe is not None and report.roe < 0) or (
        latest is not None and latest.net_income is not None and latest.net_income < 0
    ):
        report.red_flags.append(f"Negative ROE ({report.roe:.1f}%)" if report.roe is not None else "Negative ROE / Net Loss")
    if not report.periods:
        return

    latest = report.periods[-1]

    # Red flags
    if (latest.net_income is not None and latest.net_income > 0 and
        latest.operating_cash_flow is not None and latest.operating_cash_flow < 0):
        report.red_flags.append("Net income grew while Operating Cash Flow declined")

    if report.cash_conversion_ratio is not None and report.cash_conversion_ratio < 0.80:
        report.red_flags.append("Low cash conversion (< 0.80x)")

    if report.debt_to_equity is not None and report.debt_to_equity > 1.50:
        report.red_flags.append("High leverage (Debt/Equity > 1.50x)")

    if report.interest_coverage is not None and report.interest_coverage < 2.0:
        report.red_flags.append("Weak interest coverage (< 2.0x)")

    if report.dividend_payout_ratio is not None and report.dividend_payout_ratio > 90:
        report.red_flags.append("Unsustainable dividend payout (> 90%)")

    if report.current_ratio is not None and report.current_ratio < 1.0:
        report.red_flags.append("Current ratio below 1.0 (liquidity risk)")

    if report.roe is not None and report.roe < 0:
        report.red_flags.append("Negative ROE")

    if report.net_margin is not None and report.net_margin < 0:
        report.red_flags.append("Negative net margin")

    # Strengths
    if report.roce is not None and report.roce > 18:
        report.strengths.append("Strong ROCE (> 18%)")

    if report.cash_conversion_ratio is not None and report.cash_conversion_ratio >= 1.0:
        report.strengths.append("Healthy free cash flow conversion (>= 1.0x)")

    if report.debt_to_equity is not None and report.debt_to_equity < 0.5:
        report.strengths.append("Conservative balance sheet (Debt/Equity < 0.5x)")

    if report.revenue_cagr_3y is not None and report.revenue_cagr_3y > 12:
        report.strengths.append("Consistent revenue compounding (3Y CAGR > 12%)")

    if report.roe is not None and report.roe > 18:
        report.strengths.append("Strong ROE (> 18%)")

    if report.interest_coverage is not None and report.interest_coverage > 5:
        report.strengths.append("Strong interest coverage (> 5.0x)")

    if report.current_ratio is not None and report.current_ratio > 2.0:
        report.strengths.append("Strong liquidity (Current Ratio > 2.0x)")

    if report.consecutive_dividend_years >= 5:
        report.strengths.append(f"Consistent dividend payer ({report.consecutive_dividend_years}+ years)")


def enrich_financial_ratios(
    ratios: Any,
    report: MultiYearFundamentals,
) -> Any:
    """Backfill missing FinancialRatios fields from MultiYearFundamentals report.

    This ensures analyze_stock_fundamentals() scores NSE/BSE tickers accurately
    even when ticker.info omits fields.

    Args:
        ratios: FinancialRatios object (from api.analytics).
        report: MultiYearFundamentals with computed ratios.

    Returns:
        The same ratios object with None fields backfilled.
    """
    if report is None or not report.periods:
        return ratios

    latest = report.periods[-1]

    # Backfill profitability
    if ratios.roe is None and report.roe is not None:
        ratios.roe = report.roe
    if ratios.operating_margin is None and report.operating_margin is not None:
        ratios.operating_margin = report.operating_margin
    if ratios.net_margin is None and report.net_margin is not None:
        ratios.net_margin = report.net_margin
    if ratios.gross_margin is None and report.gross_margin is not None:
        ratios.gross_margin = report.gross_margin

    # Backfill leverage/liquidity
    if ratios.debt_to_equity is None and report.debt_to_equity is not None:
        ratios.debt_to_equity = report.debt_to_equity
    if ratios.current_ratio is None and report.current_ratio is not None:
        ratios.current_ratio = report.current_ratio
    if ratios.interest_coverage is None and report.interest_coverage is not None:
        ratios.interest_coverage = report.interest_coverage

    # Backfill growth
    if ratios.revenue_growth is None and report.revenue_cagr_3y is not None:
        ratios.revenue_growth = report.revenue_cagr_3y

    # Additional useful backfills
    if hasattr(ratios, "roce") and ratios.roce is None and report.roce is not None:
        ratios.roce = report.roce
    if hasattr(ratios, "fcf_margin") and ratios.fcf_margin is None and report.fcf_margin is not None:
        ratios.fcf_margin = report.fcf_margin
    if hasattr(ratios, "cash_conversion_ratio") and ratios.cash_conversion_ratio is None and report.cash_conversion_ratio is not None:
        ratios.cash_conversion_ratio = report.cash_conversion_ratio
    if hasattr(ratios, "dividend_payout_ratio") and ratios.dividend_payout_ratio is None and report.dividend_payout_ratio is not None:
        ratios.dividend_payout_ratio = report.dividend_payout_ratio

    return ratios


def get_fundamental_report(ticker: str) -> MultiYearFundamentals:
    """Convenience function to fetch multi-year fundamental report for a ticker.

    This is a thin wrapper around extract_multi_year_fundamentals that
    fetches data from yfinance automatically.

    Args:
        ticker: Stock ticker symbol.

    Returns:
        MultiYearFundamentals with up to 4 years of data and computed ratios.
    """
    return extract_multi_year_fundamentals(ticker)


__all__ = [
    "AnnualFinancialPeriod",
    "MultiYearFundamentals",
    "extract_multi_year_fundamentals",
    "enrich_financial_ratios",
    "get_fundamental_report",
]
