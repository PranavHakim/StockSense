"""Unified ticker and company name resolver for StockSense CLI and GUI."""

from __future__ import annotations

from dataclasses import dataclass
from core.search import CompanySearchEngine, CompanySearchError, ListedCompany


@dataclass(frozen=True, slots=True)
class ResolvedTicker:
    """Normalized ticker resolution result."""

    query: str
    yahoo_ticker: str
    display_name: str
    exchange: str
    matched_company: ListedCompany | None = None


_cached_engine: CompanySearchEngine | None = None


def get_search_engine(engine: CompanySearchEngine | None = None) -> CompanySearchEngine | None:
    """Return provided search engine or lazily load the local CSV database."""
    global _cached_engine
    if engine is not None:
        return engine
    if _cached_engine is None:
        try:
            _cached_engine = CompanySearchEngine.load_from_csv()
        except CompanySearchError:
            return None
    return _cached_engine


def resolve_ticker_query(
    query: str,
    engine: CompanySearchEngine | None = None,
    prefer_exchange: str = "NSE",
) -> ResolvedTicker:
    """Resolve a company name, bare NSE/BSE ticker, or Yahoo symbol into a canonical ticker."""
    raw = (query or "").strip()
    if not raw:
        raise ValueError("Ticker or company name cannot be empty.")

    upper = raw.upper()
    # Explicit Yahoo exchange suffix (.NS, .BO, etc.) or direct US/index symbol with dot/caret
    if "." in upper or upper.startswith("^"):
        exchange = "BSE" if upper.endswith(".BO") else ("NSE" if upper.endswith(".NS") else "GLOBAL")
        return ResolvedTicker(
            query=raw,
            yahoo_ticker=upper,
            display_name=upper,
            exchange=exchange,
            matched_company=None,
        )

    search_eng = get_search_engine(engine)
    if search_eng is not None:
        matches = search_eng.search(raw, limit=10)
        if matches:
            # Prefer exact ticker match on preferred exchange, then exact ticker match, then top fuzzy match
            exact_pref = [
                m for m in matches
                if m.ticker.upper() == upper and m.exchange.upper() == prefer_exchange.upper()
            ]
            exact_any = [m for m in matches if m.ticker.upper() == upper]
            pref_any = [m for m in matches if m.exchange.upper() == prefer_exchange.upper()]
            chosen = (exact_pref or exact_any or pref_any or matches)[0]
            return ResolvedTicker(
                query=raw,
                yahoo_ticker=chosen.yahoo_ticker,
                display_name=chosen.display_name,
                exchange=chosen.exchange,
                matched_company=chosen,
            )

    # Fallback: treat alphanumeric symbol without spaces as direct ticker (e.g., AAPL, MSFT, NVDA)
    return ResolvedTicker(
        query=raw,
        yahoo_ticker=upper,
        display_name=upper,
        exchange="GLOBAL",
        matched_company=None,
    )


def resolve_ticker_list(
    raw_input: str,
    engine: CompanySearchEngine | None = None,
    prefer_exchange: str = "NSE",
) -> list[ResolvedTicker]:
    """Resolve a comma-separated list of company names or tickers."""
    parts = [p.strip() for p in (raw_input or "").split(",") if p.strip()]
    resolved: list[ResolvedTicker] = []
    seen: set[str] = set()
    for part in parts:
        item = resolve_ticker_query(part, engine=engine, prefer_exchange=prefer_exchange)
        if item.yahoo_ticker not in seen:
            seen.add(item.yahoo_ticker)
            resolved.append(item)
    return resolved
