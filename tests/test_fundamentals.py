"""Unit tests for the Multi-Year Fundamentals & Enrichment Engine."""

from __future__ import annotations

import pandas as pd
import pytest

from api.fundamentals import (
    AnnualFinancialPeriod,
    MultiYearFundamentals,
    extract_multi_year_fundamentals,
    enrich_financial_ratios,
)


def _make_mock_dataframes() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, pd.Series]:
    """Create realistic mock DataFrames for 4 fiscal years (2021-2024)."""
    
    # Period columns (Timestamps for year-end)
    periods = pd.to_datetime(["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"])
    
    # Income Statement
    income_data = {
        "Total Revenue": [1_000_00, 1_200_00, 1_440_00, 1_728_00],  # 20% CAGR
        "Operating Income": [150_00, 180_00, 220_00, 270_00],        # growing
        "Net Income": [100_00, 120_00, 150_00, 180_00],               # growing
        "Diluted EPS": [10.0, 12.0, 15.0, 18.0],                     # growing
        "Interest Expense": [10_00, 12_00, 14_00, 16_00],
    }
    income_stmt = pd.DataFrame(income_data, index=periods).T
    
    # Balance Sheet
    balance_data = {
        "Total Assets": [2_000_00, 2_200_00, 2_500_00, 2_800_00],
        "Current Assets": [800_00, 900_00, 1_000_00, 1_100_00],
        "Current Liabilities": [400_00, 450_00, 500_00, 550_00],
        "Total Debt": [300_00, 320_00, 330_00, 340_00],
        "Stockholders Equity": [1_200_00, 1_350_00, 1_550_00, 1_800_00],
    }
    balance_sheet = pd.DataFrame(balance_data, index=periods).T
    
    # Cash Flow
    cashflow_data = {
        "Operating Cash Flow": [130_00, 160_00, 200_00, 240_00],
        "Capital Expenditure": [-30_00, -35_00, -40_00, -45_00],  # Negative = cash outflow
        "Cash Flow From Continuing Operating Activities": [130_00, 160_00, 200_00, 240_00],
    }
    cashflow = pd.DataFrame(cashflow_data, index=periods).T
    
    # Dividends (yearly)
    div_dates = pd.to_datetime(["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"])
    dividends = pd.Series([20_00, 25_00, 30_00, 35_00], index=div_dates)
    
    return income_stmt, balance_sheet, cashflow, dividends


def test_extract_multi_year_fundamentals_basic():
    """Test basic extraction and computation from mock DataFrames."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    assert isinstance(report, MultiYearFundamentals)
    assert report.ticker == "TEST.NS"
    assert len(report.periods) == 4
    
    # Check periods are ordered oldest -> newest
    assert report.periods[0].fiscal_year == "2021"
    assert report.periods[1].fiscal_year == "2022"
    assert report.periods[2].fiscal_year == "2023"
    assert report.periods[3].fiscal_year == "2024"
    
    # Check revenue values
    assert report.periods[0].revenue == 1_000_00
    assert report.periods[3].revenue == 1_728_00


def test_revenue_cagr_3y():
    """Test 3-year CAGR calculation for revenue (20% growth)."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Revenue: 1000 -> 1728 over 3 years = (1728/1000)^(1/3) - 1 = 20%
    assert report.revenue_cagr_3y is not None
    assert abs(report.revenue_cagr_3y - 20.0) < 0.1  # ~20%


def test_net_income_cagr_3y():
    """Test 3-year CAGR for net income."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Net Income: 100 -> 180 over 3 years = (180/100)^(1/3) - 1 ≈ 21.6%
    assert report.net_income_cagr_3y is not None
    assert abs(report.net_income_cagr_3y - 21.6) < 0.5


def test_eps_yoy_growth():
    """Test year-over-year EPS growth."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # EPS: 15 -> 18 = 20% YoY
    assert report.eps_yoy_growth is not None
    assert abs(report.eps_yoy_growth - 20.0) < 0.1


def test_roe_calculation():
    """Test ROE = Net Income / Stockholders Equity * 100."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Net Income 180 / Equity 1800 * 100 = 10%
    assert report.roe is not None
    assert abs(report.roe - 10.0) < 0.1


def test_roce_calculation():
    """Test ROCE = EBIT / (Total Assets - Current Liabilities) * 100."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Operating Income 270 / (2800 - 550) * 100 = 270 / 2250 * 100 = 12%
    assert report.roce is not None
    assert abs(report.roce - 12.0) < 0.1


