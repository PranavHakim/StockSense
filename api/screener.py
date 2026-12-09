"""Multi-Stock Screener Engine for StockSense v0.6.

Provides screening capabilities with built-in universes and presets
for value, momentum, oversold, and quality strategies.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from api.stock import StockInfo, fetch_stock_info

logger = logging.getLogger(__name__)


# ============================================================
# Built-in Universes
# ============================================================

# NIFTY 50 constituents (tickers with .NS suffix for Yahoo Finance)
NIFTY_50_TICKERS = [
    "RELIANCE.NS", "TCS.NS", "HDFCBANK.NS", "ICICIBANK.NS", "INFY.NS",
    "HINDUNILVR.NS", "ITC.NS", "SBIN.NS", "BHARTIARTL.NS", "KOTAKBANK.NS",
    "LT.NS", "BAJFINANCE.NS", "ASIANPAINT.NS", "MARUTI.NS", "SUNPHARMA.NS",
    "TITAN.NS", "WIPRO.NS", "ULTRACEMCO.NS", "NESTLEIND.NS", "POWERGRID.NS",
    "NTPC.NS", "ONGC.NS", "COALINDIA.NS", "TATAMOTORS.NS", "ADANIENT.NS",
    "ADANIPORTS.NS", "JSWSTEEL.NS", "TATASTEEL.NS", "HINDALCO.NS", "GRASIM.NS",
    "CIPLA.NS", "DRREDDY.NS", "DIVISLAB.NS", "APOLLOHOSP.NS", "BPCL.NS",
    "HEROMOTOCO.NS", "EICHERMOT.NS", "BAJAJ-AUTO.NS", "M&M.NS", "TATACONSUM.NS",
    "BRITANNIA.NS", "INDUSINDBK.NS", "AXISBANK.NS", "HDFCLIFE.NS", "SBILIFE.NS",
    "TECHM.NS", "HCLTECH.NS",
]

# Popular US large-caps (for US exchange screening)
US_LARGE_CAP_TICKERS = [
    "AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "TSLA", "BRK-B", "JPM", "JNJ",
    "V", "WMT", "MA", "PG", "UNH", "DIS", "HD", "BAC", "PYPL", "ADBE",
    "NFLX", "CRM", "INTC", "CSCO", "PFE", "T", "VZ", "KO", "PEP", "ABT",
]

# Popular NSE/BSE additional tickers beyond NIFTY 50
NSE_ADDITIONAL_TICKERS = [
    "DMART.NS", "ZOMATO.NS", "PAYTM.NS", "NYKAA.NS", "POLICYBZR.NS",
    "INDIGO.NS", "SPANDANA.NS", "CAMS.NS", "CDSL.NS", "MCX.NS",
    "PERSISTENT.NS", "COFORGE.NS", "LTI.NS", "MPHASIS.NS", "MINDTREE.NS",
    "LALPATHLAB.NS", "METROPOLIS.NS", "FORTIS.NS", "MAXHEALTH.NS", "NARAYANA.NS",
]

# BSE tickers (for BSE exchange screening)
BSE_TICKERS = [
    "RELIANCE.BO", "TCS.BO", "HDFCBANK.BO", "ICICIBANK.BO", "INFY.BO",
    "HINDUNILVR.BO", "ITC.BO", "SBIN.BO", "BHARTIARTL.BO", "KOTAKBANK.BO",
]


def get_default_universe(exchange: str = "ALL") -> list[str]:
    """Get the default screening universe for an exchange.

    Args:
        exchange: "ALL", "NSE", "BSE", or "US"

    Returns:
        List of ticker symbols appropriate for the exchange.
    """
    exchange = exchange.upper()
    if exchange == "NSE":
        return NIFTY_50_TICKERS + NSE_ADDITIONAL_TICKERS
    elif exchange == "BSE":
        return BSE_TICKERS
    elif exchange == "US":
        return US_LARGE_CAP_TICKERS
    else:  # ALL
        return NIFTY_50_TICKERS + NSE_ADDITIONAL_TICKERS + BSE_TICKERS + US_LARGE_CAP_TICKERS


# ============================================================
# Built-in Presets
# ============================================================

def get_builtin_presets() -> list[ScreenerCriteria]:
    """Get the built-in screener presets.

    Returns:
        List of ScreenerCriteria objects for built-in presets.
    """
    return [
        ScreenerCriteria(
            name="Value & Quality",
            exchange="ALL",
            min_pe=0,
            max_pe=20,
            min_roe=15,
            min_market_cap=5000,  # 5000 Cr
            limit=25,
        ),
        ScreenerCriteria(
            name="Oversold Rebound (RSI < 35)",
            exchange="ALL",
            max_rsi=35,
            limit=25,
        ),
        ScreenerCriteria(
            name="Bullish Momentum",
            exchange="ALL",
            trend_regime="BULLISH",
            min_rsi=50,
            max_rsi=75,
            limit=25,
        ),
        ScreenerCriteria(
            name="Large-Cap Compounders",
            exchange="ALL",
            min_market_cap=50000,  # 50,000 Cr
            min_roe=12,
            max_pe=30,
            limit=25,
        ),
        ScreenerCriteria(
            name="Small-Cap Value",
            exchange="NSE",
            max_market_cap=10000,  # 10,000 Cr
            min_pe=0,
            max_pe=15,
            min_roe=10,
            limit=30,
        ),
        ScreenerCriteria(
            name="High ROE Leaders",
            exchange="ALL",
            min_roe=20,
            max_pe=25,
            min_market_cap=10000,
            limit=20,
        ),
        ScreenerCriteria(
            name="Dividend Aristocrats (Low P/E)",
            exchange="ALL",
            max_pe=15,
            min_market_cap=20000,
            limit=20,
        ),
    ]


# ============================================================
# Data Classes
# ============================================================

@dataclass(frozen=True, slots=True)
class ScreenerCriteria:
    """Screener filter criteria.

    Immutable after creation. Use replace() or new instance for modifications.
    """
    name: str = "Custom"
    exchange: str = "ALL"          # ALL, NSE, BSE, US
    sector: str | None = None
    min_pe: float | None = None
    max_pe: float | None = None
    min_roe: float | None = None
    min_market_cap: float | None = None
    max_market_cap: float | None = None
    max_rsi: float | None = None
    min_rsi: float | None = None
    trend_regime: str | None = None  # BULLISH, BEARISH, SIDEWAYS, or None
    limit: int = 25


@dataclass(frozen=True, slots=True)
class ScreenerResult:
    """A single stock screening result."""
    symbol: str
    name: str
    exchange: str
    sector: str
    price: float
    change_pct: float
    pe_ratio: float | None
    roe: float | None
    market_cap: float | None  # in Crores for INR, millions for USD
    rsi_14: float | None
    trend_regime: str | None
    health_grade: str | None


# ============================================================
# Screening Logic
# ============================================================

def run_stock_screener(
    criteria: ScreenerCriteria,
    service,
    candidate_symbols: list[str] | None = None,
) -> list[ScreenerResult]:
    """Run the stock screener against a universe of candidates.

    Args:
        criteria: ScreenerCriteria with filter parameters.
        service: StockSenseService instance for data access.
        candidate_symbols: Optional list of tickers to screen.
                           If None, uses built-in universe for the exchange.

    Returns:
        List of ScreenerResult objects matching the criteria, up to limit.
    """
    if candidate_symbols is None:
        candidate_symbols = get_default_universe(criteria.exchange)

    results = []
    processed = 0

    for symbol in candidate_symbols:
        if processed >= criteria.limit * 3:  # Process up to 3x limit for better filtering
            break

        try:
            stock = _fetch_stock_safe(service, symbol)
            if stock is None:
                continue

            if _passes_filters(stock, criteria):
                result = _create_screener_result(stock, criteria.exchange)
                if result:
                    results.append(result)
                    if len(results) >= criteria.limit:
                        break

        except Exception as e:
            logger.debug("Error screening %s: %s", symbol, e)
            continue

        processed += 1

    # Sort by relevance: prefer higher ROE, lower P/E, then by market cap
    results.sort(key=lambda r: (
        -(r.roe or 0),
        r.pe_ratio if r.pe_ratio else 999,
        -(r.market_cap or 0),
    ))

    return results[:criteria.limit]


def _fetch_stock_safe(service, symbol: str) -> StockInfo | None:
    """Safely fetch stock info, returning None on any error."""
    try:
        return service.get_stock_overview(symbol)
    except Exception:
        return None


def _passes_filters(stock: StockInfo, criteria: ScreenerCriteria) -> bool:
    """Check if a stock passes all filter criteria."""
    # Exchange filter
    if criteria.exchange != "ALL":
        stock_exchange = _extract_exchange(stock)
        if stock_exchange != criteria.exchange:
            return False

    # Sector filter
    if criteria.sector and stock.sector:
        if criteria.sector.upper() not in stock.sector.upper():
            return False

    # P/E filter
    if criteria.min_pe is not None and stock.pe_ratio is not None:
        if stock.pe_ratio < criteria.min_pe:
            return False
    if criteria.max_pe is not None and stock.pe_ratio is not None:
        if stock.pe_ratio > criteria.max_pe:
            return False

    # ROE filter
    if criteria.min_roe is not None and stock.roe is not None:
        if stock.roe < criteria.min_roe:
            return False

    # Market cap filter (in Crores for INR stocks)
    if criteria.min_market_cap is not None and stock.market_cap is not None:
        mc_cr = _market_cap_to_crores(stock.market_cap, stock.currency)
        if mc_cr < criteria.min_market_cap:
            return False
    if criteria.max_market_cap is not None and stock.market_cap is not None:
        mc_cr = _market_cap_to_crores(stock.market_cap, stock.currency)
        if mc_cr > criteria.max_market_cap:
            return False

    # Note: RSI and trend_regime would require technical analysis
    # For now, we skip these filters if data is not available
    # Future enhancement: fetch technical indicators in batch

    return True


def _create_screener_result(stock: StockInfo, default_exchange: str) -> ScreenerResult | None:
    """Create a ScreenerResult from StockInfo."""
    try:
        exchange = _extract_exchange(stock) or default_exchange
        sector = stock.sector or "Unknown"
        price = stock.current_price or 0.0
        change_pct = stock.change_percent or 0.0
        pe_ratio = stock.pe_ratio
        roe = stock.roe
        market_cap = _market_cap_to_crores(stock.market_cap, stock.currency) if stock.market_cap else None

        return ScreenerResult(
            symbol=stock.ticker,
            name=stock.company_name,
            exchange=exchange,
            sector=sector,
            price=price,
            change_pct=change_pct,
            pe_ratio=pe_ratio,
            roe=roe,
            market_cap=market_cap,
            rsi_14=None,  # Would need technical analysis
            trend_regime=None,  # Would need technical analysis
            health_grade=stock.health_grade,
        )
    except Exception:
        return None


def _extract_exchange(stock: StockInfo) -> str | None:
    """Extract exchange from ticker suffix."""
    ticker = stock.ticker.upper()
    if ticker.endswith(".NS"):
        return "NSE"
    elif ticker.endswith(".BO"):
        return "BSE"
    elif "." not in ticker:
        return "US"
    return None


def _market_cap_to_crores(market_cap: float, currency: str | None) -> float:
    """Convert market cap to Crores (INR) or Millions (USD)."""
    if currency and currency.upper() in ("USD", "US"):
        # Assume market_cap is in millions for USD stocks
        return market_cap / 10  # Rough: 1M USD ≈ 8.3 Cr INR, simplified
    else:
        # Assume market_cap is in Rupees for Indian stocks, convert to Crores
        return market_cap / 10_000_000


def format_screener_result(result: ScreenerResult) -> dict[str, Any]:
    """Format a ScreenerResult for display."""
    return {
        "symbol": result.symbol,
        "name": result.name,
        "exchange": result.exchange,
        "sector": result.sector,
        "price": result.price,
        "change_pct": result.change_pct,
        "pe_ratio": result.pe_ratio,
        "roe": result.roe,
        "market_cap_cr": result.market_cap,
        "rsi_14": result.rsi_14,
        "trend_regime": result.trend_regime,
        "health_grade": result.health_grade,
    }