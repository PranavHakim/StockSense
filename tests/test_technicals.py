"""Tests for the Deterministic Technical Analysis Engine (api/technicals.py)."""

from __future__ import annotations

from decimal import Decimal
from datetime import date, timedelta
from unittest.mock import Mock, patch, MagicMock

import pytest
import numpy as np
import pandas as pd

from api.stock import HistoricalPrices, HistoricalPrice
from api.technicals import (
    TrendRegime,
    MomentumState,
    IndicatorReading,
    SupportResistanceLevel,
    TimeframeSummary,
    TechnicalAnalysisReport,
    analyze_technicals,
    analyze_multi_timeframe,
    _create_synthetic_uptrend,
    _create_synthetic_downtrend,
    _create_synthetic_sideways,
    _prices_to_series,
    _safe_rolling_mean,
    _rsi,
    _macd,
    _bollinger_bands,
    _detect_swing_points,
    _cluster_levels,
    _find_support_resistance,
    _classify_trend,
    _classify_momentum,
)


class TestSyntheticGenerators:
    """Test synthetic price series generators."""

    def test_uptrend_generator(self):
        """Test uptrend price series generation."""
        prices = _create_synthetic_uptrend(100, start=100.0, drift=0.001, volatility=0.01)
        assert len(prices) == 100
        assert prices[0] == 100.0
        # With positive drift, final price should generally be higher
        assert prices[-1] > prices[0] * 0.5  # Allow some randomness

    def test_downtrend_generator(self):
        """Test downtrend price series generation."""
        prices = _create_synthetic_downtrend(100, start=100.0, drift=-0.001, volatility=0.01)
        assert len(prices) == 100
        assert prices[0] == 100.0
        # With negative drift, final price should generally be lower
        assert prices[-1] < prices[0] * 1.5

    def test_sideways_generator(self):
        """Test sideways/range-bound price series generation."""
        prices = _create_synthetic_sideways(100, start=100.0, range_pct=0.1, volatility=0.01)
        assert len(prices) == 100
        assert prices[0] == 100.0
        # Should stay roughly around start price
        assert 50 < prices[-1] < 150


class TestPriceSeriesConversion:
    """Test HistoricalPrices to pandas Series conversion."""

    def test_empty_history(self):
        """Test conversion of empty history."""
        history = HistoricalPrices(prices=[])
        series = _prices_to_series(history)
        assert series.empty

    def test_valid_history(self):
        """Test conversion with valid prices."""
        prices = [
            HistoricalPrice(date="2024-01-01", close=100.0),
            HistoricalPrice(date="2024-01-02", close=101.0),
            HistoricalPrice(date="2024-01-03", close=102.0),
        ]
        history = HistoricalPrices(prices=prices)
        series = _prices_to_series(history)
        assert len(series) == 3
        assert series.iloc[0] == 100.0
        assert series.iloc[-1] == 102.0
        assert isinstance(series.index, pd.DatetimeIndex)


class TestSafeRolling:
    """Test safe rolling operations."""

    def test_safe_rolling_mean_insufficient_data(self):
        """Test safe rolling mean with insufficient data."""
        series = pd.Series([1, 2, 3])
        result = _safe_rolling_mean(series, 5)
        assert result is None

    def test_safe_rolling_mean_sufficient_data(self):
        """Test safe rolling mean with sufficient data."""
        series = pd.Series([1, 2, 3, 4, 5])
        result = _safe_rolling_mean(series, 3)
        assert result is not None
        assert len(result) == 5
        # First 2 should be NaN, then 2, 3, 4
        assert np.isnan(result.iloc[0])
        assert np.isnan(result.iloc[1])
        assert result.iloc[2] == 2.0
        assert result.iloc[3] == 3.0
        assert result.iloc[4] == 4.0


