"""Enhanced News Intelligence for StockSense v0.4.

Provides multi-source news fetching, advanced filtering, deduplication,
relevance scoring, and categorization for Indian stock market news.
"""

from __future__ import annotations

import hashlib
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import Enum
from typing import Any

import requests

from core.config import NEWS_API_KEY
from core.cache import get_cached, set_cached
from core.cache_config import CACHE_ENABLED, CACHE_TTL_NEWS_SECONDS
from api.news import NewsArticle, NewsError, fetch_stock_news


NEWS_API_URL = "https://newsapi.org/v2/everything"

NEWS_API_TIMEOUT = (10, 15)
NEWS_API_MAX_RETRIES = 2
NEWS_API_BACKOFF_BASE = 1.0
_TRANSIENT_STATUSES = {429, 500, 502, 503, 504}


class NewsCategory(Enum):
    """News article categories for Indian market context."""
    EARNINGS = "earnings"
    CORPORATE_ACTION = "corporate_action"
    MERGERS_ACQUISITIONS = "mergers_acquisitions"
    REGULATORY = "regulatory"
    MANAGEMENT_CHANGES = "management_changes"
    PRODUCT_LAUNCH = "product_launch"
    MARKET_MOVEMENT = "market_movement"
    ANALYST_RATING = "analyst_rating"
    SECTOR_NEWS = "sector_news"
    GENERAL = "general"


class NewsSentiment(Enum):
    """Article sentiment classification."""
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"


@dataclass(slots=True)
class EnhancedNewsArticle(NewsArticle):
    """Extended news article with intelligence metadata."""
    category: NewsCategory = NewsCategory.GENERAL
    sentiment: NewsSentiment = NewsSentiment.NEUTRAL
    relevance_score: float = 0.0  # 0.0 to 1.0
    key_entities: list[str] = field(default_factory=list)
    sector_tags: list[str] = field(default_factory=list)
    content_hash: str = ""
    
    def to_dict(self) -> dict[str, Any]:
        """Return article data as a plain dictionary."""
        base = super().to_dict()
        base.update({
            "category": self.category.value,
            "sentiment": self.sentiment.value,
            "relevance_score": self.relevance_score,
            "key_entities": self.key_entities,
            "sector_tags": self.sector_tags,
            "content_hash": self.content_hash,
        })
        return base


# Keywords for category classification
CATEGORY_KEYWORDS = {
    NewsCategory.EARNINGS: [
        "earnings", "quarterly results", "q1", "q2", "q3", "q4", "fy24", "fy25",
        "profit", "revenue", "net income", "eps", "earnings per share",
        "financial results", "quarterly earnings", "annual results"
    ],
    NewsCategory.CORPORATE_ACTION: [
        "dividend", "bonus", "stock split", "buyback", "rights issue",
        "corporate action", "record date", "ex-date", "face value",
        "preferential allotment", "warrants"
    ],
    NewsCategory.MERGERS_ACQUISITIONS: [
        "merger", "acquisition", "takeover", "m&a", "acquire", "stake",
        "joint venture", "partnership", "strategic investment", "buyout"
    ],
    NewsCategory.REGULATORY: [
        "sebi", "rbi", "nse", "bse", "regulatory", "compliance",
        "investigation", "penalty", "fine", "order", "circular",
        "notification", "amendment", "listing", "delisting"
    ],
    NewsCategory.MANAGEMENT_CHANGES: [
        "ceo", "cfo", "chairman", "director", "resign", "appointment",
        "management change", "board", "independent director", "md", "promoter"
    ],
    NewsCategory.PRODUCT_LAUNCH: [
        "launch", "new product", "product launch", "unveil", "introduce",
        "roll out", "beta", "platform", "service", "solution"
    ],
    NewsCategory.MARKET_MOVEMENT: [
        "share price", "stock price", "surge", "jump", "fall", "drop",
        "rally", "decline", "gain", "loss", "volatile", "volume",
        "upper circuit", "lower circuit", "52-week", "all-time high"
    ],
    NewsCategory.ANALYST_RATING: [
        "analyst", "rating", "upgrade", "downgrade", "target price",
        "buy", "sell", "hold", "recommendation", "brokerage", "initiate",
        "coverage", "price target", "overweight", "underweight"
    ],
    NewsCategory.SECTOR_NEWS: [
        "sector", "industry", "policy", "budget", "government", "ministry",
        "scheme", "initiative", "reform", "regulation", "gst", "fdi"
    ],
}

