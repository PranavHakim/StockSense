"""
Unit tests for the comparator module.

Tests the multi-ticker comparison engine with preloaded_data for offline testing.
"""

from __future__ import annotations

import pandas as pd
import pytest

from api.comparator import (
    ComparisonReport,
    TickerComparisonRow,
    compare_tickers,
    _calculate_returns,
    _calculate_volatility_sharpe,
    _normalize_value,
    _calculate_composite_score,
    _determine_category_leaders,
)
from api.comparator import FundamentalData


# ==================== Fixtures ====================

@pytest.fixture
def sample_history_aapl() -> pd.DataFrame:
    """Create sample price history for AAPL."""
    dates = pd.date_range("2023-01-01", periods=300, freq="D")
    # Simulate price trending up
    prices = [150 + i * 0.5 + (i % 10) * 0.3 for i in range(300)]
    return pd.DataFrame({"Close": prices, "Volume": [1_000_000] * 300}, index=dates)


@pytest.fixture
def sample_history_msft() -> pd.DataFrame:
    """Create sample price history for MSFT."""
    dates = pd.date_range("2023-01-01", periods=300, freq="D")
    # Simulate price trending up faster
    prices = [300 + i * 0.8 + (i % 15) * 0.2 for i in range(300)]
    return pd.DataFrame({"Close": prices, "Volume": [800_000] * 300}, index=dates)


@pytest.fixture
def sample_fundamentals_aapl() -> FundamentalData:
    """Create sample fundamentals for AAPL."""
    return FundamentalData(
        ticker="AAPL",
        market_cap=3_000_000_000_000,
        pe_ratio=28.5,
        pb_ratio=45.2,
        roe=150.0,
        roce=45.0,
        revenue_cagr_3y=8.5,
        fcf_margin=25.0,
        debt_to_equity=1.5,
        dividend_yield=0.5,
    )


@pytest.fixture
def sample_fundamentals_msft() -> FundamentalData:
    """Create sample fundamentals for MSFT."""
    return FundamentalData(
        ticker="MSFT",
        market_cap=2_800_000_000_000,
        pe_ratio=32.0,
        pb_ratio=12.5,
        roe=40.0,
        roce=30.0,
        revenue_cagr_3y=12.0,
        fcf_margin=30.0,
        debt_to_equity=0.8,
        dividend_yield=0.7,
    )


@pytest.fixture
def preloaded_data(
    sample_history_aapl,
    sample_history_msft,
    sample_fundamentals_aapl,
    sample_fundamentals_msft,
) -> dict:
    """Create preloaded data dict for testing."""
    return {
        "AAPL": {"history": sample_history_aapl, "fundamentals": sample_fundamentals_aapl},
        "MSFT": {"history": sample_history_msft, "fundamentals": sample_fundamentals_msft},
    }


# ==================== Helper Tests ====================

class TestCalculateReturns:
    """Tests for _calculate_returns function."""

    def test_calculate_returns_basic(self, sample_history_aapl):
        """Test basic returns calculation."""
        result = _calculate_returns(sample_history_aapl, [21, 63, 252])
        
        assert "return_21d" in result
        assert "return_63d" in result
        assert "return_252d" in result
        assert all(v is not None for v in result.values())
        assert all(isinstance(v, float) for v in result.values())

    def test_calculate_returns_empty(self):
        """Test returns with empty DataFrame."""
        empty_df = pd.DataFrame({"Close": []})
        result = _calculate_returns(empty_df, [21])
        assert result["return_21d"] is None

    def test_calculate_returns_insufficient_data(self):
        """Test returns with insufficient data."""
        df = pd.DataFrame({"Close": [100, 101]}, index=pd.date_range("2023-01-01", periods=2))
        result = _calculate_returns(df, [21])
        assert result["return_21d"] is None


class TestCalculateVolatilitySharpe:
    """Tests for _calculate_volatility_sharpe function."""

    def test_calculate_volatility_sharpe_basic(self, sample_history_aapl):
        """Test volatility and Sharpe calculation."""
        vol, sharpe = _calculate_volatility_sharpe(sample_history_aapl)
        
        assert vol is not None
        assert sharpe is not None
        assert isinstance(vol, float)
        assert isinstance(sharpe, float)
        assert vol > 0

    def test_calculate_volatility_sharpe_empty(self):
        """Test with empty DataFrame."""
        empty_df = pd.DataFrame({"Close": []})
        vol, sharpe = _calculate_volatility_sharpe(empty_df)
        assert vol is None
        assert sharpe is None

    def test_calculate_volatility_sharpe_insufficient(self):
        """Test with insufficient data."""
        df = pd.DataFrame({"Close": [100] * 10}, index=pd.date_range("2023-01-01", periods=10))
        vol, sharpe = _calculate_volatility_sharpe(df)
        assert vol is None
        assert sharpe is None