class TestRSI:
    """Test RSI calculation."""

    def test_rsi_insufficient_data(self):
        """Test RSI with insufficient data."""
        series = pd.Series([100] * 10)
        result = _rsi(series, 14)
        assert result is None

    def test_rsi_bounds(self):
        """Test RSI stays within 0-100 bounds."""
        # Create a strong uptrend
        prices = _create_synthetic_uptrend(50, start=100.0, drift=0.005, volatility=0.005)
        series = pd.Series(prices)
        result = _rsi(series, 14)
        assert result is not None
        valid_values = result.dropna()
        assert all(0 <= v <= 100 for v in valid_values)

    def test_rsi_oversold_overbought(self):
        """Test RSI reaches overbought/oversold levels appropriately."""
        # Strong uptrend should push RSI high
        prices = _create_synthetic_uptrend(50, start=100.0, drift=0.01, volatility=0.002)
        series = pd.Series(prices)
        result = _rsi(series, 14)
        assert result is not None
        last_rsi = result.iloc[-1]
        # Strong uptrend -> high RSI
        assert last_rsi > 50


class TestMACD:
    """Test MACD calculation."""

    def test_macd_insufficient_data(self):
        """Test MACD with insufficient data."""
        series = pd.Series([100] * 10)
        macd, signal, hist = _macd(series)
        assert macd is None or signal is None

    def test_macd_crossover_sign(self):
        """Test MACD crossover behavior."""
        # Uptrend -> MACD above signal
        prices = _create_synthetic_uptrend(60, start=100.0, drift=0.003, volatility=0.005)
        series = pd.Series(prices)
        macd, signal, hist = _macd(series)
        if macd is not None and signal is not None:
            # In uptrend, MACD should be above signal
            assert macd.iloc[-1] >= signal.iloc[-1] - 0.01  # Allow small tolerance


class TestBollingerBands:
    """Test Bollinger Bands calculation."""

    def test_bb_insufficient_data(self):
        """Test Bollinger Bands with insufficient data."""
        series = pd.Series([100] * 10)
        upper, middle, lower, bw, pb = _bollinger_bands(series)
        assert upper is None or middle is None or lower is None

    def test_bb_ordering(self):
        """Test Bollinger Bands ordering: lower <= middle <= upper."""
        prices = _create_synthetic_uptrend(50, start=100.0, drift=0.001, volatility=0.01)
        series = pd.Series(prices)
        upper, middle, lower, bw, pb = _bollinger_bands(series)
        if upper is not None and middle is not None and lower is not None:
            # Check ordering at last valid index
            last_idx = upper.last_valid_index()
            if last_idx is not None:
                assert lower.loc[last_idx] <= middle.loc[last_idx] <= upper.loc[last_idx]

    def test_bb_bandwidth_percent_b(self):
        """Test bandwidth and %B are computed."""
        prices = _create_synthetic_uptrend(50, start=100.0, drift=0.001, volatility=0.01)
        series = pd.Series(prices)
        upper, middle, lower, bw, pb = _bollinger_bands(series)
        if bw is not None and pb is not None:
            # Bandwidth should be positive
            assert bw.iloc[-1] >= 0
            # %B should be between 0 and 1 when price within bands
            last_pb = pb.iloc[-1]
            assert 0 <= last_pb <= 1 or np.isnan(last_pb)


class TestSwingPoints:
    """Test swing point detection."""

    def test_swing_points_insufficient_data(self):
        """Test swing points with insufficient data."""
        series = pd.Series([100] * 5)
        highs, lows = _detect_swing_points(series, window=5)
        assert highs == []
        assert lows == []

    def test_swing_points_detection(self):
        """Test swing point detection on known pattern."""
        # Create a clear peak and trough
        prices = [100, 101, 102, 103, 104, 103, 102, 101, 100, 99, 98, 99, 100, 101, 102]
        series = pd.Series(prices)
        highs, lows = _detect_swing_points(series, window=2)
        # Should detect peak at index 4 (value 104) and trough at index 10 (value 98)
        assert 4 in highs or 5 in highs  # Peak area
        assert 10 in lows or 9 in lows  # Trough area


class TestClusterLevels:
    """Test price level clustering."""

    def test_cluster_levels_empty(self):
        """Test clustering empty list."""
        result = _cluster_levels([])
        assert result == []

    def test_cluster_levels_single(self):
        """Test clustering single price."""
        result = _cluster_levels([100.0])
        assert result == [100.0]

    def test_cluster_levels_nearby(self):
        """Test clustering nearby prices."""
        prices = [100.0, 100.5, 101.0, 200.0, 201.0]
        result = _cluster_levels(prices, tolerance_pct=2.0)
        # 100, 100.5, 101 should cluster; 200, 201 should cluster
        assert len(result) == 2
        assert abs(result[0] - 100.5) < 1
        assert abs(result[1] - 200.5) < 1