# Sentiment keywords
POSITIVE_KEYWORDS = [
    "surge", "jump", "rise", "gain", "growth", "profit", "strong", "beat",
    "exceed", "outperform", "bullish", "optimistic", "upgrade", "buy",
    "record", "high", "expansion", "investment", "partnership", "deal",
    "approval", "clearance", "milestone", "breakthrough", "robust",
    "healthy", "improved", "recovery", "rebound", "rally", "soar"
]

NEGATIVE_KEYWORDS = [
    "fall", "drop", "decline", "loss", "weak", "miss", "below", "underperform",
    "bearish", "pessimistic", "downgrade", "sell", "cut", "reduce", "risk",
    "concern", "investigation", "penalty", "fine", "fraud", "scam",
    "default", "bankruptcy", "insolvency", "lawsuit", "dispute", "delay",
    "cancellation", "suspend", "halt", "crash", "plunge", "tumble", "slide"
]


# Sector keywords for Indian market
SECTOR_KEYWORDS = {
    "banking": ["bank", "banking", "nbfc", "rbi", "repo rate", "credit", "loan", "deposit", "npa"],
    "it": ["it services", "software", "technology", "digital", "cloud", "ai", "tcs", "infosys", "wipro", "hcl"],
    "pharma": ["pharma", "pharmaceutical", "drug", "clinical trial", "fda", "cdsco", "generic", "api"],
    "auto": ["auto", "automobile", "car", "vehicle", "ev", "electric vehicle", "maruti", "tata motors", "mahindra"],
    "fmcg": ["fmcg", "consumer", "huvl", "itc", "nestle", "britannia", "dabur", "godrej"],
    "energy": ["oil", "gas", "energy", "petroleum", "refinery", "ongc", "reliance", "bpcl", "ioc", "hpcl"],
    "metals": ["steel", "aluminium", "copper", "zinc", "metal", "mining", "tata steel", "jsw", "hindalco", "vedanta"],
    "cement": ["cement", "construction", "infrastructure", "ultratech", "ambuja", "acc", "shree cement"],
    "telecom": ["telecom", "telecom", "jio", "airtel", "vodafone idea", "5g", "spectrum"],
    "realty": ["real estate", "realty", "property", "housing", "dlfs", "godrej properties", "oberoi"],
    "capital_goods": ["capital goods", "engineering", "infrastructure", "larsen", "bhel", "siemens", "abb"],
}


def _compute_content_hash(title: str, url: str) -> str:
    """Compute a hash for deduplication based on title and URL."""
    content = f"{title.lower().strip()}|{url.lower().strip()}"
    return hashlib.md5(content.encode()).hexdigest()[:16]


def _classify_category(title: str, description: str = "") -> NewsCategory:
    """Classify article category based on title and description."""
    text = f"{title} {description}".lower()
    
    scores = {}
    for category, keywords in CATEGORY_KEYWORDS.items():
        score = sum(1 for kw in keywords if kw in text)
        if score > 0:
            scores[category] = score
    
    if not scores:
        return NewsCategory.GENERAL
    
    return max(scores, key=scores.get)


def _classify_sentiment(title: str, description: str = "") -> NewsSentiment:
    """Classify article sentiment based on title and description."""
    text = f"{title} {description}".lower()
    
    positive_count = sum(1 for kw in POSITIVE_KEYWORDS if kw in text)
    negative_count = sum(1 for kw in NEGATIVE_KEYWORDS if kw in text)
    
    if positive_count > negative_count:
        return NewsSentiment.POSITIVE
    elif negative_count > positive_count:
        return NewsSentiment.NEGATIVE
    return NewsSentiment.NEUTRAL


