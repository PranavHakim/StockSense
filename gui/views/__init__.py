"""StockSense GUI Views package."""

from __future__ import annotations

__all__ = [
    "MarketView",
    "ResearchView",
    "PortfolioView",
    "NewsView",
    "ScreenerView",
    "BacktesterView",
    "FundamentalsView",
    "ComparatorView",
]

from gui.views.market_view import MarketView
from gui.views.research_view import ResearchView
from gui.views.portfolio_view import PortfolioView
from gui.views.news_view import NewsView
from gui.views.screener_view import ScreenerView
from gui.views.analytics_views import BacktesterView, FundamentalsView, ComparatorView