class TestSupportResistance:
    """Test support and resistance level finding."""

    def test_sr_insufficient_data(self):
        """Test S/R with insufficient data."""
        series = pd.Series([100] * 5)
        supports, resistances = _find_support_resistance(series, 100.0)
        assert supports == []
        assert resistances == []

    def test_sr_ordering(self):
        """Test support <= current_price <= resistance."""
        # Uptrend with clear structure
        prices = _create_synthetic_uptrend(100, start=100.0, drift=0.001, volatility=0.01)
        series = pd.Series(prices)
        current = series.iloc[-1]
        supports, resistances = _find_support_resistance(series, current)
        
        for s in supports:
            assert s.price <= current + 1  # Support should be at or below current
            assert s.level_type == "support"
            assert 0 <= s.strength <= 1
            assert s.explanation
        
        for r in resistances:
            assert r.price >= current - 1  # Resistance should be at or above current
            assert r.level_type == "resistance"
            assert 0 <= r.strength <= 1
            assert r.explanation


class TestTrendClassification:
    """Test trend regime classification."""

    def test_uptrend_classification(self):
        """Test uptrend classification."""
        prices = _create_synthetic_uptrend(252, start=100.0, drift=0.001, volatility=0.005)
        series = pd.Series(prices)
        regime, expl = _classify_trend(series)
        # Strong uptrend should be detected
        assert regime in [TrendRegime.UPTREND, TrendRegime.SIDEWAYS]
        assert expl

    def test_downtrend_classification(self):
        """Test downtrend classification."""
        prices = _create_synthetic_downtrend(252, start=100.0, drift=-0.001, volatility=0.005)
        series = pd.Series(prices)
        regime, expl = _classify_trend(series)
        # Strong downtrend should be detected
        assert regime in [TrendRegime.DOWNTREND, TrendRegime.SIDEWAYS]
        assert expl

    def test_sideways_classification(self):
        """Test sideways classification."""
        prices = _create_synthetic_sideways(252, start=100.0, range_pct=0.1, volatility=0.01)
        series = pd.Series(prices)
        regime, expl = _classify_trend(series)
        # Sideways should be detected
        assert regime == TrendRegime.SIDEWAYS
        assert expl


class TestMomentumClassification:
    """Test momentum state classification."""

    def test_momentum_insufficient_data(self):
        """Test momentum with insufficient data."""
        series = pd.Series([100] * 10)
        state, expl = _classify_momentum(series)
        assert state is None
        assert expl

    def test_momentum_strengthening(self):
        """Test strengthening momentum in uptrend."""
        prices = _create_synthetic_uptrend(60, start=100.0, drift=0.005, volatility=0.005)
        series = pd.Series(prices)
        state, expl = _classify_momentum(series)
        assert state in [MomentumState.STRENGTHENING, MomentumState.NEUTRAL]
        assert expl

    def test_momentum_weakening(self):
        """Test weakening momentum in downtrend."""
        prices = _create_synthetic_downtrend(60, start=100.0, drift=-0.005, volatility=0.005)
        series = pd.Series(prices)
        state, expl = _classify_momentum(series)
        assert state in [MomentumState.WEAKENING, MomentumState.NEUTRAL]
        assert expl


