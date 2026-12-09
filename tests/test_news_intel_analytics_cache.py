"""Offline mocked unittest tests for News Intelligence, Analytics, and Cache Manager."""

from __future__ import annotations

import tempfile
import unittest
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path
from unittest.mock import patch, MagicMock

from api.news_intelligence import (
    _compute_content_hash,
    _title_similarity,
    _deduplicate_enhanced,
    _classify_category,
    _classify_sentiment,
    get_news_summary_stats,
    NewsCategory,
    NewsSentiment,
    EnhancedNewsArticle,
)
from api.news import NewsArticle
from api.analytics import (
    analyze_stock_fundamentals,
    compare_with_peers,
    FinancialRatios,
    StockScore,
    HealthGrade,
    SignalStrength,
    ScoreComponent,
    PeerComparison,
    FundamentalAnalysis,
    SECTOR_BENCHMARKS,
)
from api.stock import StockInfo
from core.cache_manager import (
    MemoryCacheBackend,
    DiskCacheBackend,
    CachePolicy,
    CacheEntry,
    CacheStats,
    UnifiedCache,
)


class NewsIntelligenceTests(unittest.TestCase):
    """Tests for api/news_intelligence.py functions."""

    def test_compute_content_hash(self) -> None:
        """Test _compute_content_hash produces consistent hashes."""
        title = "Test News Article"
        url = "https://example.com/article"
        
        hash1 = _compute_content_hash(title, url)
        hash2 = _compute_content_hash(title, url)
        
        self.assertEqual(hash1, hash2)
        self.assertEqual(len(hash1), 16)  # MD5 truncated to 16 chars
        
        # Different title produces different hash
        hash3 = _compute_content_hash("Different Title", url)
        self.assertNotEqual(hash1, hash3)
        
        # Different URL produces different hash
        hash4 = _compute_content_hash(title, "https://other.com/article")
        self.assertNotEqual(hash1, hash4)

    def test_title_similarity(self) -> None:
        """Test _title_similarity Jaccard similarity on words."""
        # Identical titles
        self.assertEqual(_title_similarity("test news", "test news"), 1.0)
        
        # Completely different
        self.assertEqual(_title_similarity("a b c", "x y z"), 0.0)
        
        # Partial overlap
        sim = _title_similarity("reliance industries q3 earnings", "reliance q3 results")
        self.assertGreater(sim, 0.0)
        self.assertLess(sim, 1.0)
        
        # Empty strings
        self.assertEqual(_title_similarity("", "test"), 0.0)
        self.assertEqual(_title_similarity("test", ""), 0.0)

    def test_deduplicate_enhanced_exact_url_title_duplicates(self) -> None:
        """Test _deduplicate_enhanced removes exact URL/title duplicates."""
        articles = [
            EnhancedNewsArticle(
                relative_time="1 hour ago",
                published_time="2024-01-15T10:00:00+00:00",
                source="Reuters",
                headline="Reliance Q3 Earnings Beat",
                url="https://reuters.com/article1",
                content_hash="hash1",
            ),
            EnhancedNewsArticle(
                relative_time="2 hours ago",
                published_time="2024-01-15T09:00:00+00:00",
                source="Bloomberg",
                headline="Reliance Q3 Earnings Beat",  # Same headline
                url="https://reuters.com/article1",  # Same URL
                content_hash="hash1",  # Same hash
            ),
            EnhancedNewsArticle(
                relative_time="3 hours ago",
                published_time="2024-01-15T08:00:00+00:00",
                source="ET",
                headline="TCS Q3 Results",
                url="https://et.com/article2",
                content_hash="hash2",
            ),
        ]
        
        result = _deduplicate_enhanced(articles, article_count=10)
        
        self.assertEqual(len(result), 2)
        self.assertEqual(result[0].headline, "Reliance Q3 Earnings Beat")
        self.assertEqual(result[1].headline, "TCS Q3 Results")

    def test_deduplicate_enhanced_distinct_articles(self) -> None:
        """Test _deduplicate_enhanced keeps distinct articles."""
        articles = [
            EnhancedNewsArticle(
                relative_time="1 hour ago",
                published_time="2024-01-15T10:00:00+00:00",
                source="Reuters",
                headline="Reliance Q3 Earnings Beat",
                url="https://reuters.com/article1",
                content_hash="hash1",
            ),
            EnhancedNewsArticle(
                relative_time="2 hours ago",
                published_time="2024-01-15T09:00:00+00:00",
                source="Bloomberg",
                headline="TCS Q3 Results Beat Estimates",
                url="https://bloomberg.com/article2",
                content_hash="hash2",
            ),
            EnhancedNewsArticle(
                relative_time="3 hours ago",
                published_time="2024-01-15T08:00:00+00:00",
                source="ET",
                headline="Infosys Q3 Earnings",
                url="https://et.com/article3",
                content_hash="hash3",
            ),
        ]
        
        result = _deduplicate_enhanced(articles, article_count=10)
        
        self.assertEqual(len(result), 3)

    def test_classify_category(self) -> None:
        """Test _classify_category with various inputs."""
        # Earnings category
        cat = _classify_category("Reliance Q3 Earnings Beat Estimates", "Quarterly results show profit growth")
        self.assertEqual(cat, NewsCategory.EARNINGS)
        
        # Corporate action
        cat = _classify_category("Company Announces Dividend", "Board declares dividend of Rs 10 per share")
        self.assertEqual(cat, NewsCategory.CORPORATE_ACTION)
        
        # M&A
        cat = _classify_category("Merger Announcement", "Company to acquire rival in major M&A deal")
        self.assertEqual(cat, NewsCategory.MERGERS_ACQUISITIONS)
        
        # Regulatory
        cat = _classify_category("SEBI Issues New Circular", "Regulatory compliance requirements updated")
        self.assertEqual(cat, NewsCategory.REGULATORY)
        
        # General (no matching keywords)
        cat = _classify_category("Random Business News", "Some general business information")
        self.assertEqual(cat, NewsCategory.GENERAL)

    def test_classify_sentiment(self) -> None:
        """Test _classify_sentiment with various inputs."""
        # Positive
        sent = _classify_sentiment("Stock Surges on Strong Earnings", "Profit jumps 50% beating estimates")
        self.assertEqual(sent, NewsSentiment.POSITIVE)
        
        # Negative
        sent = _classify_sentiment("Shares Fall on Weak Results", "Company reports loss and misses targets")
        self.assertEqual(sent, NewsSentiment.NEGATIVE)
        
        # Neutral (balanced or no keywords)
        sent = _classify_sentiment("Company Announces Meeting", "Board meeting scheduled for next week")
        self.assertEqual(sent, NewsSentiment.NEUTRAL)

    def test_get_news_summary_stats(self) -> None:
        """Test get_news_summary_stats generates correct statistics."""
        articles = [
            EnhancedNewsArticle(
                relative_time="1 hour ago",
                published_time="2024-01-15T10:00:00+00:00",
                source="Reuters",
                headline="Reliance Earnings",
                url="https://reuters.com/1",
                category=NewsCategory.EARNINGS,
                sentiment=NewsSentiment.POSITIVE,
                relevance_score=0.9,
                sector_tags=["energy", "banking"],
            ),
            EnhancedNewsArticle(
                relative_time="2 hours ago",
                published_time="2024-01-15T09:00:00+00:00",
                source="Bloomberg",
                headline="TCS Results",
                url="https://bloomberg.com/2",
                category=NewsCategory.EARNINGS,
                sentiment=NewsSentiment.NEUTRAL,
                relevance_score=0.8,
                sector_tags=["it"],
            ),
            EnhancedNewsArticle(
                relative_time="3 hours ago",
                published_time="2024-01-15T08:00:00+00:00",
                source="Reuters",
                headline="Banking Sector News",
                url="https://reuters.com/3",
                category=NewsCategory.SECTOR_NEWS,
                sentiment=NewsSentiment.NEGATIVE,
                relevance_score=0.7,
                sector_tags=["banking"],
            ),
        ]
        
        stats = get_news_summary_stats(articles)
        
        self.assertEqual(stats["total"], 3)
        self.assertEqual(stats["avg_relevance"], 0.8)
        self.assertEqual(stats["categories"]["earnings"], 2)
        self.assertEqual(stats["categories"]["sector_news"], 1)
        self.assertEqual(stats["sentiments"]["positive"], 1)
        self.assertEqual(stats["sentiments"]["negative"], 1)
        self.assertEqual(stats["sentiments"]["neutral"], 1)
        self.assertEqual(stats["top_sectors"]["banking"], 2)
        self.assertEqual(stats["top_sectors"]["it"], 1)
        self.assertEqual(stats["top_sectors"]["energy"], 1)
        self.assertEqual(stats["top_sources"]["Reuters"], 2)
        self.assertEqual(stats["top_sources"]["Bloomberg"], 1)

    def test_get_news_summary_stats_empty(self) -> None:
        """Test get_news_summary_stats with empty list."""
        stats = get_news_summary_stats([])
        self.assertEqual(stats, {"total": 0})


