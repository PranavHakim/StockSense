"""Stock data access using yfinance."""

from __future__ import annotations

from dataclasses import dataclass, asdict, field
from typing import Any
import logging

import yfinance as yf

from utils.utils import normalize_indian_ticker, to_float
from core.cache import get_cached, set_cached
from core.cache_config import CACHE_ENABLED, CACHE_TTL_STOCK_SECONDS


# Maximum number of quarters to display/render in the quarterly results table.
MAX_QUARTERS_DISPLAY = 4

# Maximum number of dividend payments to display/render in the dividend table.
MAX_DIVIDENDS_DISPLAY = 12

# Default period for historical price charts (accepted yfinance periods:
# "1mo", "3mo", "6mo", "1y", "2y", "5y").
HISTORY_DEFAULT_PERIOD = "1y"


def _clean_float(value: Any) -> float | None:
    """Coerce ``value`` to float, returning ``None`` for NaN/inf.

    ``utils.utils.to_float`` returns ``float('nan')`` for NaN inputs (it only
    catches ``TypeError``/``ValueError``), so callers that pull values out of
    pandas DataFrames use this helper to keep the "missing == None" contract
    that the display layer relies on (rendering "N/A" rather than "nan").
    """
    number = to_float(value)
    if number is None:
        return None
    if number != number:  # NaN check (NaN != NaN).
        return None
    if number in (float("inf"), float("-inf")):
        return None
    return number


class StockDataError(Exception):
    """Raised when stock data cannot be fetched or understood."""


