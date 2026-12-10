"""Historical Strategy Backtester for StockSense.

Provides a backtesting engine for evaluating trading strategies on historical
price data with realistic execution semantics (no lookahead bias).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Any
import math


class StrategyType(Enum):
    """Supported built-in trading strategies."""

    SMA_CROSSOVER = "sma_crossover"
    RSI_MEAN_REVERSION = "rsi_mean_reversion"
    MACD_CROSSOVER = "macd_crossover"
    BOLLINGER_BANDS = "bollinger_bands"


@dataclass(slots=True)
class BacktestTrade:
    """Represents a single completed trade in the backtest."""

    entry_date: str
    exit_date: str
    entry_price: float
    exit_price: float
    shares: float
    pnl: float
    return_pct: float
    holding_days: int


@dataclass(slots=True)
class EquityPoint:
    """Single point on the equity curve."""

    date: str
    equity: float
    drawdown_pct: float
    benchmark_equity: float


@dataclass(slots=True)
class BacktestResult:
    """Complete backtest results with all metrics and trade history."""

    ticker: str
    strategy: StrategyType
    params: dict
    period: str
    initial_capital: float

    final_equity: float
    total_return_pct: float
    benchmark_return_pct: float
    alpha_pct: float

    cagr_pct: float
    sharpe_ratio: float
    max_drawdown_pct: float

    total_trades: int
    win_rate_pct: float
    profit_factor: float | None
    avg_trade_return_pct: float

    trades: list[BacktestTrade]
    equity_curve: list[EquityPoint]


def _compute_sma(prices: list[float], period: int) -> list[float | None]:
    """Compute Simple Moving Average."""
    result: list[float | None] = [None] * len(prices)
    if len(prices) < period:
        return result
    for i in range(period - 1, len(prices)):
        result[i] = sum(prices[i - period + 1 : i + 1]) / period
    return result


def _compute_ema(prices: list[float], period: int) -> list[float | None]:
    """Compute Exponential Moving Average."""
    result: list[float | None] = [None] * len(prices)
    if len(prices) < period:
        return result
    multiplier = 2.0 / (period + 1)
    # First EMA is SMA
    sma = sum(prices[:period]) / period
    result[period - 1] = sma
    for i in range(period, len(prices)):
        result[i] = (prices[i] - result[i - 1]) * multiplier + result[i - 1]
    return result


def _compute_rsi(prices: list[float], period: int = 14) -> list[float | None]:
    """Compute Relative Strength Index."""
    result: list[float | None] = [None] * len(prices)
    if len(prices) < period + 1:
        return result

    gains = []
    losses = []
    for i in range(1, len(prices)):
        change = prices[i] - prices[i - 1]
        gains.append(max(change, 0))
        losses.append(max(-change, 0))

    # Initial average gain/loss
    avg_gain = sum(gains[:period]) / period
    avg_loss = sum(losses[:period]) / period

    if avg_loss == 0:
        result[period] = 100.0
    else:
        rs = avg_gain / avg_loss
        result[period] = 100 - (100 / (1 + rs))

    for i in range(period + 1, len(prices)):
        avg_gain = (avg_gain * (period - 1) + gains[i - 1]) / period
        avg_loss = (avg_loss * (period - 1) + losses[i - 1]) / period
        if avg_loss == 0:
            result[i] = 100.0
        else:
            rs = avg_gain / avg_loss
            result[i] = 100 - (100 / (1 + rs))
    return result


def _compute_macd(
    prices: list[float], fast: int = 12, slow: int = 26, signal: int = 9
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Compute MACD line, signal line, and histogram."""
    ema_fast = _compute_ema(prices, fast)
    ema_slow = _compute_ema(prices, slow)

    macd_line: list[float | None] = [None] * len(prices)
    for i in range(len(prices)):
        if ema_fast[i] is not None and ema_slow[i] is not None:
            macd_line[i] = ema_fast[i] - ema_slow[i]

    signal_line = _compute_ema([v for v in macd_line if v is not None], signal)
    # Pad signal_line to match length
    signal_padded: list[float | None] = [None] * (len(prices) - len(signal_line)) + signal_line

    histogram: list[float | None] = [None] * len(prices)
    for i in range(len(prices)):
        if macd_line[i] is not None and signal_padded[i] is not None:
            histogram[i] = macd_line[i] - signal_padded[i]

    return macd_line, signal_padded, histogram