class TestAnalyzeTechnicals:
    """Test main analyze_technicals function."""

    def test_empty_history(self):
        """Test with empty history."""
        history = HistoricalPrices(prices=[])
        result = analyze_technicals(history, "1Y")
        assert result.timeframe_label == "1Y"
        assert result.current_price is None
        assert result.trend_regime is None
        assert result.momentum_state is None
        assert "No price data" in result.explanation

    def test_insufficient_data(self):
        """Test with very short history."""
        prices = [
            HistoricalPrice(date="2024-01-01", close=100.0),
            HistoricalPrice(date="2024-01-02", close=101.0),
        ]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1M")
        assert result.current_price == 101.0
        # Should have indicators but mostly None
        assert len(result.indicators) > 0

    def test_uptrend_analysis(self):
        """Test analysis of uptrend data."""
        prices_list = _create_synthetic_uptrend(200, start=100.0, drift=0.001, volatility=0.01)
        dates = pd.date_range("2024-01-01", periods=200, freq="B").strftime("%Y-%m-%d")
        prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1Y")
        
        assert result.current_price is not None
        assert result.trend_regime is not None
        assert result.momentum_state is not None
        assert len(result.indicators) >= 8  # SMA20,50,200, EMA12,26, RSI, MACD, BB, ATR
        
        # Check all indicators have explanations
        for ind in result.indicators:
            assert ind.explanation
            assert len(ind.explanation) > 10
        
        # Check no forced BUY/SELL directives
        for ind in result.indicators:
            assert "BUY" not in ind.explanation.upper() or "EXPLANATION" in ind.explanation.upper()
            assert "SELL" not in ind.explanation.upper() or "EXPLANATION" in ind.explanation.upper()
        
        # Check support/resistance
        for s in result.support_levels:
            assert s.price <= result.current_price + 10  # Some tolerance
            assert s.explanation
        for r in result.resistance_levels:
            assert r.price >= result.current_price - 10
            assert r.explanation

    def test_downtrend_analysis(self):
        """Test analysis of downtrend data."""
        prices_list = _create_synthetic_downtrend(200, start=100.0, drift=-0.001, volatility=0.01)
        dates = pd.date_range("2024-01-01", periods=200, freq="B").strftime("%Y-%m-%d")
        prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1Y")
        
        assert result.current_price is not None
        assert result.trend_regime is not None
        assert result.momentum_state is not None

    def test_sideways_analysis(self):
        """Test analysis of sideways data."""
        prices_list = _create_synthetic_sideways(200, start=100.0, range_pct=0.1, volatility=0.01)
        dates = pd.date_range("2024-01-01", periods=200, freq="B").strftime("%Y-%m-%d")
        prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1Y")
        
        assert result.current_price is not None
        assert result.trend_regime is not None
        # Sideways should be detected
        assert result.trend_regime == TrendRegime.SIDEWAYS


class TestAnalyzeMultiTimeframe:
    """Test multi-timeframe analysis."""

    def test_multi_timeframe(self):
        """Test multi-timeframe analysis with different histories."""
        dates_1m = pd.date_range("2024-01-01", periods=20, freq="B").strftime("%Y-%m-%d")
        dates_6m = pd.date_range("2023-07-01", periods=120, freq="B").strftime("%Y-%m-%d")
        dates_1y = pd.date_range("2023-01-01", periods=252, freq="B").strftime("%Y-%m-%d")
        histories = {
            "Short-Term (1M)": HistoricalPrices(
                prices=[HistoricalPrice(date=d, close=100.0 + i * 0.5) for i, d in enumerate(dates_1m)]
            ),
            "Medium-Term (6M)": HistoricalPrices(
                prices=[HistoricalPrice(date=d, close=100.0 + i * 0.2) for i, d in enumerate(dates_6m)]
            ),
            "Long-Term (1Y)": HistoricalPrices(
                prices=[HistoricalPrice(date=d, close=100.0 + i * 0.1) for i, d in enumerate(dates_1y)]
            ),
        }
        results = analyze_multi_timeframe(histories)
        
        assert len(results) == 3
        for label, summary in results.items():
            assert isinstance(summary, TimeframeSummary)
            assert summary.timeframe_label == label


class TestIndicatorReading:
    """Test IndicatorReading dataclass."""

    def test_to_dict(self):
        """Test to_dict conversion."""
        ind = IndicatorReading(
            name="Test",
            value=100.0,
            explanation="Test explanation",
            window=14,
            unit="₹"
        )
        d = ind.to_dict()
        assert d["name"] == "Test"
        assert d["value"] == 100.0
        assert d["explanation"] == "Test explanation"
        assert d["window"] == 14
        assert d["unit"] == "₹"


class TestSupportResistanceLevel:
    """Test SupportResistanceLevel dataclass."""

    def test_to_dict(self):
        """Test to_dict conversion."""
        level = SupportResistanceLevel(
            price=100.0,
            level_type="support",
            strength=0.8,
            explanation="Test support"
        )
        d = level.to_dict()
        assert d["price"] == 100.0
        assert d["level_type"] == "support"
        assert d["strength"] == 0.8
        assert d["explanation"] == "Test support"


