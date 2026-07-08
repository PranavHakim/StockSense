"""Stock data access using yfinance."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

import yfinance as yf

from utils import normalize_indian_ticker, to_float


class StockDataError(Exception):
    """Raised when stock data cannot be fetched or understood."""


@dataclass(slots=True)
class StockInfo:
    """Clean stock information used by the display and export layers."""

    company_name: str
    ticker: str
    current_price: float | None
    previous_close: float | None
    todays_high: float | None
    todays_low: float | None
    todays_change_percent: float | None
    market_cap: float | None
    fifty_two_week_high: float | None
    fifty_two_week_low: float | None
    volume: int | None
    currency: str
    exchange: str

    def to_dict(self) -> dict[str, Any]:
        """Return stock information as a plain dictionary."""
        return asdict(self)


def fetch_stock_info(query: str) -> StockInfo:
    """Fetch stock details from Yahoo Finance."""
    ticker_symbol = normalize_indian_ticker(query)
    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    try:
        ticker = yf.Ticker(ticker_symbol)
        info = ticker.info or {}
        history = ticker.history(period="5d")
    except Exception as exc:
        raise StockDataError(
            "Could not reach Yahoo Finance. Please check your internet connection."
        ) from exc

    if not info and history.empty:
        raise StockDataError(f"No data found for {ticker_symbol}.")

    current_price = _first_number(
        info.get("currentPrice"),
        info.get("regularMarketPrice"),
        _latest_history_value(history, "Close"),
    )
    previous_close = _first_number(
        info.get("previousClose"),
        info.get("regularMarketPreviousClose"),
        _previous_history_close(history),
    )

    if current_price is None and previous_close is None:
        raise StockDataError(
            f"No usable price data found for {ticker_symbol}. Try another ticker."
        )

    change_percent = _calculate_change_percent(current_price, previous_close)

    volume = _first_number(info.get("volume"), _latest_history_value(history, "Volume"))

    return StockInfo(
        company_name=str(info.get("longName") or info.get("shortName") or ticker_symbol),
        ticker=ticker_symbol,
        current_price=current_price,
        previous_close=previous_close,
        todays_high=_first_number(
            info.get("dayHigh"),
            info.get("regularMarketDayHigh"),
            _latest_history_value(history, "High"),
        ),
        todays_low=_first_number(
            info.get("dayLow"),
            info.get("regularMarketDayLow"),
            _latest_history_value(history, "Low"),
        ),
        todays_change_percent=change_percent,
        market_cap=to_float(info.get("marketCap")),
        fifty_two_week_high=_first_number(
            info.get("fiftyTwoWeekHigh"),
            info.get("fiftyTwoWeekHighChange"),
        ),
        fifty_two_week_low=to_float(info.get("fiftyTwoWeekLow")),
        volume=int(volume) if volume is not None else None,
        currency=str(info.get("currency") or "INR"),
        exchange=str(info.get("exchange") or info.get("fullExchangeName") or "NSE"),
    )


def _first_number(*values: Any) -> float | None:
    """Return the first value that can be converted to a float."""
    for value in values:
        number = to_float(value)
        if number is not None:
            return number
    return None


def _latest_history_value(history: Any, column: str) -> float | None:
    """Return the latest value from a yfinance history dataframe."""
    if history is None or history.empty or column not in history:
        return None
    return to_float(history[column].dropna().iloc[-1])


def _previous_history_close(history: Any) -> float | None:
    """Return the previous close from history when available."""
    if history is None or history.empty or "Close" not in history:
        return None
    closes = history["Close"].dropna()
    if len(closes) >= 2:
        return to_float(closes.iloc[-2])
    return None


def _calculate_change_percent(
    current_price: float | None,
    previous_close: float | None,
) -> float | None:
    """Calculate daily percentage change."""
    if current_price is None or previous_close in (None, 0):
        return None
    return ((current_price - previous_close) / previous_close) * 100
