"""NewsAPI integration for StockSense."""

from __future__ import annotations

import logging
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any

import requests

from core.config import NEWS_API_KEY
from core.cache import get_cached, set_cached
from core.cache_config import CACHE_ENABLED, CACHE_TTL_NEWS_SECONDS


NEWS_API_URL = "https://newsapi.org/v2/everything"

# Connect/read timeout (seconds). Applied to every attempt so the CLI can
# never hang indefinitely on a stalled NewsAPI endpoint.
NEWS_API_TIMEOUT = (10, 15)

# Maximum number of retries after the first attempt. The total number of
# attempts is NEWS_API_MAX_RETRIES + 1. Kept small so the CLI stays snappy.
NEWS_API_MAX_RETRIES = 2

# Base backoff in seconds for exponential backoff between retries. The wait
# before attempt ``n`` (0-indexed) is ``NEWS_API_BACKOFF_BASE * 2 ** n``.
NEWS_API_BACKOFF_BASE = 1.0

# HTTP status codes treated as transient (worth retrying). Permanent client /
# configuration errors (400/401/403) are NOT retried; they surface immediately.
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}


class NewsError(Exception):
    """Raised when news cannot be fetched."""


@dataclass(slots=True)
class NewsArticle:
    """Simplified news article."""

    relative_time: str
    published_time: str
    source: str
    headline: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        """Return article data as a plain dictionary."""
        return asdict(self)


def fetch_stock_news(
    stock_name: str,
    article_count: int = 10,
    ticker: str | None = None,
) -> list[NewsArticle]:
    """Fetch the latest news articles for a stock."""
    if not NEWS_API_KEY.strip():
        raise NewsError(
            "NewsAPI key is missing. Add NEWS_API_KEY to your .env file."
        )

    # Build cache key from query parameters
    ticker_part = f":{ticker}" if ticker else ""
    cache_key = f"news:{stock_name.lower().replace(' ', '_')}{ticker_part}:{article_count}"

    # Try cache first
    if CACHE_ENABLED:
        cached = get_cached(cache_key, CACHE_TTL_NEWS_SECONDS)
        if cached is not None:
            return [NewsArticle(**item) for item in cached]

    query_parts = [
        f'"{stock_name}"',
        f'"{stock_name} stock"',
        f'"{stock_name} NSE"',
        f'"{stock_name} BSE"',
        f'"{stock_name} India"',
    ]
    if ticker:
        query_parts.append(f'"{ticker}"')

    params = {
        "q": " OR ".join(query_parts),
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": max(1, min(article_count, 100)),
        "apiKey": NEWS_API_KEY,
    }

    try:
        response = _request_news_with_retries(params)
    except requests.RequestException as exc:
        raise NewsError(
            "Could not reach NewsAPI. Please check your internet connection."
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise NewsError("NewsAPI returned an unreadable response.") from exc

    if response.status_code != 200 or payload.get("status") != "ok":
        raise NewsError(payload.get("message") or "NewsAPI request failed.")

    articles: list[dict[str, Any]] = payload.get("articles") or []
    articles.sort(key=lambda article: article.get("publishedAt") or "", reverse=True)

    result = _deduplicate_articles(articles, article_count)

    # Cache the result
    if CACHE_ENABLED:
        set_cached(cache_key, [article.to_dict() for article in result])

    return result


def _request_news_with_retries(params: dict[str, Any]) -> requests.Response:
    """Fetch from NewsAPI with bounded retries for transient failures.

    Retries on connection errors, timeouts, HTTP 429, and HTTP 5xx using
    exponential backoff. Permanent client/configuration errors (400/401/403
    and other 4xx) are not retried; they surface immediately so the caller
    can raise a clean :class:`NewsError`.

    Returns the first successful :class:`requests.Response`. After
    ``NEWS_API_MAX_RETRIES`` transient failures the last response/exception
    is returned so the caller decides the final error message.
    """
    last_response: requests.Response | None = None
    last_exc: requests.RequestException | None = None

    for attempt in range(NEWS_API_MAX_RETRIES + 1):
        try:
            last_response = requests.get(
                NEWS_API_URL, params=params, timeout=NEWS_API_TIMEOUT
            )
            last_exc = None
        except requests.RequestException as exc:
            last_response = None
            last_exc = exc

        # No retry needed if we have a usable response that is not transient.
        if last_response is not None and last_response.status_code not in _TRANSIENT_STATUSES:
            return last_response

        # Don't sleep after the final allowed attempt.
        if attempt == NEWS_API_MAX_RETRIES:
            break

        backoff = NEWS_API_BACKOFF_BASE * (2 ** attempt)
        if last_response is not None:
            logging.debug(
                "NewsAPI transient status %s; retry %s/%s after %.1fs",
                last_response.status_code,
                attempt + 1,
                NEWS_API_MAX_RETRIES,
                backoff,
            )
        else:
            logging.debug(
                "NewsAPI request failed (%s); retry %s/%s after %.1fs",
                type(last_exc).__name__,
                attempt + 1,
                NEWS_API_MAX_RETRIES,
                backoff,
            )

        time.sleep(backoff)

    # Exhausted retries: prefer to let the caller parse a returned response
    # (so a persistent 5xx still maps to NewsError via the status check), and
    # otherwise re-raise the last connection/timeout exception to the caller.
    if last_response is not None:
        return last_response
    assert last_exc is not None
    raise last_exc


def _deduplicate_articles(
    articles: list[dict[str, Any]],
    article_count: int,
) -> list[NewsArticle]:
    """Convert API articles into display articles, skipping duplicate titles."""
    news_articles: list[NewsArticle] = []
    seen_titles: set[str] = set()

    for article in articles:
        title = str(article.get("title") or "").strip()
        if not title or title.lower() in seen_titles:
            continue

        seen_titles.add(title.lower())
        relative, published = _format_published_time(article.get("publishedAt"))
        news_articles.append(
            NewsArticle(
                relative_time=relative,
                published_time=published,
                source=str((article.get("source") or {}).get("name") or "Unknown"),
                headline=title,
                url=str(article.get("url") or ""),
            )
        )

        if len(news_articles) >= article_count:
            break

    return news_articles


def _format_published_time(value: Any) -> tuple[str, str]:
    """Return relative and formatted published time strings."""
    if not isinstance(value, str):
        return "Unknown", "Unknown"

    try:
        published_at = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return "Unknown", value

    return (
        _relative_time(published_at),
        published_at.astimezone().strftime("%d %b %Y | %I:%M %p"),
    )


def _relative_time(value: datetime) -> str:
    """Return a human-friendly relative time."""
    delta = datetime.now(UTC) - value

    if delta.days == 0:
        hours = delta.seconds // 3600
        if hours == 0:
            minutes = max(delta.seconds // 60, 1)
            return f"{minutes} minute{'s' if minutes != 1 else ''} ago"
        return f"{hours} hour{'s' if hours != 1 else ''} ago"

    if delta.days == 1:
        return "Yesterday"
    if delta.days < 7:
        return f"{delta.days} days ago"

    weeks = delta.days // 7
    if weeks < 5:
        return f"{weeks} week{'s' if weeks != 1 else ''} ago"

    months = delta.days // 30
    if months < 12:
        return f"{months} month{'s' if months != 1 else ''} ago"

    years = delta.days // 365
    return f"{years} year{'s' if years != 1 else ''} ago"