@dataclass(slots=True)
class StockInfo:
    """Clean stock information used by the display and export layers."""

    # Basic Information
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

    # Company Profile
    sector: str | None = None
    industry: str | None = None
    website: str | None = None
    city: str | None = None
    country: str | None = None
    employees: int | None = None
    business_summary: str | None = None
    market_cap_category: str | None = None

    # Identity
    isin: str | None = None
    ceo: str | None = None

    # Contact
    address: str | None = None
    phone: str | None = None

    # Size
    enterprise_value: float | None = None

    # Valuation
    trailing_pe: float | None = None
    forward_pe: float | None = None
    book_value: float | None = None
    price_to_book: float | None = None
    beta: float | None = None

    # Profitability
    return_on_equity: float | None = None
    return_on_assets: float | None = None
    profit_margin: float | None = None
    operating_margin: float | None = None
    gross_margin: float | None = None

    # Growth
    revenue_growth: float | None = None

    # Income
    dividend_yield: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return stock information as a plain dictionary."""
        return asdict(self)


@dataclass(slots=True)
class ShareholdingPattern:
    """Available shareholder ownership breakdown for a company.

    All fields are optional because Yahoo Finance may not report every
    metric for every ticker. Callers and the display layer should treat
    ``None`` as "unavailable" rather than "zero".
    """

    promoters_percent: float | None = None
    institutional_percent: float | None = None
    institutional_float_percent: float | None = None
    institutions_count: int | None = None
    float_shares: int | None = None
    shares_outstanding: int | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class QuarterlyResult:
    """One quarter's headline financial results.

    ``period_end`` is an ISO date string (``YYYY-MM-DD``). All monetary
    fields are in the company's reporting currency and are optional
    because Yahoo Finance does not report every metric for every ticker.
    A ``None`` value means "unavailable", never "zero".
    """

    period_end: str
    total_revenue: float | None = None
    operating_income: float | None = None
    net_income: float | None = None
    ebitda: float | None = None
    diluted_eps: float | None = None
    basic_eps: float | None = None

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class QuarterlyResults:
    """A company's most recent quarterly results.

    ``currency`` is the reporting currency code reported by Yahoo Finance
    (e.g. ``"INR"``), or ``"INR"`` as a safe default when unavailable.
    ``quarters`` is ordered most-recent first and may be empty when no
    quarterly income statement is published.
    """

    currency: str = "INR"
    quarters: list[QuarterlyResult] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> QuarterlyResults:
        """Reconstruct QuarterlyResults from a dictionary.

        Ensures ``quarters`` is a list of ``QuarterlyResult`` instances.
        """
        quarters_data = data.get("quarters") or []
        quarters = [
            q if isinstance(q, QuarterlyResult) else QuarterlyResult(**q)
            for q in quarters_data
        ]
        return cls(
            currency=data.get("currency", "INR"),
            quarters=quarters,
        )


@dataclass(slots=True)
class DividendPayment:
    """A single historical dividend payment.

    ``date`` is an ISO date string (``YYYY-MM-DD``). ``amount`` is the
    per-share dividend in the company's reporting currency. Both are
    populated from yfinance and are never fabricated.
    """

    date: str
    amount: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class DividendHistory:
    """A company's recent dividend payments.

    ``currency`` is the reporting currency code reported by Yahoo
    Finance (e.g. ``"INR"``), or ``"INR"`` as a safe default when
    unavailable. ``payments`` is ordered most-recent first and may be
    empty when the company pays no dividends.
    """

    currency: str = "INR"
    payments: list[DividendPayment] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class HistoricalPrice:
    """A single daily historical price point.

    ``date`` is an ISO date string (``YYYY-MM-DD``) and ``close`` is the
    adjusted closing price in the company's reporting currency. Values
    come directly from yfinance and are never fabricated or interpolated.
    """

    date: str
    close: float

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


@dataclass(slots=True)
class HistoricalPrices:
    """Daily closing prices for charting over a chosen period.

    ``currency`` is the reporting currency code (e.g. ``"INR"``) or
    ``"INR"`` as a safe default. ``period`` is the yfinance period string
    that was requested (e.g. ``"1y"``). ``prices`` is ordered oldest first
    (so the latest price is ``prices[-1]``) and may be empty when no
    historical data is available.
    """

    currency: str = "INR"
    period: str = HISTORY_DEFAULT_PERIOD
    prices: list[HistoricalPrice] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        """Return as a plain dictionary for JSON serialization."""
        return asdict(self)


def fetch_stock_info(query: str) -> StockInfo:
    """Fetch stock details from Yahoo Finance."""

    ticker_symbol = normalize_indian_ticker(query)

    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    cache_key = f"stock:info:{ticker_symbol}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_STOCK_SECONDS)
        if cached is not None:
            return StockInfo(**cached)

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

    change_percent = _calculate_change_percent(
        current_price,
        previous_close,
    )

    volume = _first_number(
        info.get("volume"),
        _latest_history_value(history, "Volume"),
    )

    result = StockInfo(
        company_name=str(
            info.get("longName")
            or info.get("shortName")
            or ticker_symbol
        ),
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
            info.get("regularMarketDayHigh"),
        ),
        fifty_two_week_low=to_float(
            info.get("fiftyTwoWeekLow")
        ),
        volume=int(volume) if volume is not None else None,
        currency=str(info.get("currency") or "INR"),
        exchange=str(
            info.get("exchange")
            or info.get("fullExchangeName")
            or "NSE"
        ),

        # =====================================================
        # Company Profile
        # =====================================================

        sector=info.get("sector"),
        industry=info.get("industry"),
        website=info.get("website"),
        city=info.get("city"),
        country=info.get("country"),
        employees=info.get("fullTimeEmployees"),
        business_summary=info.get("longBusinessSummary"),
        market_cap_category=_market_cap_category(
            to_float(info.get("marketCap"))
        ),

        # =====================================================
        # Identity
        # =====================================================

        isin=info.get("isin"),
        ceo=(
            info.get("companyOfficers", [{}])[0].get("name")
            if info.get("companyOfficers")
            else None
        ),

        # =====================================================
        # Contact
        # =====================================================

        address=info.get("address1"),
        phone=info.get("phone"),

        # =====================================================
        # Company Size
        # =====================================================

        enterprise_value=to_float(
            info.get("enterpriseValue")
        ),

        # =====================================================
        # Valuation
        # =====================================================

        trailing_pe=to_float(
            info.get("trailingPE")
        ),
        forward_pe=to_float(
            info.get("forwardPE")
        ),
        book_value=to_float(
            info.get("bookValue")
        ),
        price_to_book=to_float(
            info.get("priceToBook")
        ),
        beta=to_float(
            info.get("beta")
        ),

        # =====================================================
        # Profitability
        # =====================================================

        return_on_equity=to_float(
            info.get("returnOnEquity")
        ),
        return_on_assets=to_float(
            info.get("returnOnAssets")
        ),
        profit_margin=to_float(
            info.get("profitMargins")
        ),
        operating_margin=to_float(
            info.get("operatingMargins")
        ),
        gross_margin=to_float(
            info.get("grossMargins")
        ),

        # =====================================================
        # Growth
        # =====================================================

        revenue_growth=to_float(
            info.get("revenueGrowth")
        ),

        # =====================================================
        # Income
        # =====================================================

        dividend_yield=to_float(
            info.get("dividendYield")
        ),
    )

    # Cache the result
    if CACHE_ENABLED:
        set_cached(cache_key, result.to_dict())

    return result


def _first_number(*values: Any) -> float | None:
    """Return the first value that can be converted to a float."""

    for value in values:
        number = to_float(value)

        if number is not None:
            return number

    return None


def _latest_history_value(
    history: Any,
    column: str,
) -> float | None:
    """Return the latest value from history."""

    if history is None or history.empty or column not in history:
        return None

    return to_float(history[column].dropna().iloc[-1])


def _previous_history_close(
    history: Any,
) -> float | None:
    """Return previous close."""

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

    return (
        (current_price - previous_close)
        / previous_close
        * 100
    )


def _market_cap_category(
    market_cap: float | None,
) -> str | None:
    """Return market-cap category."""

    if market_cap is None:
        return None

    if market_cap >= 200_000_000_000:
        return "Large Cap"

    if market_cap >= 50_000_000_000:
        return "Mid Cap"

    return "Small Cap"


def fetch_shareholding_pattern(query: str) -> ShareholdingPattern:
    """Fetch shareholder ownership breakdown from Yahoo Finance.

    Uses ``yf.Ticker(query).major_holders`` (insider/promoter %,
    institutional %, institutional float %, institutional count) and
    ``ticker.info`` (float shares, shares outstanding). Yahoo Finance does
    not expose top-holder lists for Indian tickers, so only the aggregate
    breakdown is returned; unavailable fields remain ``None``.

    On any network or parsing failure an empty :class:`ShareholdingPattern`
    is returned so the caller can display "unavailable" without crashing.
    """
    ticker_symbol = normalize_indian_ticker(query)
    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    cache_key = f"stock:shareholding:{ticker_symbol}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_STOCK_SECONDS)
        if cached is not None:
            return ShareholdingPattern(**cached)

    pattern = ShareholdingPattern()

    try:
        ticker = yf.Ticker(ticker_symbol)
        major = ticker.major_holders
    except Exception:
        logging.exception("Failed to fetch major holders for %s.", ticker_symbol)
        return pattern

    _fill_major_holders(pattern, major)

    try:
        info = ticker.info or {}
    except Exception:  # pragma: no cover - defensive
        logging.exception("Failed to fetch info for shareholding %s.", ticker_symbol)
        info = {}

    float_shares = to_float(info.get("floatShares"))
    if float_shares is not None:
        pattern.float_shares = int(float_shares)

    shares_outstanding = to_float(info.get("sharesOutstanding"))
    if shares_outstanding is not None:
        pattern.shares_outstanding = int(shares_outstanding)

    # Cache the result
    if CACHE_ENABLED:
        set_cached(cache_key, pattern.to_dict())

    return pattern


# yfinance quarterly income-statement row keys that map to QuarterlyResult
# fields. Total Revenue is preferred over Operating Revenue when both exist.
_QUARTERLY_METRIC_KEYS = {
    "total_revenue": ("Total Revenue", "Operating Revenue"),
    "operating_income": ("Operating Income",),
    "net_income": ("Net Income",),
    "ebitda": ("EBITDA", "Normalized EBITDA"),
    "diluted_eps": ("Diluted EPS",),
    "basic_eps": ("Basic EPS",),
}


def fetch_quarterly_results(query: str) -> QuarterlyResults:
    """Fetch the most recent quarterly income-statement results.

    Uses ``yf.Ticker(query).quarterly_income_stmt`` (the modern
    yfinancial income-statement API), which returns a pandas DataFrame
    whose rows are metric names and whose columns are quarter-end
    Timestamps (most-recent first).

    Only the most recent ``MAX_QUARTERS_DISPLAY`` quarters are kept so
    the table stays readable on a terminal. Missing metrics stay ``None``
    and are rendered as "N/A" by the display layer rather than fabricated.

    On any network or parsing failure an empty :class:`QuarterlyResults`
    is returned so the caller can show "unavailable" without crashing.
    """
    ticker_symbol = normalize_indian_ticker(query)
    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    cache_key = f"stock:quarterly:{ticker_symbol}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_STOCK_SECONDS)
        if cached is not None:
            return QuarterlyResults.from_dict(cached)

    results = QuarterlyResults()

    try:
        ticker = yf.Ticker(ticker_symbol)
        df = ticker.quarterly_income_stmt
    except Exception:
        logging.exception(
            "Failed to fetch quarterly income stmt for %s.", ticker_symbol
        )
        return results

    if df is None:
        return results
    try:
        if df.empty:
            return results
    except AttributeError:
        return results

    # Reporting currency: Yahoo sometimes exposes it via ticker.info.
    try:
        currency = (ticker.info or {}).get("currency")
        if isinstance(currency, str) and currency:
            results.currency = currency
    except Exception:  # pragma: no cover - defensive
        logging.exception("Failed to read currency for %s.", ticker_symbol)

    # Map every available row key -> metric name for O(1) lookup.
    index_set = {str(idx) for idx in df.index}
    key_lookup: dict[str, str] = {}
    for field_name, candidates in _QUARTERLY_METRIC_KEYS.items():
        for candidate in candidates:
            if candidate in index_set:
                key_lookup[field_name] = candidate
                break

    # Columns are quarter-end Timestamps, already ordered most-recent first.
    for column in list(df.columns)[:MAX_QUARTERS_DISPLAY]:
        period_end = column.strftime("%Y-%m-%d") if hasattr(column, "strftime") else str(column)
        quarter = QuarterlyResult(period_end=period_end)

        for field_name, row_key in key_lookup.items():
            value = _clean_float(df.loc[row_key, column])
            setattr(quarter, field_name, value)

        results.quarters.append(quarter)

    # Cache the result (only if non-empty to prevent cache poisoning)
    if CACHE_ENABLED and results.quarters:
        set_cached(cache_key, results.to_dict())

    return results


def fetch_dividend_history(query: str) -> DividendHistory:
    """Fetch the most recent dividend payments.

    Uses ``yf.Ticker(query).dividends``, which returns a pandas Series
    indexed by payment date (timezone-aware, ordered oldest first) whose
    values are the per-share dividend amounts in the company's reporting
    currency.

    Only the most recent ``MAX_DIVIDENDS_DISPLAY`` payments are kept so
    the table stays readable on a terminal. Amounts come directly from
    yfinance and are never fabricated; no yield is computed.

    On any network or parsing failure, or when the company pays no
    dividends, an empty :class:`DividendHistory` is returned so the
    caller can show "No dividend history available" without crashing.
    """
    ticker_symbol = normalize_indian_ticker(query)
    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    cache_key = f"stock:dividends:{ticker_symbol}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_STOCK_SECONDS)
        if cached is not None:
            return DividendHistory(**cached)

    history = DividendHistory()

    try:
        ticker = yf.Ticker(ticker_symbol)
        series = ticker.dividends
    except Exception:
        logging.exception(
            "Failed to fetch dividends for %s.", ticker_symbol
        )
        return history

    if series is None:
        return history
    try:
        if series.empty:
            return history
    except AttributeError:
        return history

    # Reporting currency: Yahoo sometimes exposes it via ticker.info.
    try:
        currency = (ticker.info or {}).get("currency")
        if isinstance(currency, str) and currency:
            history.currency = currency
    except Exception:  # pragma: no cover - defensive
        logging.exception(
            "Failed to read currency for dividends %s.", ticker_symbol
        )

    # Series is ordered oldest first; take the most recent payments.
    recent = series.tail(MAX_DIVIDENDS_DISPLAY)
    for date, amount in recent.items():
        iso_date = (
            date.strftime("%Y-%m-%d")
            if hasattr(date, "strftime")
            else str(date)[:10]
        )
        value = _clean_float(amount)
        if value is None or value == 0:
            # Skip zero/NaN entries yfinance occasionally emits.
            continue
        history.payments.append(DividendPayment(date=iso_date, amount=value))

    history.payments.reverse()  # most recent first for display

    # Cache the result
    if CACHE_ENABLED:
        set_cached(cache_key, history.to_dict())

    return history


# yfinance periods accepted by fetch_historical_prices. The list is used to
# validate caller-provided values so an unsupported period never reaches the
# network layer.
HISTORY_PERIODS = ("1mo", "3mo", "6mo", "1y", "2y", "5y")


def fetch_historical_prices(
    query: str, period: str = HISTORY_DEFAULT_PERIOD
) -> HistoricalPrices:
    """Fetch daily closing prices for charting.

    Uses ``yf.Ticker(query).history(period=period)``, which returns a
    pandas DataFrame indexed by trading day (ordered oldest first) with
    a ``Close`` column of adjusted closing prices in the company's
    reporting currency. Closing prices come directly from yfinance and
    are never fabricated or interpolated; missing/NaN rows are skipped.

    On any network or parsing failure, or when no rows are returned for
    the period, an empty :class:`HistoricalPrices` is returned so the
    caller can show a clean "unavailable" message without crashing.
    """
    ticker_symbol = normalize_indian_ticker(query)
    if not ticker_symbol:
        raise StockDataError("Please enter a stock name or ticker.")

    safe_period = period if period in HISTORY_PERIODS else HISTORY_DEFAULT_PERIOD
    cache_key = f"stock:history:{ticker_symbol}:{safe_period}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_STOCK_SECONDS)
        if cached is not None:
            return HistoricalPrices(**cached)

    prices = HistoricalPrices(period=safe_period)

    try:
        ticker = yf.Ticker(ticker_symbol)
        df = ticker.history(period=safe_period)
    except Exception:
        logging.exception(
            "Failed to fetch historical prices for %s.", ticker_symbol
        )
        return prices

    if df is None:
        return prices
    try:
        if df.empty:
            return prices
    except AttributeError:
        return prices

    # Reporting currency: Yahoo sometimes exposes it via ticker.info.
    try:
        currency = (ticker.info or {}).get("currency")
        if isinstance(currency, str) and currency:
            prices.currency = currency
    except Exception:  # pragma: no cover - defensive
        logging.exception(
            "Failed to read currency for history %s.", ticker_symbol
        )

    # DataFrame is ordered oldest first; keep that order so the latest
    # price is the final element (used by the display for "Latest").
    for date, close in df["Close"].items():
        value = _clean_float(close)
        if value is None or value == 0:
            continue
        iso_date = (
            date.strftime("%Y-%m-%d")
            if hasattr(date, "strftime")
            else str(date)[:10]
        )
        prices.prices.append(HistoricalPrice(date=iso_date, close=value))

    # Cache the result
    if CACHE_ENABLED:
        set_cached(cache_key, prices.to_dict())

    return prices


def _fill_major_holders(
    pattern: ShareholdingPattern,
    major: Any,
) -> None:
    """Populate ``pattern`` fields from a yfinance major_holders DataFrame.

    The DataFrame has a ``Breakdown`` index column and a ``Value`` column.
    Unknown breakdowns are ignored so partial data still populates cleanly.
    """
    if major is None:
        return

    try:
        if major.empty:
            return
    except AttributeError:
        return

    try:
        records = dict(zip(major.index, major["Value"]))
    except Exception:
        logging.exception("Unexpected major_holders shape.")
        return

    insiders = to_float(records.get("insidersPercentHeld"))
    if insiders is not None:
        pattern.promoters_percent = insiders * 100.0

    institutions = to_float(records.get("institutionsPercentHeld"))
    if institutions is not None:
        pattern.institutional_percent = institutions * 100.0

    institutions_float = to_float(records.get("institutionsFloatPercentHeld"))
    if institutions_float is not None:
        pattern.institutional_float_percent = institutions_float * 100.0

    institutions_count = to_float(records.get("institutionsCount"))
    if institutions_count is not None:
        pattern.institutions_count = int(institutions_count)