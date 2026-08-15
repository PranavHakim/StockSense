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

from dataclasses import dataclass
from typing import Any
import logging

import yfinance as yf  # type: ignore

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


@dataclass(slots=True)
class MarketMover:
    """Represents a market gainer/loser/active stock."""

    company_name: str
    ticker: str
    price: float
    change_percent: float


@dataclass(slots=True)
class Commodity:
    """Represents a commodity."""

    name: str
    price: float
    change_percent: float


@dataclass(slots=True)
class CurrencyRate:
    """Represents a currency pair."""

    pair: str
    value: float
    change_percent: float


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