def _compute_bollinger_bands(
    prices: list[float], period: int = 20, std_dev: float = 2.0
) -> tuple[list[float | None], list[float | None], list[float | None]]:
    """Compute Bollinger Bands (upper, middle, lower)."""
    middle = _compute_sma(prices, period)
    upper: list[float | None] = [None] * len(prices)
    lower: list[float | None] = [None] * len(prices)

    for i in range(period - 1, len(prices)):
        window = prices[i - period + 1 : i + 1]
        std = math.sqrt(sum((x - middle[i]) ** 2 for x in window) / period)
        upper[i] = middle[i] + std_dev * std
        lower[i] = middle[i] - std_dev * std

    return upper, middle, lower


def _fetch_price_data(ticker: str, period: str) -> list[tuple[str, float]] | None:
    """Fetch historical price data via yfinance."""
    try:
        import yfinance as yf

        ticker_obj = yf.Ticker(ticker)
        hist = ticker_obj.history(period=period, auto_adjust=True)
        if hist.empty:
            return None
        return [(str(idx.date()), float(row["Close"])) for idx, row in hist.iterrows()]
    except Exception:
        return None


def _generate_benchmark_equity(
    price_data: list[tuple[str, float]], initial_capital: float
) -> list[float]:
    """Generate buy-and-hold benchmark equity curve."""
    if not price_data:
        return [initial_capital] * len(price_data)
    first_price = price_data[0][1]
    shares = initial_capital / first_price
    return [shares * price for _, price in price_data]


def _calculate_sharpe_ratio(
    returns: list[float], risk_free_rate: float = 0.0
) -> float:
    """Calculate annualized Sharpe ratio from daily returns."""
    if len(returns) < 2:
        return 0.0
    excess_returns = [r - risk_free_rate / 252 for r in returns]
    mean_excess = sum(excess_returns) / len(excess_returns)
    std_excess = math.sqrt(sum((r - mean_excess) ** 2 for r in excess_returns) / (len(excess_returns) - 1))
    if std_excess < 1e-12:
        if mean_excess > 0:
            return 100.0
        if mean_excess < 0:
            return -100.0
        return 0.0
    return mean_excess / std_excess * math.sqrt(252)


def _calculate_max_drawdown(equity_curve: list[float]) -> float:
    """Calculate maximum drawdown percentage."""
    if not equity_curve:
        return 0.0
    peak = equity_curve[0]
    max_dd = 0.0
    for equity in equity_curve:
        if equity > peak:
            peak = equity
        dd = (peak - equity) / peak * 100
        if dd > max_dd:
            max_dd = dd
    return max_dd


def _calculate_cagr(
    initial_value: float, final_value: float, num_days: int
) -> float:
    """Calculate Compound Annual Growth Rate."""
    if initial_value <= 0 or num_days <= 0:
        return 0.0
    years = num_days / 365.25
    return (final_value / initial_value) ** (1 / years) - 1