def test_fcf_calculation():
    """Test FCF = Operating Cash Flow + CapEx."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: OCF 240 + CapEx (-45) = 195
    assert report.latest_fcf is not None
    assert report.latest_fcf == 195_00


def test_fcf_margin():
    """Test FCF margin = FCF / Revenue * 100."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: FCF 195 / Revenue 1728 * 100 ≈ 11.3%
    assert report.fcf_margin is not None
    assert abs(report.fcf_margin - 11.3) < 0.2


def test_cash_conversion_ratio():
    """Test Cash Conversion Ratio = Operating Cash Flow / Net Income."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: OCF 240 / Net Income 180 = 1.33x
    assert report.cash_conversion_ratio is not None
    assert abs(report.cash_conversion_ratio - 1.33) < 0.02


def test_debt_to_equity():
    """Test Debt/Equity ratio."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Debt 340 / Equity 1800 = 0.189
    assert report.debt_to_equity is not None
    assert abs(report.debt_to_equity - 0.189) < 0.01


def test_interest_coverage():
    """Test Interest Coverage = EBIT / abs(Interest Expense)."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Operating Income 270 / Interest 16 = 16.875x
    assert report.interest_coverage is not None
    assert abs(report.interest_coverage - 16.875) < 0.1


def test_current_ratio():
    """Test Current Ratio = Current Assets / Current Liabilities."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Current Assets 1100 / Current Liabilities 550 = 2.0
    assert report.current_ratio is not None
    assert abs(report.current_ratio - 2.0) < 0.01


def test_dividend_payout_ratio():
    """Test Dividend Payout Ratio = abs(Dividends Paid) / Net Income * 100."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Latest: Dividends 35 / Net Income 180 * 100 = 19.4%
    assert report.dividend_payout_ratio is not None
    assert abs(report.dividend_payout_ratio - 19.44) < 0.1


def test_consecutive_dividend_years():
    """Test consecutive dividend years count."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # All 4 years have dividends
    assert report.consecutive_dividend_years == 4


def test_strengths_detection():
    """Test strength signals are detected correctly."""
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Should detect: Conservative balance sheet (D/E < 0.5), 
    # Strong interest coverage (> 5x), Strong liquidity (Current Ratio > 2.0)
    strengths = report.strengths
    assert any("Conservative balance sheet" in s for s in strengths)
    assert any("Strong interest coverage" in s for s in strengths)
    assert any("Strong liquidity" in s for s in strengths)