def _extract_entities(title: str, description: str = "") -> list[str]:
    """Extract key entities (company names, tickers, people) from text."""
    text = f"{title} {description}"
    entities = []
    
    # Common Indian company patterns
    company_patterns = [
        r'\b[A-Z]{2,}[A-Z0-9]*\b',  # Ticker-like patterns
        r'\b(?:Ltd|Limited|Corp|Corporation|Inc|Pvt|Private)\b',
    ]
    
    # Extract potential tickers (3-10 uppercase letters)
    ticker_matches = re.findall(r'\b[A-Z]{3,10}\b', text)
    entities.extend(ticker_matches[:5])
    
    return list(dict.fromkeys(entities))  # Preserve order, remove duplicates


def _detect_sectors(title: str, description: str = "") -> list[str]:
    """Detect relevant sectors from article text."""
    text = f"{title} {description}".lower()
    sectors = []
    
    for sector, keywords in SECTOR_KEYWORDS.items():
        if any(kw in text for kw in keywords):
            sectors.append(sector)
    
    return sectors


def _calculate_relevance(
    title: str,
    description: str,
    stock_name: str,
    ticker: str | None = None,
) -> float:
    """Calculate relevance score (0.0 to 1.0) for a stock."""
    text = f"{title} {description}".lower()
    stock_lower = stock_name.lower()
    score = 0.0
    
    # Exact stock name match
    if stock_lower in text:
        score += 0.5
    
    # Ticker match
    if ticker and ticker.lower() in text:
        score += 0.3
    
    # Stock name words match
    stock_words = stock_lower.split()
    word_matches = sum(1 for word in stock_words if len(word) > 3 and word in text)
    score += min(word_matches * 0.1, 0.2)
    
    return min(score, 1.0)


def _enhance_article(
    article: NewsArticle,
    stock_name: str,
    ticker: str | None = None,
    description: str = "",
) -> EnhancedNewsArticle:
    """Enhance a basic NewsArticle with intelligence metadata."""
    content_hash = _compute_content_hash(article.headline, article.url)
    category = _classify_category(article.headline, description)
    sentiment = _classify_sentiment(article.headline, description)
    relevance = _calculate_relevance(article.headline, description, stock_name, ticker)
    entities = _extract_entities(article.headline, description)
    sectors = _detect_sectors(article.headline, description)
    
    return EnhancedNewsArticle(
        relative_time=article.relative_time,
        published_time=article.published_time,
        source=article.source,
        headline=article.headline,
        url=article.url,
        category=category,
        sentiment=sentiment,
        relevance_score=relevance,
        key_entities=entities,
        sector_tags=sectors,
        content_hash=content_hash,
    )


def _deduplicate_enhanced(
    articles: list[EnhancedNewsArticle],
    article_count: int,
) -> list[EnhancedNewsArticle]:
    """Deduplicate enhanced articles by content hash and title similarity."""
    seen_hashes: set[str] = set()
    seen_titles: set[str] = set()
    result: list[EnhancedNewsArticle] = []
    
    for article in articles:
        # Exact hash match
        if article.content_hash in seen_hashes:
            continue
        
        # Fuzzy title match
        title_normalized = article.headline.lower().strip()
        is_duplicate = False
        for seen_title in seen_titles:
            # Simple similarity check
            if _title_similarity(title_normalized, seen_title) > 0.85:
                is_duplicate = True
                break
        
        if is_duplicate:
            continue
        
        seen_hashes.add(article.content_hash)
        seen_titles.add(title_normalized)
        result.append(article)
        
        if len(result) >= article_count:
            break
    
    return result


def _title_similarity(title1: str, title2: str) -> float:
    """Calculate simple title similarity (Jaccard on words)."""
    words1 = set(title1.split())
    words2 = set(title2.split())
    if not words1 or not words2:
        return 0.0
    intersection = words1 & words2
    union = words1 | words2
    return len(intersection) / len(union)


