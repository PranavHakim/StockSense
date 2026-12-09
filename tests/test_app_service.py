"""Offline mocked unit tests for StockSenseService."""

from __future__ import annotations

from decimal import Decimal
from datetime import date
from unittest.mock import Mock, patch, MagicMock, PropertyMock
import pytest

from core.app_service import (
    StockSenseService,
    MarketSnapshot,
    StockDeepDive,
)
from core.settings import Settings
from core.watchlist import WatchlistEntry
from core.portfolio import Portfolio, Holding, Transaction, TransactionType
from api.stock import StockInfo
from api.market import MarketIndex, MarketMover, Commodity, CurrencyRate
from api.news import NewsArticle
from api.news_intelligence import EnhancedNewsArticle
from api.analytics import FundamentalAnalysis, HealthGrade, SignalStrength
from api.ai_summary import StockSummary, NewsSummary, AIError


class TestStockSenseService:
    """Test suite for StockSenseService facade."""

    @pytest.fixture
    def mock_settings(self):
        """Create mock settings."""
        settings = Mock(spec=Settings)
        settings.ai_rate_limit_rpm = 35
        settings.portfolio_currency = "INR"
        settings.is_ai_configured = False
        return settings

    @pytest.fixture
    def service(self, mock_settings):
        """Create StockSenseService with mocked dependencies."""
        with patch('core.app_service.get_settings', return_value=mock_settings), \
             patch('core.app_service.get_cache') as mock_get_cache, \
             patch('core.app_service.TokenBucketRateLimiter') as mock_limiter, \
             patch('core.app_service.CompanySearchEngine.load_from_csv') as mock_search_engine:

            mock_cache = Mock()
            mock_get_cache.return_value = mock_cache
            mock_limiter.return_value = Mock()

            mock_engine = Mock()
            mock_search_engine.return_value = mock_engine

            service = StockSenseService(settings=mock_settings)
            service._search_engine = mock_engine
            return service

    # ============================================================
    # Company Search Tests
    # ============================================================

    def test_search_companies(self, service):
        """Test search_companies delegates to search engine."""
        mock_company = Mock()
        mock_company.ticker = "RELIANCE.NS"
        mock_company.company_name = "Reliance Industries Ltd"
        mock_company.exchange = "NSE"

        service._search_engine.search.return_value = [mock_company]

        results = service.search_companies("RELIANCE", exchange="NSE")

        assert len(results) == 1
        assert results[0].ticker == "RELIANCE.NS"
        service._search_engine.search.assert_called_once_with("RELIANCE", "NSE")

    def test_search_companies_empty_query(self, service):
        """Test search_companies with empty results."""
        service._search_engine.search.return_value = []

        results = service.search_companies("NONEXISTENT")

        assert results == []

    # ============================================================
    # Stock Overview Tests
    # ============================================================

    def test_get_stock_overview(self, service):
        """Test get_stock_overview delegates to fetch_stock_info."""
        mock_stock = Mock(spec=StockInfo)
        mock_stock.ticker = "RELIANCE.NS"
        mock_stock.company_name = "Reliance Industries Ltd"
        mock_stock.current_price = Decimal("2500.00")
        mock_stock.change = Decimal("50.00")
        mock_stock.change_percent = Decimal("2.04")

        with patch('core.app_service.fetch_stock_info', return_value=mock_stock) as mock_fetch:
            result = service.get_stock_overview("RELIANCE.NS")

            assert result == mock_stock
            mock_fetch.assert_called_once_with("RELIANCE.NS")

    # ============================================================
    # Stock Deep Dive Tests
    # ============================================================

    def test_get_stock_deep_dive(self, service):
        """Test get_stock_deep_dive aggregates all data."""
        mock_stock = Mock(spec=StockInfo)
        mock_stock.ticker = "RELIANCE.NS"
        mock_stock.company_name = "Reliance Industries Ltd"

        mock_historical = [Mock()]
        mock_quarterly = [Mock()]
        mock_shareholding = Mock()
        mock_dividends = [Mock()]
        mock_fundamental = Mock(spec=FundamentalAnalysis)
        mock_fundamental.health_grade = HealthGrade.EXCELLENT
        mock_fundamental.signal_strength = SignalStrength.BUY

        with patch('core.app_service.fetch_stock_info', return_value=mock_stock), \
             patch('core.app_service.fetch_historical_prices', return_value=mock_historical), \
             patch('core.app_service.fetch_quarterly_results', return_value=mock_quarterly), \
             patch('core.app_service.fetch_shareholding_pattern', return_value=mock_shareholding), \
             patch('core.app_service.fetch_dividend_history', return_value=mock_dividends), \
             patch('core.app_service.analyze_stock_fundamentals', return_value=mock_fundamental) as mock_analyze:

            result = service.get_stock_deep_dive("RELIANCE.NS")

            assert isinstance(result, StockDeepDive)
            assert result.stock == mock_stock
            assert result.historical_prices == mock_historical
            assert result.quarterly_results == mock_quarterly
            assert result.shareholding_pattern == mock_shareholding
            assert result.dividend_history == mock_dividends
            assert result.fundamental_analysis == mock_fundamental
            mock_analyze.assert_called_once_with(mock_stock, include_peers=False)

    def test_get_stock_deep_dive_with_peers(self, service):
        """Test get_stock_deep_dive with peer comparison."""
        mock_stock = Mock(spec=StockInfo)
        mock_fundamental = Mock(spec=FundamentalAnalysis)
        mock_peer_comparison = Mock()

        with patch('core.app_service.fetch_stock_info', return_value=mock_stock), \
             patch('core.app_service.fetch_historical_prices', return_value=[]), \
             patch('core.app_service.fetch_quarterly_results', return_value=[]), \
             patch('core.app_service.fetch_shareholding_pattern', return_value=None), \
             patch('core.app_service.fetch_dividend_history', return_value=[]), \
             patch('core.app_service.analyze_stock_fundamentals', return_value=mock_fundamental), \
             patch('core.app_service.compare_with_peers', return_value=mock_peer_comparison) as mock_compare:

            result = service.get_stock_deep_dive(
                "RELIANCE.NS",
                include_peers=True,
                peer_tickers=["TCS.NS", "INFY.NS"]
            )

            assert result.peer_comparison == mock_peer_comparison
            mock_compare.assert_called_once_with(mock_stock, ["TCS.NS", "INFY.NS"])

    # ============================================================
    # Market Snapshot Tests
    # ============================================================

    def test_get_market_snapshot(self, service):
        """Test get_market_snapshot aggregates all market data."""
        mock_overview = [Mock(spec=MarketIndex)]
        mock_gainers = [Mock(spec=MarketMover)]
        mock_losers = [Mock(spec=MarketMover)]
        mock_global = [Mock(spec=MarketIndex)]
        mock_commodities = [Mock(spec=Commodity)]
        mock_currencies = [Mock(spec=CurrencyRate)]

        with patch('core.app_service.fetch_market_overview', return_value=mock_overview), \
             patch('core.app_service.fetch_market_movers', return_value=(mock_gainers, mock_losers)), \
             patch('core.app_service.fetch_global_indices', return_value=mock_global), \
             patch('core.app_service.fetch_commodities', return_value=mock_commodities), \
             patch('core.app_service.fetch_currency_rates', return_value=mock_currencies):

            result = service.get_market_snapshot()

            assert isinstance(result, MarketSnapshot)
            assert result.overview == mock_overview
            assert result.gainers == mock_gainers
            assert result.losers == mock_losers
            assert result.global_indices == mock_global
            assert result.commodities == mock_commodities
            assert result.currencies == mock_currencies

    # ============================================================
    # Watchlist Tests
    # ============================================================

    def test_get_watchlist(self, service):
        """Test get_watchlist delegates to load_watchlist."""
        mock_entries = [Mock(spec=WatchlistEntry)]

        with patch('core.app_service.load_watchlist', return_value=mock_entries) as mock_load:
            result = service.get_watchlist()

            assert result == mock_entries
            mock_load.assert_called_once()

    def test_toggle_watchlist_add(self, service):
        """Test toggle_watchlist adds new entry."""
        mock_stock = Mock(spec=StockInfo)
        mock_stock.company_name = "Reliance Industries Ltd"
        mock_stock.ticker = "RELIANCE.NS"
        mock_stock.exchange = "NSE"

        with patch('core.app_service.is_in_watchlist', return_value=False), \
             patch('core.app_service.add_to_watchlist') as mock_add:

            result = service.toggle_watchlist(mock_stock)

            assert result is True  # Added
            mock_add.assert_called_once()
            added_entry = mock_add.call_args[0][0]
            assert added_entry.name == "Reliance Industries Ltd"
            assert added_entry.ticker == "RELIANCE.NS"
            assert added_entry.exchange == "NSE"

    def test_toggle_watchlist_remove(self, service):
        """Test toggle_watchlist removes existing entry."""
        mock_stock = Mock(spec=StockInfo)
        mock_stock.company_name = "Reliance Industries Ltd"
        mock_stock.ticker = "RELIANCE.NS"
        mock_stock.exchange = "NSE"

        with patch('core.app_service.is_in_watchlist', return_value=True), \
             patch('core.app_service.remove_from_watchlist') as mock_remove:

            result = service.toggle_watchlist(mock_stock)

            assert result is False  # Removed
            mock_remove.assert_called_once()

    # ============================================================
    # Portfolio Tests
    # ============================================================

    def test_get_portfolio_exists(self, service):
        """Test get_portfolio when portfolio exists."""
        mock_portfolio = Mock(spec=Portfolio)
        mock_portfolio.name = "Default"

        with patch('core.app_service.load_portfolio', return_value=mock_portfolio) as mock_load:
            result = service.get_portfolio()

            assert result == mock_portfolio
            mock_load.assert_called_once()

    def test_get_portfolio_not_found(self, service):
        """Test get_portfolio when no portfolio exists."""
        with patch('core.app_service.load_portfolio', side_effect=FileNotFoundError()):
            result = service.get_portfolio()

            assert result is None

    def test_record_transaction_new_portfolio(self, service):
        """Test recording a transaction creates a new portfolio if none exists."""
        mock_new_portfolio = MagicMock(spec=Portfolio)
        mock_new_portfolio.add_transaction.return_value = mock_new_portfolio

        with (
            patch('core.app_service.load_portfolio', return_value=None),
            patch('core.app_service.Portfolio.create', return_value=mock_new_portfolio) as mock_cls,
            patch('core.app_service.save_portfolio') as mock_save,
        ):
            result = service.record_transaction(
                ticker='TCS.NS',
                exchange='NSE',
                company_name='Tata Consultancy Services',
                transaction_type='BUY',
                quantity=10,
                price_per_share=3850.0,
            )

        assert result == mock_new_portfolio
        mock_cls.assert_called_once()
        mock_new_portfolio.add_transaction.assert_called_once()
        mock_save.assert_called_once_with(mock_new_portfolio)

    def test_record_transaction_existing_portfolio(self, service):
        """Test record_transaction adds to existing portfolio."""
        mock_portfolio = Mock(spec=Portfolio)
        mock_portfolio.add_transaction.return_value = mock_portfolio

        with patch('core.app_service.load_portfolio', return_value=mock_portfolio), \
             patch('core.app_service.save_portfolio') as mock_save:

            result = service.record_transaction(
                ticker="RELIANCE.NS",
                exchange="NSE",
                company_name="Reliance Industries Ltd",
                quantity=Decimal("10"),
                price_per_share=Decimal("2500"),
                fees=Decimal("10"),
                taxes=Decimal("5"),
                date=date.today(),
                notes="Test buy",
                transaction_type=TransactionType.BUY,
            )

            assert result == mock_portfolio
            mock_portfolio.add_transaction.assert_called_once()
            mock_save.assert_called_once_with(mock_portfolio)

    def test_refresh_portfolio_prices(self, service):
        """Test refresh_portfolio_prices updates holding prices."""
        mock_holding1 = Mock()
        mock_holding1.ticker = "RELIANCE.NS"
        mock_holding1.exchange = "NSE"

        mock_holding2 = Mock()
        mock_holding2.ticker = "TCS.NS"
        mock_holding2.exchange = "NSE"

        mock_portfolio = Mock(spec=Portfolio)
        mock_portfolio.active_holdings = [mock_holding1, mock_holding2]
        mock_portfolio.update_holding_price.return_value = mock_portfolio

        mock_stock1 = Mock(spec=StockInfo)
        mock_stock1.current_price = Decimal("2600")
        mock_stock2 = Mock(spec=StockInfo)
        mock_stock2.current_price = Decimal("3500")

        with patch('core.app_service.load_portfolio', return_value=mock_portfolio), \
             patch('core.app_service.fetch_stock_info', side_effect=[mock_stock1, mock_stock2]), \
             patch('core.app_service.save_portfolio') as mock_save:

            updated, failed = service.refresh_portfolio_prices()

            assert updated == 2
            assert failed == 0
            assert mock_portfolio.update_holding_price.call_count == 2
            mock_save.assert_called_once_with(mock_portfolio)

    def test_refresh_portfolio_prices_partial_failure(self, service):
        """Test refresh_portfolio_prices handles partial failures."""
        mock_holding1 = Mock()
        mock_holding1.ticker = "RELIANCE.NS"
        mock_holding1.exchange = "NSE"

        mock_holding2 = Mock()
        mock_holding2.ticker = "INVALID.NS"
        mock_holding2.exchange = "NSE"

        mock_portfolio = Mock(spec=Portfolio)
        mock_portfolio.active_holdings = [mock_holding1, mock_holding2]
        mock_portfolio.update_holding_price.return_value = mock_portfolio

        mock_stock1 = Mock(spec=StockInfo)
        mock_stock1.current_price = Decimal("2600")

        with patch('core.app_service.load_portfolio', return_value=mock_portfolio), \
             patch('core.app_service.fetch_stock_info', side_effect=[mock_stock1, Exception("Not found")]), \
             patch('core.app_service.save_portfolio') as mock_save:

            updated, failed = service.refresh_portfolio_prices()

            assert updated == 1
            assert failed == 1
            mock_save.assert_called_once_with(mock_portfolio)

    def test_refresh_portfolio_prices_no_portfolio(self, service):
        """Test refresh_portfolio_prices when no portfolio exists."""
        with patch('core.app_service.load_portfolio', side_effect=FileNotFoundError()):
            updated, failed = service.refresh_portfolio_prices()

            assert updated == 0
            assert failed == 0

    def test_refresh_portfolio_prices_no_holdings(self, service):
        """Test refresh_portfolio_prices when no active holdings."""
        mock_portfolio = Mock(spec=Portfolio)
        mock_portfolio.active_holdings = []

        with patch('core.app_service.load_portfolio', return_value=mock_portfolio):
            updated, failed = service.refresh_portfolio_prices()

            assert updated == 0
            assert failed == 0

    def test_backup_portfolio(self, service):
        """Test backup_portfolio delegates to backup function."""
        mock_path = Mock()
        mock_path.__str__ = Mock(return_value="/path/to/backup.json")

        with patch('core.app_service.backup_portfolio', return_value=mock_path) as mock_backup:
            result = service.backup_portfolio()

            assert result == mock_path
            mock_backup.assert_called_once()

    def test_restore_portfolio(self, service):
        """Test restore_portfolio delegates to restore function."""
        mock_portfolio = Mock(spec=Portfolio)
        mock_path = Mock()

        with patch('core.app_service.restore_backup', return_value=mock_portfolio) as mock_restore:
            result = service.restore_portfolio(mock_path)

            assert result == mock_portfolio
            mock_restore.assert_called_once_with(mock_path)

    # ============================================================
    # News Tests
    # ============================================================

    def test_get_stock_news_enhanced(self, service):
        """Test get_stock_news with enhanced=True."""
        mock_articles = [Mock(spec=EnhancedNewsArticle)]

        with patch('core.app_service.fetch_enhanced_stock_news', return_value=mock_articles) as mock_fetch:
            result = service.get_stock_news("Reliance", ticker="RELIANCE.NS", count=10, enhanced=True)

            assert result == mock_articles
            mock_fetch.assert_called_once_with("Reliance", 10, "RELIANCE.NS", min_relevance=0.1)

    def test_get_stock_news_basic(self, service):
        """Test get_stock_news with enhanced=False."""
        mock_articles = [Mock(spec=NewsArticle)]

        with patch('core.app_service.fetch_stock_news', return_value=mock_articles) as mock_fetch:
            result = service.get_stock_news("Reliance", ticker="RELIANCE.NS", count=10, enhanced=False)

            assert result == mock_articles
            mock_fetch.assert_called_once_with("Reliance", 10, "RELIANCE.NS")

    # ============================================================
    # AI Summary Tests
    # ============================================================

    def test_generate_ai_stock_summary_ai_unavailable(self, service):
        """Test generate_ai_stock_summary returns None when AI unavailable."""
        service._settings.is_ai_configured = False

        mock_stock = Mock(spec=StockInfo)

        result = service.generate_ai_stock_summary(mock_stock, [])

        assert result is None

    def test_generate_ai_stock_summary_success(self, service):
        """Test generate_ai_stock_summary succeeds when AI available."""
        service._settings.is_ai_configured = True

        mock_stock = Mock(spec=StockInfo)
        mock_summary = Mock(spec=StockSummary)

        with patch('core.app_service.is_ai_available', return_value=True), \
             patch('core.app_service.generate_stock_summary', return_value=mock_summary) as mock_gen:

            result = service.generate_ai_stock_summary(mock_stock, [])

            assert result == mock_summary
            mock_gen.assert_called_once_with(mock_stock, [])

    def test_generate_ai_stock_summary_ai_error(self, service):
        """Test generate_ai_stock_summary handles AIError."""
        service._settings.is_ai_configured = True

        mock_stock = Mock(spec=StockInfo)

        with patch('core.app_service.is_ai_available', return_value=True), \
             patch('core.app_service.generate_stock_summary', side_effect=AIError("API error", 500)):

            result = service.generate_ai_stock_summary(mock_stock, [])

            assert result is None

    def test_generate_ai_stock_summary_generic_error(self, service):
        """Test generate_ai_stock_summary handles generic exception."""
        service._settings.is_ai_configured = True

        mock_stock = Mock(spec=StockInfo)

        with patch('core.app_service.is_ai_available', return_value=True), \
             patch('core.app_service.generate_stock_summary', side_effect=Exception("Network error")):

            result = service.generate_ai_stock_summary(mock_stock, [])

            assert result is None

    def test_generate_ai_news_summary_ai_unavailable(self, service):
        """Test generate_ai_news_summary returns None when AI unavailable."""
        service._settings.is_ai_configured = False

        mock_articles = [Mock(spec=NewsArticle)]

        result = service.generate_ai_news_summary("Reliance", mock_articles)

        assert result is None

    def test_generate_ai_news_summary_no_articles(self, service):
        """Test generate_ai_news_summary returns None with no articles."""
        service._settings.is_ai_configured = True

        with patch('core.app_service.is_ai_available', return_value=True):
            result = service.generate_ai_news_summary("Reliance", [])

            assert result is None

    def test_generate_ai_news_summary_success(self, service):
        """Test generate_ai_news_summary succeeds when AI available."""
        service._settings.is_ai_configured = True

        mock_articles = [Mock(spec=NewsArticle)]
        mock_summary = Mock(spec=NewsSummary)

        with patch('core.app_service.is_ai_available', return_value=True), \
             patch('core.app_service.generate_news_summary', return_value=mock_summary) as mock_gen:

            result = service.generate_ai_news_summary("Reliance", mock_articles)

            assert result == mock_summary
            mock_gen.assert_called_once_with(mock_articles, "Reliance")

    def test_generate_ai_news_summary_ai_error(self, service):
        """Test generate_ai_news_summary handles AIError."""
        service._settings.is_ai_configured = True

        mock_articles = [Mock(spec=NewsArticle)]

        with patch('core.app_service.is_ai_available', return_value=True), \
             patch('core.app_service.generate_news_summary', side_effect=AIError("API error", 500)):

            result = service.generate_ai_news_summary("Reliance", mock_articles)

            assert result is None

    def test_is_ai_configured(self, service):
        """Test is_ai_configured returns settings value."""
        service._settings.is_ai_configured = True
        assert service.is_ai_configured() is True

        service._settings.is_ai_configured = False
        assert service.is_ai_configured() is False

    # ============================================================
    # Cache Management Tests
    # ============================================================

    def test_invalidate_cache(self, service):
        """Test invalidate_cache delegates to cache manager."""
        with patch('core.app_service.invalidate_cache') as mock_invalidate:
            service.invalidate_cache("stock")
            mock_invalidate.assert_called_once_with("stock")

            service.invalidate_cache(None)
            mock_invalidate.assert_called_with(None)

    def test_get_cache_stats(self, service):
        """Test get_cache_stats returns cache statistics."""
        mock_stats = {"memory": {"entries": 10}, "disk": {"entries": 50}}
        service._cache.get_stats.return_value = mock_stats

        result = service.get_cache_stats()

        assert result == mock_stats
        service._cache.get_stats.assert_called_once()

    # ============================================================
    # Rate Limiter Tests
    # ============================================================

    def test_rate_limiter_property(self, service):
        """Test rate_limiter property returns the limiter."""
        mock_limiter = Mock()
        service._rate_limiter = mock_limiter

        result = service.rate_limiter

        assert result == mock_limiter

    # ============================================================
    # Settings Property Tests
    # ============================================================

    def test_settings_property(self, service, mock_settings):
        """Test settings property returns settings."""
        result = service.settings

        assert result == mock_settings


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
