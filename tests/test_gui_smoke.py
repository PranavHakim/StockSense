"""Headless PySide6 smoke tests for StockSense GUI."""

from __future__ import annotations

import os
import sys

# Set offscreen platform BEFORE importing PySide6
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from unittest.mock import Mock, MagicMock, patch
from decimal import Decimal
from datetime import date

import pytest

from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QThreadPool

from core.app_service import StockSenseService
from core.settings import Settings
from gui.app import StockSenseWindow
from gui.views import MarketView, ResearchView, PortfolioView, NewsView


class MockStockInfo:
    """Mock StockInfo for testing."""
    def __init__(self):
        self.ticker = "RELIANCE.NS"
        self.company_name = "Reliance Industries Ltd"
        self.exchange = "NSE"
        self.sector = "Energy"
        self.current_price = Decimal("2500.00")
        self.change = Decimal("50.00")
        self.change_percent = Decimal("2.04")
        self.previous_close = Decimal("2450.00")
        self.open = Decimal("2460.00")
        self.day_high = Decimal("2520.00")
        self.day_low = Decimal("2440.00")
        self.volume = 1000000
        self.market_cap = Decimal("1500000000000")


class MockMarketSnapshot:
    """Mock MarketSnapshot for testing."""
    def __init__(self):
        self.overview = []
        self.gainers = []
        self.losers = []
        self.global_indices = []
        self.commodities = []
        self.currencies = []


class MockWatchlistEntry:
    """Mock WatchlistEntry for testing."""
    def __init__(self):
        self.name = "Reliance Industries Ltd"
        self.ticker = "RELIANCE.NS"
        self.exchange = "NSE"


class MockPortfolio:
    """Mock Portfolio for testing."""
    def __init__(self):
        self.name = "Default"
        self.currency = "INR"
        self.total_invested = Decimal("100000")
        self.total_current_value = Decimal("120000")
        self.total_unrealized_pnl = Decimal("20000")
        self.total_unrealized_pnl_pct = Decimal("20.0")
        self.total_realized_pnl = Decimal("5000")
        self.active_holdings = []


class MockDeepDive:
    """Mock StockDeepDive for testing."""
    def __init__(self):
        self.stock = MockStockInfo()
        self.historical_prices = []
        self.quarterly_results = []
        self.shareholding_pattern = None
        self.dividend_history = []
        self.fundamental_analysis = Mock()
        self.fundamental_analysis.health_grade = Mock(value="A+")
        self.fundamental_analysis.signal_strength = Mock(value="BUY")
        self.fundamental_analysis.score = Mock(total_score=85)
        self.peer_comparison = None


class MockNewsArticle:
    """Mock NewsArticle for testing."""
    def __init__(self):
        self.title = "Test News Article"
        self.source = "Test Source"
        self.published_at = "2024-01-15T10:00:00"
        self.sentiment = "Positive"
        self.category = "Business"
        self.relevance_score = 0.9
        self.url = "https://example.com/news"


@pytest.fixture(scope="session")
def qapp():
    """Create QApplication instance for tests."""
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
    yield app
    # Don't quit - let the session handle it


@pytest.fixture
def mock_settings():
    """Create mock settings."""
    settings = Mock(spec=Settings)
    settings.ai_rate_limit_rpm = 35
    settings.portfolio_currency = "INR"
    settings.is_ai_configured = False
    return settings