class TestNormalizeValue:
    """Tests for _normalize_value function."""

    def test_normalize_higher_better(self):
        """Test normalization for higher-is-better metrics."""
        all_values = [10, 20, 30, 40, 50]
        # Value at median should give ~50
        result = _normalize_value(30, "return_1y", all_values)
        assert result == 50.0

        # Highest value should give 100
        result = _normalize_value(50, "return_1y", all_values)
        assert result == 100.0

        # Lowest value should give 0
        result = _normalize_value(10, "return_1y", all_values)
        assert result == 0.0

    def test_normalize_lower_better(self):
        """Test normalization for lower-is-better metrics."""
        all_values = [10, 20, 30, 40, 50]
        # Value at median should give ~50 (lower is better, so 30 -> 50)
        result = _normalize_value(30, "pe_ratio", all_values)
        assert result == 50.0

        # Lowest value should give 100 (best)
        result = _normalize_value(10, "pe_ratio", all_values)
        assert result == 100.0

        # Highest value should give 0 (worst)
        result = _normalize_value(50, "pe_ratio", all_values)
        assert result == 0.0

    def test_normalize_none_value(self):
        """Test normalization with None value."""
        all_values = [10, 20, 30]
        result = _normalize_value(None, "return_1y", all_values)
        assert result is None

    def test_normalize_single_value(self):
        """Test normalization with single valid value."""
        all_values = [25, None, None]
        result = _normalize_value(25, "return_1y", all_values)
        assert result == 50.0  # Neutral when no comparison possible

    def test_normalize_all_same(self):
        """Test normalization when all values are the same."""
        all_values = [25, 25, 25]
        result = _normalize_value(25, "return_1y", all_values)
        assert result == 50.0


class TestCalculateCompositeScore:
    """Tests for _calculate_composite_score function."""

    def test_composite_score_basic(self, preloaded_data):
        """Test composite score calculation."""
        # Create comparison rows
        rows = [
            TickerComparisonRow(
                ticker="AAPL",
                return_1m=5.0, return_3m=15.0, return_1y=30.0,
                volatility=20.0, sharpe_ratio=1.5,
                pe_ratio=28.0, pb_ratio=45.0,
                roe=150.0, roce=45.0, revenue_cagr_3y=8.5, fcf_margin=25.0,
                debt_to_equity=1.5, dividend_yield=0.5,
            ),
            TickerComparisonRow(
                ticker="MSFT",
                return_1m=6.0, return_3m=18.0, return_1y=35.0,
                volatility=18.0, sharpe_ratio=1.8,
                pe_ratio=32.0, pb_ratio=12.0,
                roe=40.0, roce=30.0, revenue_cagr_3y=12.0, fcf_margin=30.0,
                debt_to_equity=0.8, dividend_yield=0.7,
            ),
        ]

        score_aapl = _calculate_composite_score(rows[0], rows)
        score_msft = _calculate_composite_score(rows[1], rows)

        assert 0 <= score_aapl <= 100
        assert 0 <= score_msft <= 100
        assert isinstance(score_aapl, float)
        assert isinstance(score_msft, float)

    def test_composite_score_all_none(self):
        """Test composite score with all None values."""
        rows = [
            TickerComparisonRow(ticker="AAPL"),
            TickerComparisonRow(ticker="MSFT"),
        ]
        score = _calculate_composite_score(rows[0], rows)
        assert score == 50.0  # Should default to neutral


class TestDetermineCategoryLeaders:
    """Tests for _determine_category_leaders function."""

    def test_leaders_basic(self):
        """Test leader determination."""
        rows = [
            TickerComparisonRow(
                ticker="AAPL",
                return_1y=30.0,
                volatility=20.0,
                pe_ratio=28.0,
                roe=150.0,
                composite_score=75.0,
            ),
            TickerComparisonRow(
                ticker="MSFT",
                return_1y=35.0,
                volatility=18.0,
                pe_ratio=32.0,
                roe=40.0,
                composite_score=80.0,
            ),
        ]

        leaders = _determine_category_leaders(rows)

        # MSFT has higher return_1y (higher better)
        assert leaders["return_1y"] == "MSFT"
        # MSFT has lower volatility (lower better)
        assert leaders["volatility"] == "MSFT"
        # AAPL has lower P/E (lower better)
        assert leaders["pe_ratio"] == "AAPL"
        # AAPL has higher ROE (higher better)
        assert leaders["roe"] == "AAPL"
        # MSFT has higher composite
        assert leaders["composite_score"] == "MSFT"

    def test_leaders_with_none(self):
        """Test leader determination with None values."""
        rows = [
            TickerComparisonRow(ticker="AAPL", return_1y=30.0),
            TickerComparisonRow(ticker="MSFT", return_1y=None),
        ]

        leaders = _determine_category_leaders(rows)
        assert leaders["return_1y"] == "AAPL"