def fetch_enhanced_stock_news(
    stock_name: str,
    article_count: int = 10,
    ticker: str | None = None,
    min_relevance: float = 0.1,
    categories: list[NewsCategory] | None = None,
    sentiments: list[NewsSentiment] | None = None,
    since_days: int | None = None,
) -> list[EnhancedNewsArticle]:
    """Fetch enhanced news with intelligence metadata and filtering."""
    # First fetch basic articles
    basic_articles = fetch_stock_news(stock_name, article_count * 2, ticker)
    
    if not basic_articles:
        return []
    
    # Enhance each article
    enhanced: list[EnhancedNewsArticle] = []
    for article in basic_articles:
        # We don't have description from basic fetch, so use headline
        enhanced_article = _enhance_article(article, stock_name, ticker, "")
        enhanced.append(enhanced_article)
    
    # Apply filters
    if min_relevance > 0:
        enhanced = [a for a in enhanced if a.relevance_score >= min_relevance]
    
    if categories:
        enhanced = [a for a in enhanced if a.category in categories]
    
    if sentiments:
        enhanced = [a for a in enhanced if a.sentiment in sentiments]
    
    if since_days:
        cutoff = datetime.now(UTC).timestamp() - (since_days * 86400)
        filtered = []
        for a in enhanced:
            try:
                pub_time = datetime.fromisoformat(a.published_time.replace("Z", "+00:00"))
                if pub_time.timestamp() >= cutoff:
                    filtered.append(a)
            except ValueError:
                filtered.append(a)  # Keep if can't parse
        enhanced = filtered
    
    # Deduplicate
    enhanced = _deduplicate_enhanced(enhanced, article_count)
    
    # Sort by relevance then recency
    enhanced.sort(
        key=lambda a: (a.relevance_score, a.published_time),
        reverse=True,
    )
    
    return enhanced[:article_count]


def get_news_summary_stats(articles: list[EnhancedNewsArticle]) -> dict[str, Any]:
    """Generate summary statistics for a collection of enhanced articles."""
    if not articles:
        return {"total": 0}
    
    total = len(articles)
    categories = {}
    sentiments = {"positive": 0, "negative": 0, "neutral": 0}
    sectors = {}
    sources = {}
    avg_relevance = sum(a.relevance_score for a in articles) / total
    
    for article in articles:
        cat = article.category.value
        categories[cat] = categories.get(cat, 0) + 1
        
        sent = article.sentiment.value
        sentiments[sent] = sentiments.get(sent, 0) + 1
        
        for sector in article.sector_tags:
            sectors[sector] = sectors.get(sector, 0) + 1
        
        sources[article.source] = sources.get(article.source, 0) + 1
    
    return {
        "total": total,
        "avg_relevance": round(avg_relevance, 2),
        "categories": dict(sorted(categories.items(), key=lambda x: -x[1])),
        "sentiments": sentiments,
        "top_sectors": dict(sorted(sectors.items(), key=lambda x: -x[1])[:5]),
        "top_sources": dict(sorted(sources.items(), key=lambda x: -x[1])[:5]),
    }


def format_enhanced_article(article: EnhancedNewsArticle, verbose: bool = False) -> str:
    """Format an enhanced article for terminal display."""
    sentiment_colors = {
        NewsSentiment.POSITIVE: "green",
        NewsSentiment.NEGATIVE: "red",
        NewsSentiment.NEUTRAL: "yellow",
    }
    sent_color = sentiment_colors.get(article.sentiment, "white")
    
    lines = [
        f"[{sent_color}]{article.sentiment.value.upper()}[/{sent_color}] "
        f"[{article.category.value}] "
        f"(relevance: {article.relevance_score:.0%})",
        f"{article.headline}",
        f"  Source: {article.source} | {article.relative_time}",
        f"  URL: {article.url}",
    ]
    
    if verbose:
        if article.key_entities:
            lines.append(f"  Entities: {', '.join(article.key_entities[:5])}")
        if article.sector_tags:
            lines.append(f"  Sectors: {', '.join(article.sector_tags)}")
    
    return "\n".join(lines)