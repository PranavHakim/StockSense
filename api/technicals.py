"""Deterministic Technical Analysis Engine for StockSense v0.5.

Provides pure Python/NumPy/Pandas technical indicators with educational
explanations. No external ta-lib dependency.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
import math

import numpy as np
import pandas as pd

from api.stock import HistoricalPrices, HistoricalPrice, StockDataError


class TrendRegime(Enum):
    """Trend classification."""
    UPTREND = "Uptrend"
    DOWNTREND = "Downtrend"
    SIDEWAYS = "Sideways / Consolidation"


class MomentumState(Enum):
    """Momentum classification."""
    STRENGTHENING = "Strengthening"
    NEUTRAL = "Neutral"
    WEAKENING = "Weakening"


@dataclass(slots=True)
class IndicatorReading:
    """A single technical indicator reading with educational explanation."""
    name: str
    value: float | None
    explanation: str
    window: int | None = None
    unit: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "value": self.value,
            "explanation": self.explanation,
            "window": self.window,
            "unit": self.unit,
        }


@dataclass(slots=True)
class SupportResistanceLevel:
    """A support or resistance price level."""
    price: float
    level_type: str  # "support" or "resistance"
    strength: float  # 0-1, based on touches and recency
    explanation: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "price": self.price,
            "level_type": self.level_type,
            "strength": self.strength,
            "explanation": self.explanation,
        }


@dataclass(slots=True)
class TimeframeSummary:
    """Summary of technical analysis for a single timeframe."""
    timeframe_label: str
    trend_regime: TrendRegime | None
    momentum_state: MomentumState | None
    current_price: float | None
    indicators: list[IndicatorReading] = field(default_factory=list)
    support_levels: list[SupportResistanceLevel] = field(default_factory=list)
    resistance_levels: list[SupportResistanceLevel] = field(default_factory=list)
    explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "timeframe_label": self.timeframe_label,
            "trend_regime": self.trend_regime.value if self.trend_regime else None,
            "momentum_state": self.momentum_state.value if self.momentum_state else None,
            "current_price": self.current_price,
            "indicators": [i.to_dict() for i in self.indicators],
            "support_levels": [s.to_dict() for s in self.support_levels],
            "resistance_levels": [r.to_dict() for r in self.resistance_levels],
            "explanation": self.explanation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TimeframeSummary:
        """Reconstruct TimeframeSummary from a dictionary."""
        indicators = [IndicatorReading(**i) for i in data.get("indicators", [])]
        support_levels = [SupportResistanceLevel(**s) for s in data.get("support_levels", [])]
        resistance_levels = [SupportResistanceLevel(**r) for r in data.get("resistance_levels", [])]
        
        trend_regime = None
        if data.get("trend_regime"):
            trend_regime = TrendRegime(data["trend_regime"])
        
        momentum_state = None
        if data.get("momentum_state"):
            momentum_state = MomentumState(data["momentum_state"])
        
        return cls(
            timeframe_label=data["timeframe_label"],
            trend_regime=trend_regime,
            momentum_state=momentum_state,
            current_price=data.get("current_price"),
            indicators=indicators,
            support_levels=support_levels,
            resistance_levels=resistance_levels,
            explanation=data.get("explanation", ""),
        )


@dataclass(slots=True)
class TechnicalAnalysisReport:
    """Complete technical analysis report for a stock."""
    ticker: str
    timeframe_label: str
    primary: TimeframeSummary
    multi_timeframe: dict[str, TimeframeSummary] | None = None
    overall_explanation: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "timeframe_label": self.timeframe_label,
            "primary": self.primary.to_dict(),
            "multi_timeframe": {k: v.to_dict() for k, v in (self.multi_timeframe or {}).items()},
            "overall_explanation": self.overall_explanation,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> TechnicalAnalysisReport:
        """Reconstruct TechnicalAnalysisReport from a dictionary."""
        primary = TimeframeSummary.from_dict(data["primary"])
        multi_timeframe = None
        if data.get("multi_timeframe"):
            multi_timeframe = {k: TimeframeSummary.from_dict(v) for k, v in data["multi_timeframe"].items()}
        return cls(
            ticker=data["ticker"],
            timeframe_label=data["timeframe_label"],
            primary=primary,
            multi_timeframe=multi_timeframe,
            overall_explanation=data.get("overall_explanation", ""),
        )


def _prices_to_series(history: HistoricalPrices) -> pd.Series:
    """Convert HistoricalPrices to pandas Series with datetime index."""
    if not history.prices:
        return pd.Series(dtype=float)
    dates = [pd.Timestamp(hp.date) for hp in history.prices]
    closes = [hp.close for hp in history.prices]
    return pd.Series(closes, index=pd.DatetimeIndex(dates), name="close")


def _safe_rolling_mean(series: pd.Series, window: int) -> pd.Series | None:
    """Safe rolling mean that returns None if insufficient data."""
    if len(series) < window:
        return None
    return series.rolling(window=window, min_periods=window).mean()


def _safe_rolling_std(series: pd.Series, window: int) -> pd.Series | None:
    """Safe rolling std that returns None if insufficient data."""
    if len(series) < window:
        return None
    return series.rolling(window=window, min_periods=window).std()


def _ema(series: pd.Series, window: int) -> pd.Series | None:
    """Exponential Moving Average."""
    if len(series) < window:
        return None
    return series.ewm(span=window, adjust=False, min_periods=window).mean()


def _rsi(series: pd.Series, window: int = 14) -> pd.Series | None:
    """Relative Strength Index (14)."""
    if len(series) < window + 1:
        return None
    delta = series.diff()
    gain = delta.where(delta > 0, 0.0)
    loss = -delta.where(delta < 0, 0.0)
    avg_gain = gain.ewm(alpha=1.0/window, min_periods=window).mean()
    avg_loss = loss.ewm(alpha=1.0/window, min_periods=window).mean()
    
    # Handle edge cases for RSI
    rsi = pd.Series(index=series.index, dtype=float)
    
    # Case 1: avg_loss == 0 and avg_gain > 0 -> RSI = 100
    mask_100 = (avg_loss == 0) & (avg_gain > 0)
    # Case 2: avg_gain == 0 and avg_loss > 0 -> RSI = 0
    mask_0 = (avg_gain == 0) & (avg_loss > 0)
    # Case 3: both 0 -> RSI = 50
    mask_50 = (avg_gain == 0) & (avg_loss == 0)
    # Case 4: normal case
    mask_normal = (avg_loss > 0) & (avg_gain > 0)
    
    rsi[mask_100] = 100.0
    rsi[mask_0] = 0.0
    rsi[mask_50] = 50.0
    
    if mask_normal.any():
        rs = avg_gain[mask_normal] / avg_loss[mask_normal]
        rsi[mask_normal] = 100 - (100 / (1 + rs))
    
    return rsi


def _macd(series: pd.Series, fast: int = 12, slow: int = 26, signal: int = 9) -> tuple[pd.Series | None, pd.Series | None, pd.Series | None]:
    """MACD with signal line and histogram."""
    if len(series) < slow:
        return None, None, None
    ema_fast = _ema(series, fast)
    ema_slow = _ema(series, slow)
    if ema_fast is None or ema_slow is None:
        return None, None, None
    macd_line = ema_fast - ema_slow
    signal_line = _ema(macd_line, signal)
    if signal_line is None:
        return macd_line, None, None
    histogram = macd_line - signal_line
    return macd_line, signal_line, histogram


def _bollinger_bands(series: pd.Series, window: int = 20, num_std: float = 2.0) -> tuple[pd.Series | None, pd.Series | None, pd.Series | None, pd.Series | None, pd.Series | None]:
    """Bollinger Bands with bandwidth and %B."""
    if len(series) < window:
        return None, None, None, None, None
    middle = _safe_rolling_mean(series, window)
    std = _safe_rolling_std(series, window)
    if middle is None or std is None:
        return None, None, None, None, None
    upper = middle + num_std * std
    lower = middle - num_std * std
    bandwidth = ((upper - lower) / middle.replace(0, np.nan)) * 100
    percent_b = (series - lower) / (upper - lower).replace(0, np.nan)
    return upper, middle, lower, bandwidth, percent_b


def _atr(high: pd.Series, low: pd.Series, close: pd.Series, window: int = 14) -> pd.Series | None:
    """Average True Range (14)."""
    if len(close) < window + 1:
        return None
    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    atr = tr.ewm(alpha=1.0/window, min_periods=window).mean()
    return atr


def _detect_swing_points(series: pd.Series, window: int = 5) -> tuple[list[int], list[int]]:
    """Detect swing highs and lows indices."""
    if len(series) < window * 2 + 1:
        return [], []
    highs = []
    lows = []
    for i in range(window, len(series) - window):
        # Swing high
        if all(series.iloc[i] >= series.iloc[i-j] for j in range(1, window+1)) and \
           all(series.iloc[i] >= series.iloc[i+j] for j in range(1, window+1)):
            highs.append(i)
        # Swing low
        if all(series.iloc[i] <= series.iloc[i-j] for j in range(1, window+1)) and \
           all(series.iloc[i] <= series.iloc[i+j] for j in range(1, window+1)):
            lows.append(i)
    return highs, lows


def _cluster_levels(prices: list[float], tolerance_pct: float = 1.5) -> list[float]:
    """Cluster nearby price levels."""
    if not prices:
        return []
    prices = sorted(prices)
    clusters = []
    current_cluster = [prices[0]]
    for p in prices[1:]:
        if abs(p - current_cluster[-1]) / current_cluster[-1] * 100 <= tolerance_pct:
            current_cluster.append(p)
        else:
            clusters.append(sum(current_cluster) / len(current_cluster))
            current_cluster = [p]
    if current_cluster:
        clusters.append(sum(current_cluster) / len(current_cluster))
    return clusters


def _find_support_resistance(series: pd.Series, current_price: float) -> tuple[list[SupportResistanceLevel], list[SupportResistanceLevel]]:
    """Find support and resistance levels from swing points."""
    if len(series) < 10:
        return [], []
    
    # Get swing points
    highs_idx, lows_idx = _detect_swing_points(series, window=5)
    
    # Get swing prices
    swing_highs = [series.iloc[i] for i in highs_idx] if highs_idx else []
    swing_lows = [series.iloc[i] for i in lows_idx] if lows_idx else []
    
    # Add recent price pivots (last 20 bars)
    recent_highs = series.tail(20).max()
    recent_lows = series.tail(20).min()
    swing_highs.append(recent_highs)
    swing_lows.append(recent_lows)
    
    # Cluster nearby levels
    clustered_highs = _cluster_levels(swing_highs)
    clustered_lows = _cluster_levels(swing_lows)
    
    # Filter and create level objects
    supports = []
    resistances = []
    
    for price in clustered_lows:
        if price < current_price:
            # Calculate strength based on touches and recency
            touches = sum(1 for low in swing_lows if abs(low - price) / price * 100 <= 1.5)
            recency = 1.0  # Simplified
            strength = min(1.0, touches * 0.3 + recency * 0.4)
            supports.append(SupportResistanceLevel(
                price=round(price, 2),
                level_type="support",
                strength=round(strength, 2),
                explanation=f"Support at ₹{price:,.2f} - tested {touches} times from recent swing lows"
            ))
    
    for price in clustered_highs:
        if price > current_price:
            touches = sum(1 for high in swing_highs if abs(high - price) / price * 100 <= 1.5)
            recency = 1.0
            strength = min(1.0, touches * 0.3 + recency * 0.4)
            resistances.append(SupportResistanceLevel(
                price=round(price, 2),
                level_type="resistance",
                strength=round(strength, 2),
                explanation=f"Resistance at ₹{price:,.2f} - tested {touches} times from recent swing highs"
            ))
    
    # Sort by strength and limit
    supports = sorted(supports, key=lambda x: x.strength, reverse=True)[:3]
    resistances = sorted(resistances, key=lambda x: x.strength, reverse=True)[:3]
    
    return supports, resistances


def _classify_trend(series: pd.Series) -> tuple[TrendRegime | None, str]:
    """Classify trend regime using SMA alignment and price behavior."""
    if len(series) < 200:
        # Use available SMAs
        sma20 = _safe_rolling_mean(series, 20)
        sma50 = _safe_rolling_mean(series, 50)
        if sma20 is None or sma50 is None:
            return None, "Insufficient data for trend classification"
        
        current = series.iloc[-1]
        sma20_val = sma20.iloc[-1]
        sma50_val = sma50.iloc[-1]
        
        # Check for sideways: SMAs close together (within 1.5%)
        sma_diff_pct = abs(sma20_val - sma50_val) / sma50_val * 100 if sma50_val != 0 else 100
        
        if current > sma20_val > sma50_val and sma_diff_pct > 1.5:
            return TrendRegime.UPTREND, "Price above SMA20 above SMA50 - uptrend structure"
        elif current < sma20_val < sma50_val and sma_diff_pct > 1.5:
            return TrendRegime.DOWNTREND, "Price below SMA20 below SMA50 - downtrend structure"
        else:
            return TrendRegime.SIDEWAYS, "Price and SMAs interleaved or close - consolidation"
    
    # Full 200-bar analysis
    sma20 = _safe_rolling_mean(series, 20)
    sma50 = _safe_rolling_mean(series, 50)
    sma200 = _safe_rolling_mean(series, 200)
    
    if sma20 is None or sma50 is None or sma200 is None:
        return None, "Insufficient data for full trend classification"
    
    current = series.iloc[-1]
    sma20_val = sma20.iloc[-1]
    sma50_val = sma50.iloc[-1]
    sma200_val = sma200.iloc[-1]
    
    # Check for sideways: SMAs close together (within 1.5%)
    sma20_50_diff_pct = abs(sma20_val - sma50_val) / sma50_val * 100 if sma50_val != 0 else 100
    
    # Check net return over 200 bars
    if len(series) >= 200:
        net_return_pct = (current - series.iloc[-200]) / series.iloc[-200] * 100
    else:
        net_return_pct = 0
    
    # Check if price oscillates around SMA50 (consolidation)
    recent_prices = series.tail(50)
    above_sma50 = (recent_prices > sma50_val).sum()
    below_sma50 = (recent_prices < sma50_val).sum()
    oscillates = above_sma50 > 5 and below_sma50 > 5  # At least some crossings
    
    # Strong uptrend: all SMAs aligned with clear separation
    if current > sma20_val > sma50_val > sma200_val and sma20_50_diff_pct > 1.5:
        return TrendRegime.UPTREND, "Price > SMA20 > SMA50 > SMA200 - strong uptrend"
    # Strong downtrend: all SMAs aligned with clear separation
    elif current < sma20_val < sma50_val < sma200_val and sma20_50_diff_pct > 1.5:
        return TrendRegime.DOWNTREND, "Price < SMA20 < SMA50 < SMA200 - strong downtrend"
    # Sideways: SMAs close, net return small, or price oscillates around SMA50
    elif sma20_50_diff_pct <= 1.5 or abs(net_return_pct) <= 3.0 or oscillates:
        return TrendRegime.SIDEWAYS, "SMAs close together, net return small, or price oscillates - consolidation"
    else:
        return TrendRegime.SIDEWAYS, "Mixed SMA alignment - consolidation or transition"


def _classify_momentum(series: pd.Series) -> tuple[MomentumState | None, str]:
    """Classify momentum state using RSI and MACD."""
    rsi_series = _rsi(series, 14)
    macd_line, signal_line, histogram = _macd(series)
    
    if rsi_series is None or macd_line is None or signal_line is None:
        return None, "Insufficient data for momentum classification"
    
    rsi = rsi_series.iloc[-1]
    macd_val = macd_line.iloc[-1]
    signal_val = signal_line.iloc[-1]
    hist_val = histogram.iloc[-1] if histogram is not None else 0
    
    # RSI momentum
    if rsi >= 60:
        rsi_state = "bullish"
    elif rsi <= 40:
        rsi_state = "bearish"
    else:
        rsi_state = "neutral"
    
    # MACD momentum
    if macd_val > signal_val and hist_val > 0:
        macd_state = "bullish"
    elif macd_val < signal_val and hist_val < 0:
        macd_state = "bearish"
    else:
        macd_state = "neutral"
    
    # Combine
    if rsi_state == "bullish" and macd_state == "bullish":
        return MomentumState.STRENGTHENING, "RSI > 60 and MACD above signal - momentum strengthening"
    elif rsi_state == "bearish" and macd_state == "bearish":
        return MomentumState.WEAKENING, "RSI < 40 and MACD below signal - momentum weakening"
    else:
        return MomentumState.NEUTRAL, "Mixed RSI/MACD signals - neutral momentum"


def _build_indicators(series: pd.Series) -> list[IndicatorReading]:
    """Build all indicator readings with explanations."""
    indicators = []
    current_price = series.iloc[-1]
    
    # SMA 20
    sma20 = _safe_rolling_mean(series, 20)
    if sma20 is not None:
        val = sma20.iloc[-1]
        indicators.append(IndicatorReading(
            name="SMA 20",
            value=round(val, 2),
            window=20,
            unit="₹",
            explanation=f"20-day Simple Moving Average (₹{val:,.2f}). Price {'above' if current_price > val else 'below'} suggests {'bullish' if current_price > val else 'bearish'} short-term bias."
        ))
    else:
        indicators.append(IndicatorReading(
            name="SMA 20",
            value=None,
            window=20,
            unit="₹",
            explanation="Insufficient data (need 20+ bars) for 20-day SMA"
        ))
    
    # SMA 50
    sma50 = _safe_rolling_mean(series, 50)
    if sma50 is not None:
        val = sma50.iloc[-1]
        indicators.append(IndicatorReading(
            name="SMA 50",
            value=round(val, 2),
            window=50,
            unit="₹",
            explanation=f"50-day Simple Moving Average (₹{val:,.2f}). Medium-term trend filter; price above = bullish medium-term."
        ))
    else:
        indicators.append(IndicatorReading(
            name="SMA 50",
            value=None,
            window=50,
            unit="₹",
            explanation="Insufficient data (need 50+ bars) for 50-day SMA"
        ))
    
    # SMA 200
    sma200 = _safe_rolling_mean(series, 200)
    if sma200 is not None:
        val = sma200.iloc[-1]
        indicators.append(IndicatorReading(
            name="SMA 200",
            value=round(val, 2),
            window=200,
            unit="₹",
            explanation=f"200-day Simple Moving Average (₹{val:,.2f}). Long-term trend benchmark; price above = bullish long-term."
        ))
    else:
        indicators.append(IndicatorReading(
            name="SMA 200",
            value=None,
            window=200,
            unit="₹",
            explanation="Insufficient data (need 200+ bars) for 200-day SMA"
        ))
    
    # EMA 12
    ema12 = _ema(series, 12)
    if ema12 is not None:
        val = ema12.iloc[-1]
        indicators.append(IndicatorReading(
            name="EMA 12",
            value=round(val, 2),
            window=12,
            unit="₹",
            explanation=f"12-day Exponential Moving Average (₹{val:,.2f}). Faster than SMA; used in MACD calculation."
        ))
    else:
        indicators.append(IndicatorReading(
            name="EMA 12",
            value=None,
            window=12,
            unit="₹",
            explanation="Insufficient data (need 12+ bars) for 12-day EMA"
        ))
    
    # EMA 26
    ema26 = _ema(series, 26)
    if ema26 is not None:
        val = ema26.iloc[-1]
        indicators.append(IndicatorReading(
            name="EMA 26",
            value=round(val, 2),
            window=26,
            unit="₹",
            explanation=f"26-day Exponential Moving Average (₹{val:,.2f}). Slower EMA component of MACD."
        ))
    else:
        indicators.append(IndicatorReading(
            name="EMA 26",
            value=None,
            window=26,
            unit="₹",
            explanation="Insufficient data (need 26+ bars) for 26-day EMA"
        ))
    
    # RSI 14
    rsi_series = _rsi(series, 14)
    if rsi_series is not None:
        val = rsi_series.iloc[-1]
        if val > 70:
            interp = "overbought (>70)"
        elif val < 30:
            interp = "oversold (<30)"
        elif val > 50:
            interp = "bullish territory (>50)"
        else:
            interp = "bearish territory (<50)"
        indicators.append(IndicatorReading(
            name="RSI 14",
            value=round(val, 1),
            window=14,
            unit="",
            explanation=f"14-day Relative Strength Index ({val:.1f}). {interp}. Measures momentum magnitude on 0-100 scale."
        ))
    else:
        indicators.append(IndicatorReading(
            name="RSI 14",
            value=None,
            window=14,
            unit="",
            explanation="Insufficient data (need 15+ bars) for 14-day RSI"
        ))
    
    # MACD
    macd_line, signal_line, histogram = _macd(series)
    if macd_line is not None and signal_line is not None and histogram is not None:
        macd_val = macd_line.iloc[-1]
        signal_val = signal_line.iloc[-1]
        hist_val = histogram.iloc[-1]
        crossover = "bullish" if macd_val > signal_val else "bearish"
        indicators.append(IndicatorReading(
            name="MACD (12,26,9)",
            value=round(macd_val, 4),
            window=None,
            unit="₹",
            explanation=f"MACD line {macd_val:.4f} vs Signal {signal_val:.4f} ({crossover} crossover). Histogram: {hist_val:.4f}. Tracks trend changes and momentum."
        ))
    else:
        indicators.append(IndicatorReading(
            name="MACD (12,26,9)",
            value=None,
            window=None,
            unit="₹",
            explanation="Insufficient data (need 26+ bars) for MACD"
        ))
    
    # Bollinger Bands
    upper, middle, lower, bandwidth, percent_b = _bollinger_bands(series)
    if upper is not None and middle is not None and lower is not None:
        u_val = upper.iloc[-1]
        m_val = middle.iloc[-1]
        l_val = lower.iloc[-1]
        bw_val = bandwidth.iloc[-1] if bandwidth is not None else None
        pb_val = percent_b.iloc[-1] if percent_b is not None else None
        
        position = "above upper band" if current_price > u_val else \
                   "below lower band" if current_price < l_val else \
                   "within bands"
        
        indicators.append(IndicatorReading(
            name="Bollinger Bands (20,2.0)",
            value=round(m_val, 2),
            window=20,
            unit="₹",
            explanation=f"Upper: ₹{u_val:,.2f}, Middle: ₹{m_val:,.2f}, Lower: ₹{l_val:,.2f}. Price is {position}. Bandwidth: {bw_val:.1f}%, %B: {pb_val:.2f}. Volatility and mean-reversion gauge."
        ))
    else:
        indicators.append(IndicatorReading(
            name="Bollinger Bands (20,2.0)",
            value=None,
            window=20,
            unit="₹",
            explanation="Insufficient data (need 20+ bars) for Bollinger Bands"
        ))
    
    # ATR 14
    # Note: We only have close prices, so we approximate ATR using close volatility
    # In real implementation with OHLC data, we'd use true range
    if len(series) >= 15:
        returns = series.pct_change().dropna()
        atr_approx = returns.rolling(14).std().iloc[-1] * current_price * math.sqrt(14)
        indicators.append(IndicatorReading(
            name="ATR 14 (approx)",
            value=round(atr_approx, 2),
            window=14,
            unit="₹",
            explanation=f"Approximate 14-day Average True Range (₹{atr_approx:,.2f}). Estimated from close volatility. Measures typical daily price range for position sizing."
        ))
    else:
        indicators.append(IndicatorReading(
            name="ATR 14 (approx)",
            value=None,
            window=14,
            unit="₹",
            explanation="Insufficient data (need 15+ bars) for ATR approximation"
        ))
    
    return indicators


def analyze_technicals(history: HistoricalPrices, timeframe_label: str = "1Y") -> TimeframeSummary:
    """Analyze technical indicators for a single timeframe."""
    series = _prices_to_series(history)
    
    if series.empty:
        return TimeframeSummary(
            timeframe_label=timeframe_label,
            trend_regime=None,
            momentum_state=None,
            current_price=None,
            explanation="No price data available for technical analysis."
        )
    
    current_price = series.iloc[-1]
    
    # Build indicators
    indicators = _build_indicators(series)
    
    # Classify trend and momentum
    trend_regime, trend_expl = _classify_trend(series)
    momentum_state, momentum_expl = _classify_momentum(series)
    
    # Find support/resistance
    supports, resistances = _find_support_resistance(series, current_price)
    
    # Build explanation
    explanation_parts = []
    if trend_regime:
        explanation_parts.append(f"Trend: {trend_regime.value} - {trend_expl}")
    if momentum_state:
        explanation_parts.append(f"Momentum: {momentum_state.value} - {momentum_expl}")
    if supports:
        explanation_parts.append(f"Key supports: {', '.join(f'₹{s.price:,.2f}' for s in supports)}")
    if resistances:
        explanation_parts.append(f"Key resistances: {', '.join(f'₹{r.price:,.2f}' for r in resistances)}")
    
    _ind_map = {ind.name: ind.value for ind in indicators}
    if len(series) >= 12 and trend_regime is None:
        _ref = _ind_map.get('SMA 20') or _ind_map.get('EMA 12')
        if _ref:
            _diff = (current_price - float(_ref)) / float(_ref)
            if abs(_diff) <= 0.015:
                trend_regime = TrendRegime.SIDEWAYS
            elif _diff > 0:
                trend_regime = TrendRegime.UPTREND
            else:
                trend_regime = TrendRegime.DOWNTREND
    if len(series) >= 12 and momentum_state is None and _ind_map.get('RSI 14') is not None:
        _rsi = float(_ind_map['RSI 14'])
        if _rsi >= 60:
            momentum_state = MomentumState.STRENGTHENING
        elif _rsi <= 40:
            momentum_state = MomentumState.WEAKENING
        else:
            momentum_state = MomentumState.NEUTRAL
    return TimeframeSummary(
        timeframe_label=timeframe_label,
        trend_regime=trend_regime,
        momentum_state=momentum_state,
        current_price=current_price,
        indicators=indicators,
        support_levels=supports,
        resistance_levels=resistances,
        explanation=" | ".join(explanation_parts) if explanation_parts else "Insufficient data for complete analysis."
    )


def analyze_multi_timeframe(histories: dict[str, HistoricalPrices]) -> dict[str, TimeframeSummary]:
    """Analyze multiple timeframes and return summaries."""
    results = {}
    for label, history in histories.items():
        results[label] = analyze_technicals(history, label)
    return results


def _create_synthetic_uptrend(n: int = 252, start: float = 100.0, drift: float = 0.001, volatility: float = 0.015) -> list[float]:
    """Create synthetic uptrend price series."""
    np.random.seed(42)
    prices = [start]
    for _ in range(n - 1):
        change = np.random.normal(drift, volatility)
        prices.append(prices[-1] * (1 + change))
    return prices


def _create_synthetic_downtrend(n: int = 252, start: float = 100.0, drift: float = -0.001, volatility: float = 0.015) -> list[float]:
    """Create synthetic downtrend price series."""
    np.random.seed(42)
    prices = [start]
    for _ in range(n - 1):
        change = np.random.normal(drift, volatility)
        prices.append(prices[-1] * (1 + change))
    return prices


def _create_synthetic_sideways(n: int = 252, start: float = 100.0, range_pct: float = 0.1, volatility: float = 0.01) -> list[float]:
    """Create synthetic sideways/range-bound price series."""
    np.random.seed(42)
    prices = [start]
    for i in range(n - 1):
        # Mean-reverting to center
        center = start
        distance = prices[-1] - center
        reversion = -distance * 0.02  # 2% reversion per step
        noise = np.random.normal(0, volatility)
        change = reversion + noise
        prices.append(max(prices[-1] * (1 + change), 1.0))  # Floor at 1
    return prices


# Expose synthetic generators for testing
__all__ = [
    "TrendRegime",
    "MomentumState",
    "IndicatorReading",
    "SupportResistanceLevel",
    "TimeframeSummary",
    "TechnicalAnalysisReport",
    "analyze_technicals",
    "analyze_multi_timeframe",
    "_create_synthetic_uptrend",
    "_create_synthetic_downtrend",
    "_create_synthetic_sideways",
]