def test_red_flags_detection():
    """Test red flag signals are detected correctly."""
    # Create data that triggers red flags
    periods = pd.to_datetime(["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"])
    
    income_data = {
        "Total Revenue": [1_000_00, 1_000_00, 1_000_00, 1_000_00],
        "Operating Income": [-50_00, -50_00, -50_00, -50_00],  # Negative!
        "Net Income": [-50_00, -50_00, -50_00, -50_00],  # Negative!
        "Diluted EPS": [-5.0, -5.0, -5.0, -5.0],
        "Interest Expense": [100_00, 100_00, 100_00, 100_00],  # High interest
    }
    income_stmt = pd.DataFrame(income_data, index=periods).T
    
    balance_data = {
        "Total Assets": [500_00, 500_00, 500_00, 500_00],
        "Current Assets": [100_00, 100_00, 100_00, 100_00],
        "Current Liabilities": [200_00, 200_00, 200_00, 200_00],  # Current ratio < 1
        "Total Debt": [1000_00, 1000_00, 1000_00, 1000_00],  # High debt
        "Stockholders Equity": [-500_00, -500_00, -500_00, -500_00],  # Negative equity
    }
    balance_sheet = pd.DataFrame(balance_data, index=periods).T
    
    cashflow_data = {
        "Operating Cash Flow": [-60_00, -60_00, -60_00, -60_00],  # Negative OCF
        "Capital Expenditure": [-10_00, -10_00, -10_00, -10_00],
    }
    cashflow = pd.DataFrame(cashflow_data, index=periods).T
    
    div_dates = pd.to_datetime(["2021-03-31", "2022-03-31", "2023-03-31", "2024-03-31"])
    dividends = pd.Series([200_00, 200_00, 200_00, 200_00], index=div_dates)  # High payout
    
    report = extract_multi_year_fundamentals(
        "BAD.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    red_flags = report.red_flags
    assert any("Negative ROE" in r for r in red_flags)
    assert any("Negative net margin" in r for r in red_flags)
    assert any("Current ratio below 1.0" in r for r in red_flags)
    assert any("High leverage" in r for r in red_flags)
    assert any("Weak interest coverage" in r for r in red_flags)
    assert any("Unsustainable dividend payout" in r for r in red_flags)
    assert any("Low cash conversion" in r for r in red_flags)


def test_enrich_financial_ratios_backfill():
    """Test enrich_financial_ratios backfills None fields."""
    from api.analytics import FinancialRatios
    
    # Create a ratios object with some None fields
    ratios = FinancialRatios(
        pe_ratio=20.0,
        roe=None,  # Missing
        operating_margin=None,  # Missing
        net_margin=None,  # Missing
        debt_to_equity=None,  # Missing
        current_ratio=None,  # Missing
        revenue_growth=None,  # Missing
        gross_margin=30.0,  # Present
    )
    
    # Create a report with computed values
    income_stmt, balance_sheet, cashflow, dividends = _make_mock_dataframes()
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=dividends,
    )
    
    # Backfill
    enriched = enrich_financial_ratios(ratios, report)
    
    # Check backfilled values
    assert enriched.roe is not None
    assert abs(enriched.roe - 10.0) < 0.1
    
    assert enriched.operating_margin is not None
    assert enriched.net_margin is not None
    
    assert enriched.debt_to_equity is not None
    assert abs(enriched.debt_to_equity - 0.189) < 0.01
    
    assert enriched.current_ratio is not None
    assert abs(enriched.current_ratio - 2.0) < 0.01
    
    assert enriched.revenue_growth is not None
    assert abs(enriched.revenue_growth - 20.0) < 0.1
    
    # Original value should be preserved
    assert enriched.gross_margin == 30.0
    assert enriched.pe_ratio == 20.0


def test_enrich_financial_ratios_none_report():
    """Test enrich_financial_ratios handles None report gracefully."""
    from api.analytics import FinancialRatios
    
    ratios = FinancialRatios(roe=15.0)
    enriched = enrich_financial_ratios(ratios, None)
    assert enriched.roe == 15.0
    
    # Empty report
    empty_report = MultiYearFundamentals(ticker="TEST.NS", periods=[])
    enriched = enrich_financial_ratios(ratios, empty_report)
    assert enriched.roe == 15.0


def test_graceful_handling_missing_rows():
    """Test graceful handling when DataFrame rows are missing."""
    periods = pd.to_datetime(["2022-03-31", "2023-03-31", "2024-03-31"])
    
    # Missing many rows
    income_data = {
        "Total Revenue": [1_000_00, 1_200_00, 1_440_00],
    }
    income_stmt = pd.DataFrame(income_data, index=periods).T
    
    balance_data = {
        "Total Assets": [2_000_00, 2_200_00, 2_500_00],
    }
    balance_sheet = pd.DataFrame(balance_data, index=periods).T
    
    cashflow_data = {
        "Operating Cash Flow": [130_00, 160_00, 200_00],
    }
    cashflow = pd.DataFrame(cashflow_data, index=periods).T
    
    # Should not crash, just produce None for missing computations
    report = extract_multi_year_fundamentals(
        "TEST.NS",
        income_stmt=income_stmt,
        balance_sheet=balance_sheet,
        cashflow=cashflow,
        dividends=None,
    )
    
    assert isinstance(report, MultiYearFundamentals)
    assert len(report.periods) == 3
    # Most ratios will be None due to missing data
    assert report.roe is None  # No net income, no equity
    assert report.debt_to_equity is None  # No debt, no equity


def test_cagr_edge_cases():
    """Test CAGR computation handles edge cases."""
    from api.fundamentals import _compute_cagr
    
    # Normal case
    assert abs(_compute_cagr(200, 100, 3) - 26.0) < 0.1
    
    # Zero oldest
    assert _compute_cagr(100, 0, 3) is None
    
    # Zero latest
    assert _compute_cagr(0, 100, 3) is None
    
    # Negative values
    assert _compute_cagr(-100, 100, 3) is None
    assert _compute_cagr(100, -100, 3) is None
    
    # Years < 1
    assert _compute_cagr(200, 100, 0) is None
    
    # None values
    assert _compute_cagr(None, 100, 3) is None
    assert _compute_cagr(200, None, 3) is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])