def run_backtest(
    ticker: str,
    strategy: StrategyType,
    period: str = "2y",
    initial_capital: float = 100000.0,
    commission_pct: float = 0.001,
    params: dict | None = None,
    price_df: Any = None,
) -> BacktestResult:
    """Run a historical backtest for a given strategy.

    Args:
        ticker: Stock ticker symbol (e.g., "RELIANCE.NS").
        strategy: StrategyType enum value.
        period: yfinance period string (e.g., "1y", "2y", "5y").
        initial_capital: Starting capital in currency units.
        commission_pct: Commission percentage per trade (applied on entry and exit).
        params: Strategy-specific parameters (overrides defaults).
        price_df: Optional pandas DataFrame with Date index/column and Close column.
                  If provided, runs deterministically without network access.

    Returns:
        BacktestResult with all metrics, trades, and equity curve.
    """
    # Default parameters per strategy
    default_params = {
        StrategyType.SMA_CROSSOVER: {"fast": 20, "slow": 50},
        StrategyType.RSI_MEAN_REVERSION: {"period": 14, "oversold": 30, "overbought": 70},
        StrategyType.MACD_CROSSOVER: {"fast": 12, "slow": 26, "signal": 9},
        StrategyType.BOLLINGER_BANDS: {"period": 20, "std_dev": 2.0},
    }

    strategy_params = default_params.get(strategy, {}).copy()
    if params:
        strategy_params.update(params)

    # Load price data
    if price_df is not None:
        import pandas as pd

        if isinstance(price_df, pd.DataFrame):
            df = price_df.copy()
            if "Date" in df.columns:
                df["Date"] = pd.to_datetime(df["Date"])
                df = df.set_index("Date")
            elif df.index.name != "Date":
                df.index = pd.to_datetime(df.index)
            df = df.sort_index()
            price_data = [(str(idx.date()), float(row["Close"])) for idx, row in df.iterrows()]
        else:
            raise ValueError("price_df must be a pandas DataFrame")
    else:
        price_data = _fetch_price_data(ticker, period)
        if price_data is None:
            # Return empty result on fetch failure
            return BacktestResult(
                ticker=ticker,
                strategy=strategy,
                params=strategy_params,
                period=period,
                initial_capital=initial_capital,
                final_equity=initial_capital,
                total_return_pct=0.0,
                benchmark_return_pct=0.0,
                alpha_pct=0.0,
                cagr_pct=0.0,
                sharpe_ratio=0.0,
                max_drawdown_pct=0.0,
                total_trades=0,
                win_rate_pct=0.0,
                profit_factor=None,
                avg_trade_return_pct=0.0,
                trades=[],
                equity_curve=[],
            )

    if len(price_data) < 2:
        return BacktestResult(
            ticker=ticker,
            strategy=strategy,
            params=strategy_params,
            period=period,
            initial_capital=initial_capital,
            final_equity=initial_capital,
            total_return_pct=0.0,
            benchmark_return_pct=0.0,
            alpha_pct=0.0,
            cagr_pct=0.0,
            sharpe_ratio=0.0,
            max_drawdown_pct=0.0,
            total_trades=0,
            win_rate_pct=0.0,
            profit_factor=None,
            avg_trade_return_pct=0.0,
            trades=[],
            equity_curve=[],
        )

    dates = [d for d, _ in price_data]
    closes = [c for _, c in price_data]

    # Generate signals based on strategy
    signals: list[int] = [0] * len(closes)  # 1 = long, 0 = flat

    if strategy == StrategyType.SMA_CROSSOVER:
        fast = strategy_params["fast"]
        slow = strategy_params["slow"]
        sma_fast = _compute_sma(closes, fast)
        sma_slow = _compute_sma(closes, slow)
        for i in range(len(closes)):
            if sma_fast[i] is not None and sma_slow[i] is not None:
                signals[i] = 1 if sma_fast[i] > sma_slow[i] else 0

    elif strategy == StrategyType.RSI_MEAN_REVERSION:
        period_rsi = strategy_params["period"]
        oversold = strategy_params["oversold"]
        overbought = strategy_params["overbought"]
        rsi = _compute_rsi(closes, period_rsi)
        position = 0
        for i in range(len(closes)):
            if rsi[i] is not None:
                if position == 0 and rsi[i] < oversold:
                    position = 1
                elif position == 1 and rsi[i] > overbought:
                    position = 0
            signals[i] = position

    elif strategy == StrategyType.MACD_CROSSOVER:
        fast = strategy_params["fast"]
        slow = strategy_params["slow"]
        signal_period = strategy_params["signal"]
        macd_line, signal_line, _ = _compute_macd(closes, fast, slow, signal_period)
        for i in range(len(closes)):
            if macd_line[i] is not None and signal_line[i] is not None:
                signals[i] = 1 if macd_line[i] > signal_line[i] else 0

    elif strategy == StrategyType.BOLLINGER_BANDS:
        period_bb = strategy_params["period"]
        std_dev = strategy_params["std_dev"]
        upper, middle, lower = _compute_bollinger_bands(closes, period_bb, std_dev)
        position = 0
        for i in range(len(closes)):
            if lower[i] is not None and middle[i] is not None and upper[i] is not None:
                if position == 0 and closes[i] < lower[i]:
                    position = 1
                elif position == 1 and closes[i] > middle[i]:
                    position = 0
            signals[i] = position

    # Execute trades (long-only, next-bar close, commission on entry/exit)
    trades: list[BacktestTrade] = []
    equity = initial_capital
    position_shares = 0.0
    entry_price = 0.0
    entry_date = ""
    equity_curve: list[EquityPoint] = []

    benchmark_equity = _generate_benchmark_equity(price_data, initial_capital)

    for i in range(len(closes)):
        price = closes[i]
        date = dates[i]

        # Check for signal change (execute on next bar's close - no lookahead)
        current_signal = signals[i]
        prev_signal = signals[i - 1] if i > 0 else 0

        # Exit signal
        if position_shares > 0 and current_signal == 0 and prev_signal == 1:
            # Sell at current bar's close
            exit_price = price
            pnl = position_shares * (exit_price - entry_price)
            # Commission on exit
            commission = position_shares * exit_price * commission_pct
            pnl -= commission
            return_pct = (exit_price - entry_price) / entry_price * 100
            holding_days = i - dates.index(entry_date) if entry_date in dates else 0

            trades.append(
                BacktestTrade(
                    entry_date=entry_date,
                    exit_date=date,
                    entry_price=entry_price,
                    exit_price=exit_price,
                    shares=position_shares,
                    pnl=pnl,
                    return_pct=return_pct,
                    holding_days=holding_days,
                )
            )
            equity += position_shares * exit_price - commission
            position_shares = 0.0

        # Entry signal
        elif position_shares == 0 and current_signal == 1 and prev_signal == 0:
            # Buy at current bar's close
            entry_price = price
            entry_date = date
            # Calculate shares we can buy (after commission)
            available_cash = equity
            max_shares = available_cash / (price * (1 + commission_pct))
            position_shares = max_shares
            commission = position_shares * price * commission_pct
            equity -= position_shares * price + commission

        # Mark-to-market equity
        current_equity = equity
        if position_shares > 0:
            current_equity += position_shares * price

        # Drawdown
        peak_equity = max(eq.equity for eq in equity_curve) if equity_curve else initial_capital
        peak_equity = max(peak_equity, current_equity)
        drawdown_pct = (peak_equity - current_equity) / peak_equity * 100 if peak_equity > 0 else 0.0

        equity_curve.append(
            EquityPoint(
                date=date,
                equity=current_equity,
                drawdown_pct=drawdown_pct,
                benchmark_equity=benchmark_equity[i] if i < len(benchmark_equity) else initial_capital,
            )
        )

    # Close any open position on final bar
    if position_shares > 0:
        exit_price = closes[-1]
        pnl = position_shares * (exit_price - entry_price)
        commission = position_shares * exit_price * commission_pct
        pnl -= commission
        return_pct = (exit_price - entry_price) / entry_price * 100
        holding_days = len(closes) - 1 - dates.index(entry_date) if entry_date in dates else 0

        trades.append(
            BacktestTrade(
                entry_date=entry_date,
                exit_date=dates[-1],
                entry_price=entry_price,
                exit_price=exit_price,
                shares=position_shares,
                pnl=pnl,
                return_pct=return_pct,
                holding_days=holding_days,
            )
        )
        equity += position_shares * exit_price - commission
        position_shares = 0.0

    final_equity = equity

    # Calculate metrics
    total_return_pct = (final_equity - initial_capital) / initial_capital * 100
    benchmark_final = benchmark_equity[-1] if benchmark_equity else initial_capital
    benchmark_return_pct = (benchmark_final - initial_capital) / initial_capital * 100
    alpha_pct = total_return_pct - benchmark_return_pct

    num_days = len(price_data)
    cagr_pct = _calculate_cagr(initial_capital, final_equity, num_days) * 100

    # Daily returns for Sharpe
    daily_returns = []
    for i in range(1, len(equity_curve)):
        prev = equity_curve[i - 1].equity
        curr = equity_curve[i].equity
        if prev > 0:
            daily_returns.append((curr - prev) / prev)

    sharpe_ratio = _calculate_sharpe_ratio(daily_returns)
    max_drawdown_pct = _calculate_max_drawdown([eq.equity for eq in equity_curve])

    total_trades = len(trades)
    winning_trades = [t for t in trades if t.pnl > 0]
    losing_trades = [t for t in trades if t.pnl < 0]
    win_rate_pct = len(winning_trades) / total_trades * 100 if total_trades > 0 else 0.0

    gross_profit = sum(t.pnl for t in winning_trades)
    gross_loss = abs(sum(t.pnl for t in losing_trades))
    profit_factor = gross_profit / gross_loss if gross_loss > 0 else None

    avg_trade_return_pct = sum(t.return_pct for t in trades) / total_trades if total_trades > 0 else 0.0

    return BacktestResult(
        ticker=ticker,
        strategy=strategy,
        params=strategy_params,
        period=period,
        initial_capital=initial_capital,
        final_equity=final_equity,
        total_return_pct=total_return_pct,
        benchmark_return_pct=benchmark_return_pct,
        alpha_pct=alpha_pct,
        cagr_pct=cagr_pct,
        sharpe_ratio=sharpe_ratio,
        max_drawdown_pct=max_drawdown_pct,
        total_trades=total_trades,
        win_rate_pct=win_rate_pct,
        profit_factor=profit_factor,
        avg_trade_return_pct=avg_trade_return_pct,
        trades=trades,
        equity_curve=equity_curve,
    )