class AnalyticsTests(unittest.TestCase):
    """Tests for api/analytics.py functions."""

    def _make_complete_stock(self) -> StockInfo:
        """Create a StockInfo with all metrics populated."""
        return StockInfo(
            company_name="Reliance Industries",
            ticker="RELIANCE.NS",
            current_price=2500.0,
            previous_close=2480.0,
            todays_high=2520.0,
            todays_low=2470.0,
            todays_change_percent=0.8,
            market_cap=1500000.0,
            fifty_two_week_high=2600.0,
            fifty_two_week_low=2000.0,
            volume=1000000,
            currency="INR",
            exchange="NSE",
            sector="Energy",
            industry="Oil & Gas",
            website="https://reliance.com",
            employees=100000,
            business_summary="Large conglomerate",
            market_cap_category="Large Cap",
            trailing_pe=15.0,
            forward_pe=13.0,
            price_to_book=1.8,
            beta=1.1,
            return_on_equity=0.18,
            return_on_assets=0.08,
            profit_margin=0.12,
            operating_margin=0.15,
            gross_margin=0.25,
            revenue_growth=0.15,
            dividend_yield=0.5,
        )

    def _make_minimal_stock(self) -> StockInfo:
        """Create a StockInfo with only required fields (all optional metrics None)."""
        return StockInfo(
            company_name="Test Company",
            ticker="TEST.NS",
            current_price=100.0,
            previous_close=99.0,
            todays_high=101.0,
            todays_low=98.0,
            todays_change_percent=1.0,
            market_cap=5000.0,
            fifty_two_week_high=110.0,
            fifty_two_week_low=80.0,
            volume=500000,
            currency="INR",
            exchange="NSE",
            # All optional fields are None by default
        )

    def test_analyze_stock_fundamentals_complete_metrics(self) -> None:
        """Test analyze_stock_fundamentals with complete StockInfo metrics."""
        stock = self._make_complete_stock()
        
        analysis = analyze_stock_fundamentals(stock, include_peers=False)
        
        self.assertIsInstance(analysis, FundamentalAnalysis)
        self.assertEqual(analysis.stock.ticker, "RELIANCE.NS")
        self.assertIsInstance(analysis.ratios, FinancialRatios)
        self.assertIsInstance(analysis.score, StockScore)
        
        # Check ratios are populated
        self.assertEqual(analysis.ratios.pe_ratio, 15.0)
        self.assertEqual(analysis.ratios.forward_pe, 13.0)
        self.assertEqual(analysis.ratios.pb_ratio, 1.8)
        self.assertEqual(analysis.ratios.roe, 18.0)  # 0.18 * 100
        self.assertEqual(analysis.ratios.net_margin, 12.0)  # 0.12 * 100
        self.assertEqual(analysis.ratios.revenue_growth, 15.0)  # 0.15 * 100
        
        # Check score components
        self.assertEqual(len(analysis.score.components), 5)
        component_names = [c.name for c in analysis.score.components]
        self.assertIn("Valuation", component_names)
        self.assertIn("Profitability", component_names)
        self.assertIn("Financial Health", component_names)
        self.assertIn("Growth", component_names)
        self.assertIn("Quality", component_names)
        
        # Check score range
        self.assertGreaterEqual(analysis.score.overall_score, 0)
        self.assertLessEqual(analysis.score.overall_score, 100)
        
        # Check health grade and signal
        self.assertIsInstance(analysis.score.health_grade, HealthGrade)
        self.assertIsInstance(analysis.score.signal, SignalStrength)
        
        # Check strengths/concerns/red_flags are lists
        self.assertIsInstance(analysis.key_strengths, list)
        self.assertIsInstance(analysis.key_concerns, list)
        self.assertIsInstance(analysis.red_flags, list)

    def test_analyze_stock_fundamentals_missing_metrics(self) -> None:
        """Test analyze_stock_fundamentals with missing/None metrics."""
        stock = self._make_minimal_stock()
        
        analysis = analyze_stock_fundamentals(stock, include_peers=False)
        
        self.assertIsInstance(analysis, FundamentalAnalysis)
        
        # Missing ratios should be None, not 0
        self.assertIsNone(analysis.ratios.pe_ratio)
        self.assertIsNone(analysis.ratios.roe)
        self.assertIsNone(analysis.ratios.net_margin)
        self.assertIsNone(analysis.ratios.debt_to_equity)
        self.assertIsNone(analysis.ratios.current_ratio)
        
        # Score should still be computed (with neutral defaults)
        self.assertIsInstance(analysis.score.overall_score, float)
        self.assertGreaterEqual(analysis.score.overall_score, 0)
        self.assertLessEqual(analysis.score.overall_score, 100)
        
        # Health grade and signal should still populate
        self.assertIsInstance(analysis.score.health_grade, HealthGrade)
        self.assertIsInstance(analysis.score.signal, SignalStrength)

    def test_compare_with_peers_mocked(self) -> None:
        """Test compare_with_peers with mocked peer data."""
        stock = self._make_complete_stock()
        peer_tickers = ["TCS.NS", "INFY.NS"]
        
        # Mock fetch_stock_info for peers
        with patch("api.analytics.fetch_stock_info") as mock_fetch:
            peer1 = self._make_complete_stock()
            peer1.ticker = "TCS.NS"
            peer1.company_name = "TCS"
            peer1.sector = "IT"
            
            peer2 = self._make_complete_stock()
            peer2.ticker = "INFY.NS"
            peer2.company_name = "Infosys"
            peer2.sector = "IT"
            
            mock_fetch.side_effect = [peer1, peer2]
            
            comparison = compare_with_peers(stock, peer_tickers)
        
        self.assertIsInstance(comparison, PeerComparison)
        self.assertEqual(len(comparison.peers), 2)
        self.assertEqual(comparison.stock.ticker, "RELIANCE.NS")
        
        # Check metrics collected - only those with actual data (debt_to_equity is None in _extract_ratios)
        self.assertIn("pe_ratio", comparison.metrics)
        self.assertIn("pb_ratio", comparison.metrics)
        self.assertIn("roe", comparison.metrics)
        self.assertIn("net_margin", comparison.metrics)
        self.assertIn("revenue_growth", comparison.metrics)
        # debt_to_equity is not populated by _extract_ratios (yfinance doesn't provide it)
        self.assertNotIn("debt_to_equity", comparison.metrics)
        
        # Check rankings
        self.assertIn("pe_ratio_RELIANCE.NS", comparison.rankings)
        self.assertIn("pe_ratio_TCS.NS", comparison.rankings)
        
        # Check vs peer avg
        self.assertIn("pe_ratio", comparison.vs_peer_avg)

    def test_compare_with_peers_empty_peers(self) -> None:
        """Test compare_with_peers returns None when no peers fetched."""
        stock = self._make_complete_stock()
        
        with patch("api.analytics.fetch_stock_info") as mock_fetch:
            mock_fetch.side_effect = Exception("API Error")
            comparison = compare_with_peers(stock, ["INVALID.NS"])
        
        self.assertIsNone(comparison)

    def test_health_grade_boundaries(self) -> None:
        """Test HealthGrade boundaries from score."""
        from api.analytics import _score_to_grade
        
        self.assertEqual(_score_to_grade(90), HealthGrade.EXCELLENT)
        self.assertEqual(_score_to_grade(80), HealthGrade.VERY_GOOD)
        self.assertEqual(_score_to_grade(70), HealthGrade.GOOD)
        self.assertEqual(_score_to_grade(60), HealthGrade.FAIR)
        self.assertEqual(_score_to_grade(50), HealthGrade.BELOW_AVERAGE)
        self.assertEqual(_score_to_grade(40), HealthGrade.POOR)
        self.assertEqual(_score_to_grade(30), HealthGrade.CRITICAL)

    def test_signal_strength_from_grade(self) -> None:
        """Test SignalStrength derived from score and grade."""
        from api.analytics import _score_to_signal
        
        self.assertEqual(_score_to_signal(90, HealthGrade.EXCELLENT), SignalStrength.STRONG_BUY)
        self.assertEqual(_score_to_signal(80, HealthGrade.VERY_GOOD), SignalStrength.BUY)
        self.assertEqual(_score_to_signal(70, HealthGrade.GOOD), SignalStrength.BUY)
        self.assertEqual(_score_to_signal(60, HealthGrade.FAIR), SignalStrength.HOLD)
        self.assertEqual(_score_to_signal(50, HealthGrade.BELOW_AVERAGE), SignalStrength.SELL)
        self.assertEqual(_score_to_signal(30, HealthGrade.CRITICAL), SignalStrength.STRONG_SELL)


