"""
Market data module for StockSense.

Provides the framework for:
- Market Overview
- Market Movers
- Global Indices
- Commodities
- Currency
"""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any
import logging

import yfinance as yf  # type: ignore

from core.cache import get_cached, set_cached
from core.cache_config import CACHE_ENABLED, CACHE_TTL_MARKET_SECONDS

# ============================================================
# Symbols
# ============================================================

INDIAN_INDICES = {
    "^NSEI": "NIFTY 50",
    "^BSESN": "SENSEX",
    "^NSEBANK": "BANK NIFTY",
    "^INDIAVIX": "INDIA VIX",
}

GLOBAL_INDICES = {
    "^DJI": "Dow Jones",
    "^IXIC": "NASDAQ",
    "^GSPC": "S&P 500",
    "^FTSE": "FTSE 100",
    "^N225": "Nikkei 225",
    "^HSI": "Hang Seng",
}

COMMODITIES = {
    "GC=F": "Gold",
    "SI=F": "Silver",
    "CL=F": "WTI Crude",
    "BZ=F": "Brent Crude",
    "NG=F": "Natural Gas",
}

CURRENCIES = {
    "INR=X": "USD/INR",
    "EURINR=X": "EUR/INR",
    "GBPINR=X": "GBP/INR",
    "JPYINR=X": "JPY/INR",
}

# ============================================================
# Exceptions
# ============================================================

class MarketDataError(Exception):
    """Raised when market data cannot be retrieved."""


# ============================================================
# Data Classes
# ============================================================

@dataclass(slots=True)
class MarketIndex:
    """Represents a stock market index."""

    name: str
    value: float
    change: float
    change_percent: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class MarketMover:
    """Represents a market gainer/loser/active stock."""

    company_name: str
    ticker: str
    price: float
    change_percent: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class Commodity:
    """Represents a commodity."""

    name: str
    price: float
    change_percent: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class CurrencyRate:
    """Represents a currency pair."""

    pair: str
    value: float
    change_percent: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class SectorPerformance:
    """Represents a market sector."""

    sector: str
    change_percent: float


# ============================================================
# Market Overview
# ============================================================

def fetch_market_overview() -> list[MarketIndex]:
    """Fetch live Indian market indices."""

    cache_key = "market:overview"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_MARKET_SECONDS)
        if cached is not None:
            return [MarketIndex(**item) for item in cached]

    symbols = INDIAN_INDICES

    try:
        data = yf.download(  # type: ignore
            tickers=list(symbols.keys()),
            period="5d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=False,
        )
    except Exception:
        logging.exception("Failed to download market overview.")
        return []

    if data is None or data.empty:
        return []

    indices: list[MarketIndex] = []

    for symbol, name in symbols.items():
        try:
            if symbol not in data.columns.get_level_values(0):
                continue

            df: Any = data[symbol]

            closes = df["Close"].dropna()

            if len(closes) < 2:
                continue

            latest = float(closes.iloc[-1])
            previous = float(closes.iloc[-2])

            change = latest - previous
            change_percent = (change / previous) * 100 if previous else 0.0

            indices.append(
                MarketIndex(
                    name=name,
                    value=latest,
                    change=change,
                    change_percent=change_percent,
                )
            )

        except Exception:
            logging.exception("Failed to fetch %s", symbol)

    # Cache the result (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and indices:
        set_cached(cache_key, [idx.to_dict() for idx in indices])

    return indices


# ============================================================
# Sector Performance
# ============================================================

def fetch_sector_performance() -> list[SectorPerformance]:
    """
    TODO:
    Sector-wise performance.
    """

    return []


# ============================================================
# Market Movers
# ============================================================

# Default number of gainers and losers returned by :func:`fetch_market_movers`.
DEFAULT_MOVERS_LIMIT = 10

# Yahoo Finance exchange codes for the supported Indian exchanges.
# NSI = NSE, BSE = BSE (as used by the yfinance EquityQuery screener).
_INDIAN_EXCHANGES = ("NSI", "BSE")


