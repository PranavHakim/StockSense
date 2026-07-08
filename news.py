"""NewsAPI integration for StockSense."""

from __future__ import annotations

from dataclasses import dataclass, asdict
from typing import Any

import requests

from config import NEWS_API_KEY


NEWS_API_URL = "https://newsapi.org/v2/everything"


class NewsError(Exception):
    """Raised when news cannot be fetched."""


@dataclass(slots=True)
class NewsArticle:
    """A simplified news article."""

    published_time: str
    source: str
    headline: str
    url: str

    def to_dict(self) -> dict[str, Any]:
        """Return article information as a plain dictionary."""
        return asdict(self)


def fetch_stock_news(stock_name: str, article_count: int = 10) -> list[NewsArticle]:
    """Fetch recent news articles for a stock."""
    if not NEWS_API_KEY.strip():
        raise NewsError(
            "NewsAPI key is missing. Paste your key into config.py to enable news."
        )

    params = {
        "q": f"{stock_name} stock India OR NSE OR BSE",
        "language": "en",
        "sortBy": "publishedAt",
        "pageSize": max(1, min(article_count, 100)),
        "apiKey": NEWS_API_KEY,
    }

    try:
        response = requests.get(NEWS_API_URL, params=params, timeout=15)
    except requests.RequestException as exc:
        raise NewsError(
            "Could not reach NewsAPI. Please check your internet connection."
        ) from exc

    try:
        payload = response.json()
    except ValueError as exc:
        raise NewsError("NewsAPI returned an unreadable response.") from exc

    if response.status_code != 200 or payload.get("status") != "ok":
        message = payload.get("message") or "NewsAPI request failed."
        raise NewsError(message)

    articles = payload.get("articles") or []
    return [
        NewsArticle(
            published_time=str(article.get("publishedAt") or "N/A"),
            source=str((article.get("source") or {}).get("name") or "Unknown"),
            headline=str(article.get("title") or "Untitled"),
            url=str(article.get("url") or ""),
        )
        for article in articles
        if article.get("title")
    ]