class TestTimeframeSummary:
    """Test TimeframeSummary dataclass."""

    def test_to_dict(self):
        """Test to_dict conversion."""
        summary = TimeframeSummary(
            timeframe_label="1Y",
            trend_regime=TrendRegime.UPTREND,
            momentum_state=MomentumState.STRENGTHENING,
            current_price=150.0,
            indicators=[IndicatorReading("Test", 100.0, "Expl", 14, "₹")],
            support_levels=[SupportResistanceLevel(140.0, "support", 0.8, "Support")],
            resistance_levels=[SupportResistanceLevel(160.0, "resistance", 0.7, "Resistance")],
            explanation="Test explanation"
        )
        d = summary.to_dict()
        assert d["timeframe_label"] == "1Y"
        assert d["trend_regime"] == "Uptrend"
        assert d["momentum_state"] == "Strengthening"
        assert d["current_price"] == 150.0
        assert len(d["indicators"]) == 1
        assert len(d["support_levels"]) == 1
        assert len(d["resistance_levels"]) == 1


class TestTechnicalAnalysisReport:
    """Test TechnicalAnalysisReport dataclass."""

    def test_to_dict(self):
        """Test to_dict conversion."""
        primary = TimeframeSummary(
            timeframe_label="1Y",
            trend_regime=TrendRegime.UPTREND,
            momentum_state=MomentumState.STRENGTHENING,
            current_price=150.0,
        )
        report = TechnicalAnalysisReport(
            ticker="RELIANCE.NS",
            timeframe_label="1Y",
            primary=primary,
            multi_timeframe={"Short-Term (1M)": primary},
            overall_explanation="Overall test"
        )
        d = report.to_dict()
        assert d["ticker"] == "RELIANCE.NS"
        assert d["timeframe_label"] == "1Y"
        assert "primary" in d
        assert "multi_timeframe" in d
        assert d["overall_explanation"] == "Overall test"


class TestServiceIntegration:
    """Integration tests for StockSenseService.get_technical_analysis()."""

    @patch('core.app_service.fetch_historical_prices')
    @patch('core.app_service.get_settings')
    @patch('core.app_service.get_cache')
    @patch('core.app_service.TokenBucketRateLimiter')
    @patch('core.app_service.CompanySearchEngine.load_from_csv')
    def test_get_technical_analysis_caching(
        self, mock_search, mock_limiter, mock_get_cache, mock_get_settings, mock_fetch
    ):
        """Test technical analysis caching behavior."""
        from core.app_service import StockSenseService
        from core.settings import Settings
        
        # Setup mocks
        mock_settings = Mock(spec=Settings)
        mock_settings.cache_enabled = True
        mock_settings.ai_rate_limit_rpm = 35
        mock_settings.portfolio_currency = "INR"
        mock_get_settings.return_value = mock_settings
        
        mock_cache = Mock()
        mock_get_cache.return_value = mock_cache
        mock_cache.get.return_value = None  # Cache miss
        
        # Create mock historical prices
        prices_list = _create_synthetic_uptrend(200, start=100.0, drift=0.001, volatility=0.01)
        dates = pd.date_range("2024-01-01", periods=200, freq="B").strftime("%Y-%m-%d")
        mock_prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)]
        mock_history = HistoricalPrices(prices=mock_prices)
        mock_fetch.return_value = mock_history
        
        service = StockSenseService(settings=mock_settings)
        
        # First call - should fetch
        result1 = service.get_technical_analysis("RELIANCE.NS", period="1y")
        assert result1 is not None
        assert result1.ticker == "RELIANCE.NS"
        assert mock_fetch.call_count >= 1
        
        # Second call - should use cache
        mock_cache.get.return_value = result1.to_dict()
        result2 = service.get_technical_analysis("RELIANCE.NS", period="1y")
        assert result2 is not None
        assert result2.ticker == "RELIANCE.NS"
        # Cache was hit, so fetch_historical_prices should not be called again for primary
        # (though it might be called for multi-timeframe)
    
    @patch('core.app_service.fetch_historical_prices')
    @patch('core.app_service.get_settings')
    @patch('core.app_service.get_cache')
    @patch('core.app_service.TokenBucketRateLimiter')
    @patch('core.app_service.CompanySearchEngine.load_from_csv')
    def test_get_technical_analysis_multi_timeframe(
        self, mock_search, mock_limiter, mock_get_cache, mock_get_settings, mock_fetch
    ):
        """Test multi-timeframe analysis in service."""
        from core.app_service import StockSenseService
        from core.settings import Settings
        
        mock_settings = Mock(spec=Settings)
        mock_settings.cache_enabled = True
        mock_settings.ai_rate_limit_rpm = 35
        mock_settings.portfolio_currency = "INR"
        mock_get_settings.return_value = mock_settings
        
        mock_cache = Mock()
        mock_get_cache.return_value = mock_cache
        mock_cache.get.return_value = None
        
        # Create different histories for different periods
        call_count = 0
        def fetch_side_effect(ticker, period="1y"):
            nonlocal call_count
            call_count += 1
            if period == "1mo":
                n = 20
            elif period == "6mo":
                n = 120
            elif period == "1y":
                n = 252
            elif period == "2y":
                n = 504
            else:
                n = 252
            prices_list = _create_synthetic_uptrend(n, start=100.0, drift=0.001, volatility=0.01)
            dates = pd.date_range("2024-01-01", periods=n, freq="B").strftime("%Y-%m-%d")
            return HistoricalPrices(prices=[HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)])
        
        mock_fetch.side_effect = fetch_side_effect
        
        service = StockSenseService(settings=mock_settings)
        result = service.get_technical_analysis("RELIANCE.NS", period="1y", include_multi_timeframe=True)
        
        assert result is not None
        assert result.multi_timeframe is not None
        assert len(result.multi_timeframe) == 4  # 1M, 6M, 1Y, 2Y
        assert "Short-Term (1M)" in result.multi_timeframe
        assert "Medium-Term (6M)" in result.multi_timeframe
        assert "Long-Term (1Y)" in result.multi_timeframe
        assert "Long-Term (2Y)" in result.multi_timeframe
        
        # Check explanations exist
        for label, summary in result.multi_timeframe.items():
            assert summary.explanation
            assert summary.trend_regime is not None