def fetch_market_movers(
    limit: int = DEFAULT_MOVERS_LIMIT,
) -> tuple[list[MarketMover], list[MarketMover]]:
    """Return genuine market-wide Indian day gainers and losers.

    Uses the yfinance :func:`yf.screen` screener with an :class:`EquityQuery`
    filtered to the Indian exchanges (``NSI``/``BSE``), sorted by daily
    percent change. Two network calls are made: one for gainers (positive
    change, descending) and one for losers (negative change, ascending).

    Each result is mapped to the existing :class:`MarketMover` dataclass
    carrying company name, ticker, price, and percentage change.

    Args:
        limit: Maximum number of gainers and losers to return (each).

    Returns:
        A ``(gainers, losers)`` tuple of movers. On any screener, network,
        or API failure both lists are empty so the caller can degrade
        gracefully without crashing.
    """
    limit = max(1, min(limit, 250))

    cache_key_gainers = f"market:movers:gainers:{limit}"
    cache_key_losers = f"market:movers:losers:{limit}"

    # Try cache first
    if CACHE_ENABLED:
        cached_gainers = get_cached(cache_key_gainers, CACHE_TTL_MARKET_SECONDS)
        cached_losers = get_cached(cache_key_losers, CACHE_TTL_MARKET_SECONDS)
        if cached_gainers is not None and cached_losers is not None:
            return (
                [MarketMover(**item) for item in cached_gainers],
                [MarketMover(**item) for item in cached_losers],
            )

    gainers = _screen_indian_movers(limit, descending=True)
    losers = _screen_indian_movers(limit, descending=False)

    # Cache the results (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and gainers:
        set_cached(cache_key_gainers, [m.to_dict() for m in gainers])
    if CACHE_ENABLED and losers:
        set_cached(cache_key_losers, [m.to_dict() for m in losers])

    return gainers, losers


def _screen_indian_movers(
    size: int,
    descending: bool,
) -> list[MarketMover]:
    """Screen Indian equities sorted by daily percent change.

    ``descending=True`` returns top gainers (largest positive change first);
    ``descending=False`` returns top losers (most negative change first).
    """
    direction = _gt_change(0.0) if descending else _lt_change(0.0)
    query = yf.EquityQuery(  # type: ignore[attr-defined]
        "and",
        [
            yf.EquityQuery("is-in", ["exchange", *_INDIAN_EXCHANGES]),  # type: ignore[attr-defined]
            direction,
        ],
    )

    try:
        result = yf.screen(  # type: ignore[attr-defined]
            query,
            size=size,
            sortField="percentchange",
            sortAsc=not descending,
        )
    except Exception:
        label = "gainers" if descending else "losers"
        logging.exception("Failed to screen Indian market %s.", label)
        return []

    quotes = _extract_quotes(result)
    movers: list[MarketMover] = []
    for quote in quotes:
        mover = _quote_to_mover(quote)
        if mover is not None:
            movers.append(mover)

    return movers[:size]


def _gt_change(value: float) -> Any:
    """Build an ``EquityQuery`` greater-than filter on percent change."""
    return yf.EquityQuery("gt", ["percentchange", value])  # type: ignore[attr-defined]


def _lt_change(value: float) -> Any:
    """Build an ``EquityQuery`` less-than filter on percent change."""
    return yf.EquityQuery("lt", ["percentchange", value])  # type: ignore[attr-defined]


def _extract_quotes(result: Any) -> list[Any]:
    """Return the list of quote dicts from a yfinance screener response."""
    if not isinstance(result, dict):
        return []
    quotes = result.get("quotes") or []
    return quotes if isinstance(quotes, list) else []


def _quote_to_mover(quote: Any) -> MarketMover | None:
    """Convert a yfinance screener quote dict into a :class:`MarketMover`."""
    if not isinstance(quote, dict):
        return None

    symbol = str(quote.get("symbol") or "").strip()
    if not symbol:
        return None

    name = (
        quote.get("longName")
        or quote.get("shortName")
        or symbol
    )
    change_percent = _to_float(quote.get("regularMarketChangePercent"))
    price = _to_float(quote.get("regularMarketPrice"))

    if change_percent is None or price is None:
        return None

    return MarketMover(
        company_name=str(name),
        ticker=symbol,
        price=price,
        change_percent=change_percent,
    )