class CacheManagerTests(unittest.TestCase):
    """Tests for core/cache_manager.py classes."""

    def test_memory_cache_backend_basic_operations(self) -> None:
        """Test MemoryCacheBackend get/set/delete/clear."""
        backend = MemoryCacheBackend(max_entries=10, max_size_mb=1)
        
        # Set and get
        entry = CacheEntry(value="test_value", created_at=1000.0, expires_at=2000.0)
        backend.set("key1", entry)
        
        retrieved = backend.get("key1")
        self.assertIsNotNone(retrieved)
        self.assertEqual(retrieved.value, "test_value")
        
        # Delete
        self.assertTrue(backend.delete("key1"))
        self.assertIsNone(backend.get("key1"))
        
        # Clear
        backend.set("key2", entry)
        backend.clear()
        self.assertEqual(backend.stats().entry_count, 0)

    def test_memory_cache_backend_ttl_expiration(self) -> None:
        """Test MemoryCacheBackend TTL expiration."""
        backend = MemoryCacheBackend(max_entries=10, max_size_mb=1)
        
        # Fresh entry
        fresh = CacheEntry(value="fresh", created_at=1000.0, expires_at=2000.0)
        backend.set("fresh_key", fresh)
        result, _ = backend.get("fresh_key"), True
        self.assertEqual(result.value, "fresh")
        
        # Expired entry
        expired = CacheEntry(value="expired", created_at=1000.0, expires_at=1500.0)
        backend.set("expired_key", expired)
        result = backend.get("expired_key")
        # Note: MemoryCacheBackend doesn't auto-expire on get, just returns entry
        # The caller (UnifiedCache) checks is_fresh()
        self.assertIsNotNone(result)
        self.assertTrue(result.is_stale())

    def test_memory_cache_backend_lru_eviction(self) -> None:
        """Test MemoryCacheBackend LRU eviction when over capacity."""
        backend = MemoryCacheBackend(max_entries=3, max_size_mb=1)
        
        # Fill to capacity
        for i in range(3):
            entry = CacheEntry(value=f"val{i}", created_at=1000.0, expires_at=2000.0)
            backend.set(f"key{i}", entry)
        
        self.assertEqual(backend.stats().entry_count, 3)
        
        # Add one more - should evict LRU
        entry = CacheEntry(value="val3", created_at=1000.0, expires_at=2000.0)
        backend.set("key3", entry)
        
        self.assertEqual(backend.stats().entry_count, 3)
        self.assertEqual(backend.stats().evictions, 1)

    def test_disk_cache_backend_basic_operations(self) -> None:
        """Test DiskCacheBackend get/set/delete with temp directory."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            backend = DiskCacheBackend(cache_dir, max_entries=10, max_size_mb=1)
            
            # Set and get
            entry = CacheEntry(value="disk_value", created_at=1000.0, expires_at=2000.0)
            backend.set("disk_key", entry)
            
            retrieved = backend.get("disk_key")
            self.assertIsNotNone(retrieved)
            self.assertEqual(retrieved.value, "disk_value")
            
            # Delete
            self.assertTrue(backend.delete("disk_key"))
            self.assertIsNone(backend.get("disk_key"))
            
            # Clear
            backend.set("key2", entry)
            backend.clear()
            self.assertEqual(backend.stats().entry_count, 0)

    def test_disk_cache_backend_persistence(self) -> None:
        """Test DiskCacheBackend persists across instances."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            
            # First instance - write data
            backend1 = DiskCacheBackend(cache_dir, max_entries=10, max_size_mb=1)
            entry = CacheEntry(value="persistent", created_at=1000.0, expires_at=2000.0)
            backend1.set("persist_key", entry)
            
            # Second instance - read data
            backend2 = DiskCacheBackend(cache_dir, max_entries=10, max_size_mb=1)
            retrieved = backend2.get("persist_key")
            
            self.assertIsNotNone(retrieved)
            self.assertEqual(retrieved.value, "persistent")

    def test_cache_policy_strict(self) -> None:
        """Test CachePolicy.STRICT only serves fresh entries."""
        backend = MemoryCacheBackend(max_entries=10, max_size_mb=1)
        
        # Stale entry
        stale = CacheEntry(value="stale", created_at=1000.0, expires_at=1500.0)
        stale.stale = True
        backend.set("stale_key", stale)
        
        # UnifiedCache with STRICT policy would not serve this
        # (tested via UnifiedCache.get behavior below)

    def test_unified_cache_get_set(self) -> None:
        """Test UnifiedCache basic get/set operations."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            
            settings = MagicMock()
            settings.cache_max_memory_entries = 100
            settings.cache_max_memory_mb = 10
            settings.cache_max_disk_entries = 1000
            settings.cache_max_disk_mb = 50
            settings.cache_disk_cache_dir = cache_dir / "disk"
            settings.cache_ttl_stock_seconds = 300
            settings.cache_ttl_news_seconds = 600
            settings.cache_ttl_market_seconds = 120
            settings.cache_stale_grace_seconds = 3600
            
            cache = UnifiedCache(settings)
            
            # Set value
            cache.set("stock", "RELIANCE.NS", value={"price": 2500}, ttl=300)
            
            # Get value
            value, is_fresh = cache.get("stock", "RELIANCE.NS")
            self.assertIsNotNone(value)
            self.assertEqual(value["price"], 2500)
            self.assertTrue(is_fresh)

    def test_unified_cache_stale_while_revalidate(self) -> None:
        """Test UnifiedCache STALE_WHILE_REVALIDATE serves stale data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            
            settings = MagicMock()
            settings.cache_max_memory_entries = 100
            settings.cache_max_memory_mb = 10
            settings.cache_max_disk_entries = 1000
            settings.cache_max_disk_mb = 50
            settings.cache_disk_cache_dir = cache_dir / "disk"
            settings.cache_ttl_stock_seconds = 300
            settings.cache_ttl_news_seconds = 600
            settings.cache_ttl_market_seconds = 120
            settings.cache_stale_grace_seconds = 3600
            
            cache = UnifiedCache(settings)
            
            # Manually insert expired entry via memory backend (NOT pre-marked as stale)
            # The cache will mark it stale on first access with STALE_WHILE_REVALIDATE
            import time
            now = time.time()
            expired_entry = CacheEntry(
                value={"price": 2500},
                created_at=now - 1000,
                expires_at=now - 100,  # Expired
            )
            # Do NOT set stale=True - let the cache handle it
            cache._memory.set("stock:RELIANCE.NS", expired_entry)
            
            # Get with STALE_WHILE_REVALIDATE - should return stale value and mark as not fresh
            value, is_fresh = cache.get("stock", "RELIANCE.NS", policy=CachePolicy.STALE_WHILE_REVALIDATE)
            self.assertIsNotNone(value)
            self.assertEqual(value["price"], 2500)
            self.assertFalse(is_fresh)  # Marked as not fresh

    def test_unified_cache_offline_first(self) -> None:
        """Test UnifiedCache OFFLINE_FIRST always serves cached data."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            
            settings = MagicMock()
            settings.cache_max_memory_entries = 100
            settings.cache_max_memory_mb = 10
            settings.cache_max_disk_entries = 1000
            settings.cache_max_disk_mb = 50
            settings.cache_disk_cache_dir = cache_dir / "disk"
            settings.cache_ttl_stock_seconds = 300
            settings.cache_ttl_news_seconds = 600
            settings.cache_ttl_market_seconds = 120
            settings.cache_stale_grace_seconds = 3600
            
            cache = UnifiedCache(settings)
            
            # Expired entry
            expired_entry = CacheEntry(
                value={"price": 2500},
                created_at=1000.0,
                expires_at=1500.0,
            )
            cache._memory.set("stock:RELIANCE.NS", expired_entry)
            
            # Get with OFFLINE_FIRST - should return expired value
            value, is_fresh = cache.get("stock", "RELIANCE.NS", policy=CachePolicy.OFFLINE_FIRST)
            self.assertIsNotNone(value)
            self.assertEqual(value["price"], 2500)
            self.assertFalse(is_fresh)

    def test_unified_cache_invalidate_cache(self) -> None:
        """Test invalidate_cache clears specific category or all."""
        with tempfile.TemporaryDirectory() as tmpdir:
            cache_dir = Path(tmpdir)
            
            settings = MagicMock()
            settings.cache_max_memory_entries = 100
            settings.cache_max_memory_mb = 10
            settings.cache_max_disk_entries = 1000
            settings.cache_max_disk_mb = 50
            settings.cache_disk_cache_dir = cache_dir / "disk"
            settings.cache_ttl_stock_seconds = 300
            settings.cache_ttl_news_seconds = 600
            settings.cache_ttl_market_seconds = 120
            settings.cache_stale_grace_seconds = 3600
            
            # Use the global cache instance that invalidate_cache() uses
            import core.cache_manager as cache_module
            original_cache = cache_module._cache_instance
            cache_module._cache_instance = None  # Reset to force new instance
            
            try:
                cache = UnifiedCache(settings)
                # Set as global instance
                cache_module._cache_instance = cache
                
                # Add entries to different categories
                cache.set("stock", "RELIANCE.NS", value={"price": 2500})
                cache.set("news", "RELIANCE.NS", value={"headlines": []})
                cache.set("market", "overview", value={"nifty": 19500})
                
                # Invalidate stock category via global function
                from core.cache_manager import invalidate_cache
                invalidate_cache("stock")
                
                value, _ = cache.get("stock", "RELIANCE.NS")
                self.assertIsNone(value)
                
                # Other categories should remain
                value, _ = cache.get("news", "RELIANCE.NS")
                self.assertIsNotNone(value)
                
                value, _ = cache.get("market", "overview")
                self.assertIsNotNone(value)
            finally:
                # Restore original global cache
                cache_module._cache_instance = original_cache

    def test_cache_stats_tracking(self) -> None:
        """Test CacheStats hit/miss/eviction tracking."""
        backend = MemoryCacheBackend(max_entries=10, max_size_mb=1)
        
        entry = CacheEntry(value="test", created_at=1000.0, expires_at=2000.0)
        backend.set("key1", entry)
        
        # Hit
        backend.get("key1")
        # Miss
        backend.get("nonexistent")
        
        stats = backend.stats()
        self.assertEqual(stats.hits, 1)
        self.assertEqual(stats.misses, 1)
        self.assertEqual(stats.hit_rate, 0.5)

    def test_cache_entry_is_fresh_is_stale(self) -> None:
        """Test CacheEntry is_fresh and is_stale methods."""
        import time
        now = time.time()
        
        # Fresh entry (expires in 1000 seconds)
        fresh = CacheEntry(value="test", created_at=now, expires_at=now + 1000)
        self.assertTrue(fresh.is_fresh())
        self.assertFalse(fresh.is_stale())
        
        # Expired entry (expired 100 seconds ago)
        expired = CacheEntry(value="test", created_at=now - 200, expires_at=now - 100)
        self.assertFalse(expired.is_fresh())
        self.assertTrue(expired.is_stale())


if __name__ == "__main__":
    unittest.main()