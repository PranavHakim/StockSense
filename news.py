"""NewsAPI integration for StockSense."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from datetime import datetime, UTC
from typing import Any

import requests

from config import NEWS_API_KEY

NEWS_API_URL = "https://newsapi.org/v2/everything"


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
        return asdict(self)


def _relative_time(dt: datetime) -> str:
    """Return a human-friendly relative time."""

    now = datetime.now(UTC)
    delta = now - dt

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


def fetch_stock_news(
    stock_name: str,
    article_count: int = 10,
    ticker: str | None = None,
) -> list[NewsArticle]:
    """Fetch the latest news articles for a stock."""

    if not NEWS_API_KEY.strip():
        raise NewsError(
            "NewsAPI key is missing. Paste your key into config.py to enable news."
        )

    params = {
        "q": (
            f'"{stock_name}" '
            f'OR "{stock_name} stock" '
            f'OR "{stock_name} NSE" '
            f'OR "{stock_name} BSE" '
            f'OR "{stock_name} India"'
        ),
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": max(1, min(article_count, 100)),
        "apiKey": NEWS_API_KEY,
    }

    try:
        response = requests.get(
            NEWS_API_URL,
            params=params,
            timeout=15,
        )

    except requests.RequestException as exc:
        raise NewsError(
            "Could not reach NewsAPI. Please check your internet connection."
        ) from exc

    try:
        payload = response.json()

    except ValueError as exc:
        raise NewsError(
            "NewsAPI returned an unreadable response."
        ) from exc

    if response.status_code != 200 or payload.get("status") != "ok":
        raise NewsError(
            payload.get("message") or "NewsAPI request failed."
        )

    articles: list[dict[str, Any]] = payload.get("articles") or []

    # Newest first
    articles.sort(
        key=lambda article: article.get("publishedAt") or "",
        reverse=True,
    )

    news_articles: list[NewsArticle] = []
    seen_titles: set[str] = set()

    for article in articles:

        title = str(article.get("title") or "").strip()

        if not title:
            continue

        # Remove duplicates
        if title.lower() in seen_titles:
            continue

        seen_titles.add(title.lower())

        published_raw = article.get("publishedAt")

        relative = "Unknown"
        published = "Unknown"

        if isinstance(published_raw, str):
            try:
                dt = datetime.fromisoformat(
                    published_raw.replace("Z", "+00:00")
                )

                relative = _relative_time(dt)

                published = dt.astimezone().strftime(
                    "%d %b %Y • %I:%M %p"
                )

            except ValueError:
                published = published_raw

        news_articles.append(
            NewsArticle(
                relative_time=relative,
                published_time=published,
                source=str(
                    (article.get("source") or {}).get("name")
                    or "Unknown"
                ),
                headline=title,
                url=str(article.get("url") or ""),
            )
        )

        if len(news_articles) >= article_count:
            break

    return news_articles