def _to_float(value: Any) -> float | None:
    """Return ``value`` as a float, or ``None`` when not coercible."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


# ============================================================
# Global Indices
# ============================================================

def fetch_global_indices() -> list[MarketIndex]:
    """Fetch live major global market indices.

    Downloads the daily closes for the symbols in :data:`GLOBAL_INDICES`
    (Dow Jones, NASDAQ, S&P 500, FTSE 100, Nikkei 225, Hang Seng) and maps
    each to a :class:`MarketIndex` carrying the current value, absolute
    change, and daily percentage change relative to the previous close.

    Returns an empty list when the download fails or no data is available
    so the caller can degrade gracefully without crashing.
    """
    cache_key = "market:global_indices"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_MARKET_SECONDS)
        if cached is not None:
            return [MarketIndex(**item) for item in cached]

    result = _fetch_indices(GLOBAL_INDICES, "global indices")

    # Cache the result (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and result:
        set_cached(cache_key, [idx.to_dict() for idx in result])

    return result


def _fetch_indices(
    symbols: dict[str, str],
    label: str,
) -> list[MarketIndex]:
    """Fetch and transform index closes for the given symbols.

    Shared helper used by the Market Overview and Global Indices features.
    """
    try:
        data = yf.download(  # type: ignore
            tickers=list(symbols.keys()),
            period="5d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=False,
        )
    except Exception:
        logging.exception("Failed to download %s.", label)
        return []

    if data is None or data.empty:
        return []

    indices: list[MarketIndex] = []

    for symbol, name in symbols.items():
        try:
            if symbol not in data.columns.get_level_values(0):
                continue

            df: Any = data[symbol]

            closes = df["Close"].dropna()

            if len(closes) < 2:
                continue

            latest = float(closes.iloc[-1])
            previous = float(closes.iloc[-2])

            change = latest - previous
            change_percent = (change / previous) * 100 if previous else 0.0

            indices.append(
                MarketIndex(
                    name=name,
                    value=latest,
                    change=change,
                    change_percent=change_percent,
                )
            )

        except Exception:
            logging.exception("Failed to fetch %s", symbol)

    return indices


# ============================================================
# Commodities
# ============================================================

# Yahoo Finance futures symbols for the commodities shown by StockSense.
COMMODITY_SYMBOLS = {
    "GC=F": "Gold",
    "SI=F": "Silver",
    "CL=F": "Crude Oil",
}


def fetch_commodities() -> list[Commodity]:
    """Fetch live commodity futures prices.

    Downloads the daily closes for Gold (``GC=F``), Silver (``SI=F``), and
    Crude Oil (``CL=F``) via :func:`yf.download` and maps each to a
    :class:`Commodity` carrying the latest price and the daily percentage
    change relative to the previous close.

    Returns an empty list when the download fails or no data is available
    so the caller can degrade gracefully without crashing.
    """
    cache_key = "market:commodities"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_MARKET_SECONDS)
        if cached is not None:
            return [Commodity(**item) for item in cached]

    try:
        data = yf.download(  # type: ignore
            tickers=list(COMMODITY_SYMBOLS.keys()),
            period="5d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=False,
        )
    except Exception:
        logging.exception("Failed to download commodities.")
        return []

    if data is None or data.empty:
        return []

    commodities: list[Commodity] = []

    for symbol, name in COMMODITY_SYMBOLS.items():
        try:
            if symbol not in data.columns.get_level_values(0):
                continue

            df: Any = data[symbol]

            closes = df["Close"].dropna()

            if len(closes) < 2:
                continue

            latest = float(closes.iloc[-1])
            previous = float(closes.iloc[-2])

            change_percent = (
                ((latest - previous) / previous) * 100 if previous else 0.0
            )

            commodities.append(
                Commodity(
                    name=name,
                    price=latest,
                    change_percent=change_percent,
                )
            )

        except Exception:
            logging.exception("Failed to fetch %s", symbol)

    # Cache the result (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and commodities:
        set_cached(cache_key, [c.to_dict() for c in commodities])

    return commodities


# ============================================================
# Currency Rates
# ============================================================

def fetch_currency_rates() -> list[CurrencyRate]:
    """Fetch live currency exchange rates against the Indian Rupee.

    Downloads the daily closes for the symbols in :data:`CURRENCIES`
    (USD/INR, EUR/INR, GBP/INR, JPY/INR) via :func:`yf.download` and maps
    each to a :class:`CurrencyRate` carrying the latest exchange rate and
    the daily percentage change relative to the previous close.

    Returns an empty list when the download fails or no data is available
    so the caller can degrade gracefully without crashing.
    """
    cache_key = "market:currency_rates"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_MARKET_SECONDS)
        if cached is not None:
            return [CurrencyRate(**item) for item in cached]

    try:
        data = yf.download(  # type: ignore
            tickers=list(CURRENCIES.keys()),
            period="5d",
            interval="1d",
            group_by="ticker",
            auto_adjust=False,
            progress=False,
            threads=False,
        )
    except Exception:
        logging.exception("Failed to download currency rates.")
        return []

    if data is None or data.empty:
        return []

    rates: list[CurrencyRate] = []

    for symbol, pair in CURRENCIES.items():
        try:
            if symbol not in data.columns.get_level_values(0):
                continue

            df: Any = data[symbol]

            closes = df["Close"].dropna()

            if len(closes) < 2:
                continue

            latest = float(closes.iloc[-1])
            previous = float(closes.iloc[-2])

            change_percent = (
                ((latest - previous) / previous) * 100 if previous else 0.0
            )

            rates.append(
                CurrencyRate(
                    pair=pair,
                    value=latest,
                    change_percent=change_percent,
                )
            )

        except Exception:
            logging.exception("Failed to fetch %s", symbol)

    # Cache the result (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and rates:
        set_cached(cache_key, [r.to_dict() for r in rates])

    return rates