# ==================== Main compare_tickers Tests ====================

class TestCompareTickers:
    """Tests for compare_tickers function."""

    def test_compare_tickers_preloaded(self, preloaded_data):
        """Test compare_tickers with preloaded data."""
        report = compare_tickers(["AAPL", "MSFT"], period="1y", preloaded_data=preloaded_data)

        assert isinstance(report, ComparisonReport)
        assert report.tickers == ["AAPL", "MSFT"]
        assert len(report.rows) == 2
        assert report.period == "1y"
        assert report.category_leaders is not None

        # Check rows have data
        for row in report.rows:
            assert row.ticker in ["AAPL", "MSFT"]
            assert row.current_price is not None
            assert row.composite_score is not None
            assert 0 <= row.composite_score <= 100

    def test_compare_tickers_invalid_count_too_few(self):
        """Test compare_tickers with too few tickers."""
        with pytest.raises(ValueError, match="2 to 6"):
            compare_tickers(["AAPL"])

    def test_compare_tickers_invalid_count_too_many(self):
        """Test compare_tickers with too many tickers."""
        with pytest.raises(ValueError, match="2 to 6"):
            compare_tickers(["AAPL", "MSFT", "GOOGL", "TSLA", "NVDA", "AMZN", "META"])

    def test_compare_tickers_case_insensitive(self, preloaded_data):
        """Test compare_tickers handles case insensitivity."""
        report = compare_tickers(["aapl", "msft"], preloaded_data=preloaded_data)
        assert report.tickers == ["AAPL", "MSFT"]

    def test_compare_tickers_report_serialization(self, preloaded_data):
        """Test ComparisonReport serialization."""
        report = compare_tickers(["AAPL", "MSFT"], preloaded_data=preloaded_data)
        
        # Test to_dict
        data = report.to_dict()
        assert "tickers" in data
        assert "rows" in data
        assert "generated_at" in data
        assert "period" in data
        assert "category_leaders" in data
        assert len(data["rows"]) == 2

        # Test from_dict
        restored = ComparisonReport.from_dict(data)
        assert restored.tickers == report.tickers
        assert len(restored.rows) == len(report.rows)
        assert restored.period == report.period

    def test_compare_tickers_row_serialization(self, preloaded_data):
        """Test TickerComparisonRow serialization."""
        report = compare_tickers(["AAPL", "MSFT"], preloaded_data=preloaded_data)
        
        for row in report.rows:
            data = row.to_dict()
            assert data["ticker"] == row.ticker
            
            restored = TickerComparisonRow.from_dict(data)
            assert restored.ticker == row.ticker
            assert restored.composite_score == row.composite_score

    def test_compare_tickers_different_periods(self, preloaded_data):
        """Test compare_tickers with different periods."""
        for period in ["1mo", "3mo", "1y", "max"]:
            report = compare_tickers(["AAPL", "MSFT"], period=period, preloaded_data=preloaded_data)
            assert report.period == period
            assert len(report.rows) == 2

    def test_compare_tickers_leaders_present(self, preloaded_data):
        """Test that category leaders are determined."""
        report = compare_tickers(["AAPL", "MSFT"], preloaded_data=preloaded_data)
        
        assert "composite_score" in report.category_leaders
        assert report.category_leaders["composite_score"] in ["AAPL", "MSFT"]


# ==================== Edge Cases ====================

class TestEdgeCases:
    """Edge case tests."""

    def test_preloaded_data_missing_fundamentals(self, sample_history_aapl, sample_history_msft):
        """Test with missing fundamentals in preloaded data."""
        preloaded = {
            "AAPL": {"history": sample_history_aapl, "fundamentals": None},
            "MSFT": {"history": sample_history_msft, "fundamentals": None},
        }
        report = compare_tickers(["AAPL", "MSFT"], preloaded_data=preloaded)
        
        assert len(report.rows) == 2
        # Fundamentals should be None
        for row in report.rows:
            assert row.pe_ratio is None
            assert row.roe is None

    def test_preloaded_data_missing_history(self, sample_fundamentals_aapl, sample_fundamentals_msft):
        """Test with missing history in preloaded data."""
        preloaded = {
            "AAPL": {"history": None, "fundamentals": sample_fundamentals_aapl},
            "MSFT": {"history": None, "fundamentals": sample_fundamentals_msft},
        }
        report = compare_tickers(["AAPL", "MSFT"], preloaded_data=preloaded)
        
        assert len(report.rows) == 2
        # Price data should be None
        for row in report.rows:
            assert row.current_price is None
            assert row.return_1m is None
            assert row.volatility is None
            # But fundamentals should be present
            assert row.pe_ratio is not None
            assert row.roe is not None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])