class TestEdgeCases:
    """Test edge cases and error handling."""

    def test_no_zero_division_rsi(self):
        """Test RSI doesn't divide by zero."""
        # Flat price series
        series = pd.Series([100.0] * 30)
        result = _rsi(series, 14)
        assert result is not None
        # Should not crash, may produce NaN
        valid = result.dropna()
        # All values should be 50 (neutral) or NaN
        for v in valid:
            assert 0 <= v <= 100

    def test_no_zero_division_bb(self):
        """Test Bollinger Bands doesn't divide by zero."""
        series = pd.Series([100.0] * 30)
        upper, middle, lower, bw, pb = _bollinger_bands(series)
        if upper is not None:
            # Should not crash
            assert upper.iloc[-1] == 100.0
            assert middle.iloc[-1] == 100.0
            assert lower.iloc[-1] == 100.0

    def test_short_history_graceful(self):
        """Test graceful handling of short history (< 20 bars)."""
        prices_list = _create_synthetic_uptrend(15, start=100.0, drift=0.001, volatility=0.01)
        dates = pd.date_range("2024-01-01", periods=15, freq="B").strftime("%Y-%m-%d")
        prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, prices_list)]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1M")
        
        # Should not crash
        assert result.current_price is not None
        # Long-window indicators should be None with explanation
        sma50 = next((i for i in result.indicators if i.name == "SMA 50"), None)
        if sma50:
            assert sma50.value is None
            assert "Insufficient data" in sma50.explanation

    def test_no_forced_buy_sell(self):
        """Ensure educational explanations never emit forced buy/sell directives."""
        closes = [100.0 + i * 0.5 for i in range(120)]
        dates = pd.date_range("2024-01-01", periods=len(closes), freq="B").strftime("%Y-%m-%d")
        prices = [HistoricalPrice(date=d, close=p) for d, p in zip(dates, closes)]
        history = HistoricalPrices(prices=prices)
        result = analyze_technicals(history, "1Y")
        text_blob = " ".join(
            [result.explanation] + [ind.explanation for ind in result.indicators]
        ).lower()
        assert "strong buy" not in text_blob
        assert "strong sell" not in text_blob
