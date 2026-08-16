"""Shared helpers for the StockSense test suite.

Everything here is deterministic and offline. The helpers build the
lightweight fake objects (``yfinance`` Tickers, ``pandas`` DataFrames)
that the production code paths touch, so tests never reach the network.
"""

from __future__ import annotations

from typing import Any, Iterable

import pandas as pd


class FakeTicker:
    """A minimal stand-in for ``yfinance.Ticker`` used by api/stock.py.

    Only the attributes read by the v0.3 stock features are populated:
    ``info`` (dict), ``major_holders`` (DataFrame), ``quarterly_income_stmt``
    (DataFrame), ``dividends`` (Series), and ``history`` (method -> DataFrame).
    """

    def __init__(
        self,
        info: dict[str, Any] | None = None,
        major_holders: pd.DataFrame | None = None,
        quarterly_income_stmt: pd.DataFrame | None = None,
        dividends: pd.Series | None = None,
        history_df: pd.DataFrame | None = None,
    ) -> None:
        self.info: dict[str, Any] = info or {}
        self.major_holders = major_holders
        self.quarterly_income_stmt = quarterly_income_stmt
        self.dividends = dividends
        self._history_df = history_df

    def history(self, **_: Any) -> pd.DataFrame:
        """Return the DataFrame provided at construction."""
        return self._history_df if self._history_df is not None else pd.DataFrame()


def make_major_holders(
    insiders: float | None = 0.20,
    institutions: float | None = 0.30,
    institutions_float: float | None = None,
    institutions_count: int | None = None,
) -> pd.DataFrame:
    """Build a yfinance-compatible ``major_holders`` DataFrame.

    Rows are a ``Breakdown`` index with a single ``Value`` column, matching
    the shape parsed by ``_fill_major_holders``.
    """
    rows: list[tuple[str, Any]] = [
        ("insidersPercentHeld", insiders),
        ("institutionsPercentHeld", institutions),
    ]
    if institutions_float is not None:
        rows.append(("institutionsFloatPercentHeld", institutions_float))
    if institutions_count is not None:
        rows.append(("institutionsCount", institutions_count))
    df = pd.DataFrame(rows, columns=["Breakdown", "Value"])
    df = df.set_index("Breakdown")
    df.index.name = None
    return df


def make_quarterly_income_stmt(
    quarters: Iterable[tuple[str, dict[str, float | None]]],
) -> pd.DataFrame:
    """Build a quarterly income-statement DataFrame.

    ``quarters`` is an iterable of ``(period_end_iso, {metric: value})``
    pairs ordered most-recent first. Returns a DataFrame whose columns are
    pandas Timestamps (most-recent first) and whose index is metric names.
    """
    columns: list[pd.Timestamp] = []
    data: dict[str, list[Any]] = {}
    metrics: list[str] = []
    for period_end, metric_values in quarters:
        ts = pd.Timestamp(period_end)
        columns.append(ts)
        for metric, value in metric_values.items():
            if metric not in data:
                data[metric] = []
                metrics.append(metric)
    # Pad rows to the number of columns before filling.
    for metric in metrics:
        data[metric] = [None] * len(columns)
    for idx, (_period_end, metric_values) in enumerate(quarters):
        for metric, value in metric_values.items():
            data[metric][idx] = value
    df = pd.DataFrame(data, index=columns).T
    return df


def make_dividends(amounts: Iterable[tuple[str, float]]) -> pd.Series:
    """Build a yfinance-compatible ``dividends`` Series (oldest first)."""
    dates = [pd.Timestamp(d) for d, _ in amounts]
    values = [v for _, v in amounts]
    series = pd.Series(values, index=pd.DatetimeIndex(dates, name="Date"))
    series.name = "Dividends"
    return series


def make_history(closes: Iterable[tuple[str, float]]) -> pd.DataFrame:
    """Build a yfinance-compatible ``history()`` DataFrame (oldest first).

    Includes the columns read by the app (Close) plus the fallback columns
    that yfinance normally returns.
    """
    dates = [pd.Timestamp(d) for d, _ in closes]
    df = pd.DataFrame(
        {
            "Open": [float(c) for _, c in closes],
            "High": [float(c) for _, c in closes],
            "Low": [float(c) for _, c in closes],
            "Close": [float(c) for _, c in closes],
            "Volume": [0 for _ in closes],
            "Dividends": [0.0 for _ in closes],
            "Stock Splits": [0.0 for _ in closes],
        },
        index=pd.DatetimeIndex(dates, name="Date"),
    )
    return df


def make_multi_download(symbols_closes: dict[str, list[float]]) -> pd.DataFrame:
    """Build a yfinance ``download()`` result for several symbols.

    Returns a multi-level-column DataFrame keyed by symbol then OHLC column,
    with at least two daily closes per symbol so the change calculation works.
    """
    panels: dict[str, pd.DataFrame] = {}
    for symbol, closes in symbols_closes.items():
        dates = pd.date_range(end="2026-01-10", periods=len(closes), freq="B")
        panels[symbol] = pd.DataFrame(
            {
                "Open": closes,
                "High": closes,
                "Low": closes,
                "Close": closes,
            },
            index=pd.DatetimeIndex(dates, name="Date"),
        )
    return pd.concat(panels, axis=1)