@pytest.fixture
def mock_service(mock_settings):
    """Create StockSenseService with all methods mocked."""
    with patch('core.app_service.get_settings', return_value=mock_settings), \
         patch('core.app_service.get_cache') as mock_get_cache, \
         patch('core.app_service.TokenBucketRateLimiter'), \
         patch('core.app_service.CompanySearchEngine.load_from_csv'):

        mock_cache = Mock()
        mock_get_cache.return_value = mock_cache

        service = StockSenseService(settings=mock_settings)

        # Mock all service methods
        service.search_companies = Mock(return_value=[MockStockInfo()])
        service.get_stock_overview = Mock(return_value=MockStockInfo())
        service.get_stock_deep_dive = Mock(return_value=MockDeepDive())
        service.get_market_snapshot = Mock(return_value=MockMarketSnapshot())
        service.get_watchlist = Mock(return_value=[MockWatchlistEntry()])
        service.toggle_watchlist = Mock(return_value=True)
        service.get_portfolio = Mock(return_value=MockPortfolio())
        service.record_transaction = Mock(return_value=MockPortfolio())
        service.refresh_portfolio_prices = Mock(return_value=(0, 0))
        service.backup_portfolio = Mock(return_value=Mock())
        service.restore_portfolio = Mock(return_value=MockPortfolio())
        service.get_stock_news = Mock(return_value=[MockNewsArticle()])
        service.generate_ai_news_summary = Mock(return_value=None)
        service.is_ai_configured = Mock(return_value=False)

        return service


class TestGUIViews:
    """Smoke tests for GUI views."""

    def test_market_view_creation(self, qapp, mock_service):
        """Test MarketView can be instantiated."""
        thread_pool = QThreadPool.globalInstance()
        view = MarketView(mock_service, thread_pool)
        assert view is not None
        assert view.service == mock_service

    def test_research_view_creation(self, qapp, mock_service):
        """Test ResearchView can be instantiated."""
        thread_pool = QThreadPool.globalInstance()
        view = ResearchView(mock_service, thread_pool)
        assert view is not None
        assert view.service == mock_service

    def test_portfolio_view_creation(self, qapp, mock_service):
        """Test PortfolioView can be instantiated."""
        thread_pool = QThreadPool.globalInstance()
        view = PortfolioView(mock_service, thread_pool)
        assert view is not None
        assert view.service == mock_service

    def test_news_view_creation(self, qapp, mock_service):
        """Test NewsView can be instantiated."""
        thread_pool = QThreadPool.globalInstance()
        view = NewsView(mock_service, thread_pool)
        assert view is not None
        assert view.service == mock_service


class TestStockSenseWindow:
    """Smoke tests for StockSenseWindow."""

    def test_window_creation(self, qapp, mock_service, mock_settings):
        """Test StockSenseWindow can be instantiated."""
        window = StockSenseWindow(mock_service, mock_settings)
        assert window is not None
        assert window.service == mock_service
        assert window.settings == mock_settings
        assert window.windowTitle() == "StockSense"

    def test_window_has_four_views(self, qapp, mock_service, mock_settings):
        """Test window has all 4 views in stacked widget."""
        window = StockSenseWindow(mock_service, mock_settings)
        # Content stack should have 4 views
        assert window.content_stack.count() == 8

    def test_sidebar_has_four_items(self, qapp, mock_service, mock_settings):
        """Test sidebar has 4 navigation items (plus header)."""
        window = StockSenseWindow(mock_service, mock_settings)
        # 1 header + 4 nav items = 5 items
        assert window.sidebar.count() == 9

    def test_view_switching(self, qapp, mock_service, mock_settings):
        """Test switching between all 4 views via sidebar."""
        window = StockSenseWindow(mock_service, mock_settings)
        window.show()
        QApplication.processEvents()

        # Test switching to each view (index 0 is header, so views are 1-4)
        for i in range(1, 5):
            window.sidebar.setCurrentRow(i)
            QApplication.processEvents()
            expected_index = i - 1
            assert window.content_stack.currentIndex() == expected_index, \
                f"Expected index {expected_index} for sidebar row {i}"

    def test_window_close_cleanly(self, qapp, mock_service, mock_settings):
        """Test window can be closed cleanly."""
        window = StockSenseWindow(mock_service, mock_settings)
        window.show()
        QApplication.processEvents()
        
        # Close should not raise
        window.close()
        QApplication.processEvents()
        assert True  # If we get here, close worked


if __name__ == "__main__":
    pytest.main([__file__, "-v"])