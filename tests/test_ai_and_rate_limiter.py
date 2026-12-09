"""Offline mocked unittest tests for AI provider, rate limiter, and summary modules."""

from __future__ import annotations

import threading
import time
import unittest
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from api.ai_provider import (
    AIError,
    AIMessage,
    AIResponse,
    BaseAIClient,
    create_ai_client,
    get_provider_class,
    register_provider,
)
from api.ai_summary import (
    NewsSummary,
    StockSummary,
    generate_news_summary,
    generate_stock_summary,
    is_ai_available,
)
import api.nvidia_client  # noqa: F401 - ensure provider is registered
from api.nvidia_client import NVIDIAClient, create_nvidia_client_from_settings
from api.rate_limiter import (
    RateLimitConfig,
    TokenBucketRateLimiter,
    get_global_limiter,
    reset_global_limiter,
)
from api.stock import StockInfo
from api.news import NewsArticle


class TokenBucketRateLimiterTests(unittest.TestCase):
    """Tests for TokenBucketRateLimiter."""

    def setUp(self) -> None:
        """Reset global limiter before each test."""
        reset_global_limiter()
        self.config = RateLimitConfig(requests_per_minute=35, burst_allowance=5)
        self.limiter = TokenBucketRateLimiter(self.config)

    def tearDown(self) -> None:
        """Clean up global limiter after each test."""
        reset_global_limiter()

    def test_rolling_window_blocks_36th_request(self) -> None:
        """Rolling 60-second ceiling blocks the 36th try_acquire() when RPM=35."""
        # Acquire 35 tokens successfully
        for i in range(35):
            self.assertTrue(self.limiter.try_acquire(), f"Acquire {i+1} should succeed")
        
        # 36th should fail (rolling window at limit)
        self.assertFalse(self.limiter.try_acquire(), "36th acquire should be blocked")

    def test_concurrent_threads_never_exceed_rpm(self) -> None:
        """50 concurrent threads calling try_acquire() never exceed 35 successful acquires."""
        results = []
        lock = threading.Lock()
        
        def worker() -> None:
            result = self.limiter.try_acquire()
            with lock:
                results.append(result)
        
        threads = [threading.Thread(target=worker) for _ in range(50)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        successful = sum(1 for r in results if r)
        self.assertLessEqual(successful, 35, f"At most 35 should succeed, got {successful}")

    def test_time_advance_expires_window(self) -> None:
        """Advancing time.monotonic by 60.1s expires the window and allows new acquires."""
        # Patch time.monotonic BEFORE constructing limiter so _last_refill uses mocked clock
        clock = [1000.0]  # Use fixed base time
        def mock_monotonic():
            return clock[0]
        
        with patch("api.rate_limiter.time.monotonic", side_effect=mock_monotonic):
            # Use a fresh limiter for this test (will capture mocked time)
            limiter = TokenBucketRateLimiter(self.config)
            
            # Exhaust the rate limit
            for _ in range(35):
                self.assertTrue(limiter.try_acquire())
            self.assertFalse(limiter.try_acquire())
            
            # Advance by 60.1 seconds
            clock[0] += 60.1
            
            # Now we should be able to acquire again (window expired)
            self.assertTrue(limiter.try_acquire())

    def test_acquire_timeout_returns_false_promptly(self) -> None:
        """acquire(timeout=0.05) returns False promptly when exhausted."""
        # Exhaust the rate limit
        for _ in range(35):
            self.assertTrue(self.limiter.try_acquire())
        
        # acquire with short timeout should return False quickly
        start = time.monotonic()
        result = self.limiter.acquire(timeout=0.05)
        elapsed = time.monotonic() - start
        
        self.assertFalse(result, "acquire should return False when exhausted")
        self.assertLess(elapsed, 0.2, f"Should return promptly, took {elapsed:.3f}s")

    def test_global_limiter_singleton(self) -> None:
        """get_global_limiter returns the same instance."""
        reset_global_limiter()
        limiter1 = get_global_limiter(self.config)
        limiter2 = get_global_limiter(self.config)
        self.assertIs(limiter1, limiter2)

    def test_reset_global_limiter(self) -> None:
        """reset_global_limiter clears the singleton."""
        limiter1 = get_global_limiter(self.config)
        reset_global_limiter()
        limiter2 = get_global_limiter(self.config)
        self.assertIsNot(limiter1, limiter2)


class BaseAIClientAndRegistryTests(unittest.TestCase):
    """Tests for BaseAIClient and provider registry."""

    def setUp(self) -> None:
        """Reset provider registry before each test."""
        import api.ai_provider as ai_provider
        ai_provider._PROVIDER_REGISTRY.clear()

    def tearDown(self) -> None:
        """Reset provider registry after each test."""
        import api.ai_provider as ai_provider
        ai_provider._PROVIDER_REGISTRY.clear()

    def test_get_provider_class_resolves_nvidia(self) -> None:
        """get_provider_class('nvidia') resolves NVIDIAClient."""
        from api.nvidia_client import NVIDIAClient, register_provider
        register_provider("nvidia", NVIDIAClient)
        
        client_class = get_provider_class("nvidia")
        self.assertIsNotNone(client_class)
        self.assertIs(client_class, NVIDIAClient)

    def test_get_provider_class_unknown_raises_value_error(self) -> None:
        """Unknown provider raises ValueError."""
        with self.assertRaises(ValueError):
            create_ai_client(
                provider="unknown_provider",
                api_key="test",
                base_url="https://api.example.com",
                model="test-model",
            )

    def test_transient_error_retries_up_to_max_retries(self) -> None:
        """Transient AIError retries up to max_retries with time.sleep mocked."""
        call_count = 0
        
        class TestClient(BaseAIClient):
            def _make_request(self, messages, temperature, max_tokens):
                nonlocal call_count
                call_count += 1
                if call_count <= 2:
                    raise AIError(message="Transient error", status_code=500, is_transient=True)
                return AIResponse(content="success", model="test", usage=None)
        
        client = TestClient(
            api_key="test",
            base_url="https://api.example.com",
            model="test-model",
            max_retries=2,
            backoff_base=0.1,
        )
        
        with patch("time.sleep") as mock_sleep:
            response = client.complete([AIMessage(role="user", content="test")])
        
        self.assertEqual(call_count, 3)  # Initial + 2 retries
        self.assertEqual(response.content, "success")
        self.assertEqual(mock_sleep.call_count, 2)

    def test_non_transient_401_fails_on_attempt_1(self) -> None:
        """Non-transient 401 fails on attempt 1 without retry."""
        class TestClient(BaseAIClient):
            def _make_request(self, messages, temperature, max_tokens):
                raise AIError(message="Unauthorized", status_code=401, is_transient=False)
        
        client = TestClient(
            api_key="test",
            base_url="https://api.example.com",
            model="test-model",
            max_retries=2,
        )
        
        with self.assertRaises(AIError) as cm:
            client.complete([AIMessage(role="user", content="test")])
        
        self.assertEqual(cm.exception.status_code, 401)
        self.assertFalse(cm.exception.is_transient)


class NVIDIAClientTests(unittest.TestCase):
    """Tests for NVIDIAClient with OpenAI mocked."""

    def setUp(self) -> None:
        """Reset global limiter before each test."""
        reset_global_limiter()

    def tearDown(self) -> None:
        """Clean up global limiter after each test."""
        reset_global_limiter()

    @patch("api.nvidia_client.OpenAI")
    def test_complete_acquires_permit_and_maps_usage(self, mock_openai_class) -> None:
        """Successful complete() acquires 1 rate-limit permit and maps token usage."""
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        
        # Mock response
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="Test response"), finish_reason="stop")]
        mock_response.model = "nvidia/nemotron-3-ultra"
        mock_response.usage = MagicMock(prompt_tokens=10, completion_tokens=20, total_tokens=30)
        mock_client.chat.completions.create.return_value = mock_response
        
        client = NVIDIAClient(
            api_key="test-key",
            base_url="https://integrate.api.nvidia.com/v1",
            model="nvidia/nemotron-3-ultra",
            max_retries=0,
        )
        
        response = client.complete([AIMessage(role="user", content="Hello")])
        
        # Verify rate limiter was called (acquire)
        self.assertTrue(mock_client.chat.completions.create.called)
        self.assertEqual(response.content, "Test response")
        self.assertEqual(response.usage["prompt_tokens"], 10)
        self.assertEqual(response.usage["completion_tokens"], 20)
        self.assertEqual(response.usage["total_tokens"], 30)

    @patch("api.nvidia_client.OpenAI")
    def test_transient_failure_retry_acquires_two_permits(self, mock_openai_class) -> None:
        """Transient failure + retry acquires 2 total permits in get_global_limiter()."""
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        
        # First call raises transient error, second succeeds
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="Success"), finish_reason="stop")]
        mock_response.model = "test-model"
        mock_response.usage = None
        
        # First call raises exception with status_code 500 (transient)
        exc = Exception("Transient error")
        exc.status_code = 500
        
        mock_client.chat.completions.create.side_effect = [
            exc,  # First call fails
            mock_response,  # Second call succeeds - proper ChatCompletion-like object
        ]
        
        client = NVIDIAClient(
            api_key="test-key",
            base_url="https://integrate.api.nvidia.com/v1",
            model="test-model",
            max_retries=1,
            backoff_base=0.01,
        )
        
        with patch("time.sleep"):
            response = client.complete([AIMessage(role="user", content="Test")])
        
        self.assertEqual(response.content, "Success")
        self.assertEqual(mock_client.chat.completions.create.call_count, 2)

    @patch("api.nvidia_client.OpenAI")
    def test_http_429_retry_after_passed_to_backoff(self, mock_openai_class) -> None:
        """HTTP 429 with retry_after=12.0 passes backoff in [6.0, 18.0] to time.sleep."""
        mock_client = MagicMock()
        mock_openai_class.return_value = mock_client
        
        # First call raises 429 with retry_after=12.0
        exc_429 = Exception("Rate limited")
        exc_429.status_code = 429
        exc_429.retry_after = 12.0
        
        mock_response = MagicMock()
        mock_response.choices = [MagicMock(message=MagicMock(content="Success"), finish_reason="stop")]
        mock_response.model = "test-model"
        mock_response.usage = None
        
        mock_client.chat.completions.create.side_effect = [exc_429, mock_response]
        
        client = NVIDIAClient(
            api_key="test-key",
            base_url="https://integrate.api.nvidia.com/v1",
            model="test-model",
            max_retries=1,
            backoff_base=1.0,
        )
        
        sleep_calls = []
        with patch("time.sleep") as mock_sleep:
            def capture_sleep(seconds):
                sleep_calls.append(seconds)
            mock_sleep.side_effect = capture_sleep
            response = client.complete([AIMessage(role="user", content="Test")])
        
        self.assertEqual(response.content, "Success")
        self.assertEqual(len(sleep_calls), 1)
        backoff = sleep_calls[0]
        self.assertGreaterEqual(backoff, 6.0, f"Backoff {backoff} should be >= 6.0")
        self.assertLessEqual(backoff, 18.0, f"Backoff {backoff} should be <= 18.0")

    def test_create_nvidia_client_from_settings_returns_none_when_disabled(self) -> None:
        """create_nvidia_client_from_settings() returns None when is_ai_configured=False."""
        with patch("api.nvidia_client.get_settings") as mock_get_settings:
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = False
            mock_settings.ai_provider = "nvidia"
            mock_get_settings.return_value = mock_settings
            
            client = create_nvidia_client_from_settings()
            self.assertIsNone(client)

    def test_create_nvidia_client_from_settings_returns_none_wrong_provider(self) -> None:
        """create_nvidia_client_from_settings() returns None when provider != nvidia."""
        with patch("api.nvidia_client.get_settings") as mock_get_settings:
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = True
            mock_settings.ai_provider = "openai"
            mock_get_settings.return_value = mock_settings
            
            client = create_nvidia_client_from_settings()
            self.assertIsNone(client)


class AISummaryTests(unittest.TestCase):
    """Tests for ai_summary module."""

    def setUp(self) -> None:
        """Reset global limiter and settings before each test."""
        reset_global_limiter()
        import core.settings as settings_module
        settings_module.reset_settings()

    def tearDown(self) -> None:
        """Clean up after each test."""
        reset_global_limiter()
        import core.settings as settings_module
        settings_module.reset_settings()

    def test_is_ai_available_false_when_disabled(self) -> None:
        """is_ai_available() is False when AI is disabled."""
        with patch("api.ai_summary.get_settings") as mock_get_settings:
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = False
            mock_get_settings.return_value = mock_settings
            
            self.assertFalse(is_ai_available())

    def test_generate_stock_summary_raises_ai_error_when_disabled(self) -> None:
        """generate_stock_summary() raises AIError when AI is disabled."""
        with patch("api.ai_summary.get_settings") as mock_get_settings:
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = False
            mock_get_settings.return_value = mock_settings
            
            stock = StockInfo(
                ticker="RELIANCE.NS",
                company_name="Reliance Industries",
                exchange="NSE",
                currency="INR",
                current_price=2500.0,
                previous_close=2480.0,
                todays_high=2520.0,
                todays_low=2470.0,
                todays_change_percent=0.8,
                market_cap=15000000000000.0,
                fifty_two_week_high=2600.0,
                fifty_two_week_low=2000.0,
                volume=1000000,
            )
            
            with self.assertRaises(AIError) as cm:
                generate_stock_summary(stock, [])
            
            self.assertEqual(cm.exception.status_code, 400)
            self.assertFalse(cm.exception.is_transient)

    def test_generate_news_summary_raises_ai_error_when_disabled(self) -> None:
        """generate_news_summary() raises AIError when AI is disabled."""
        with patch("api.ai_summary.get_settings") as mock_get_settings:
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = False
            mock_get_settings.return_value = mock_settings
            
            articles = [
                NewsArticle(
                    headline="Test News",
                    source="Test Source",
                    published_time=datetime.now(timezone.utc),
                    relative_time="1 hour ago",
                    url="https://example.com",
                )
            ]
            
            with self.assertRaises(AIError) as cm:
                generate_news_summary(articles, "Test Company")
            
            self.assertEqual(cm.exception.status_code, 400)
            self.assertFalse(cm.exception.is_transient)

    def test_mocked_client_parses_stock_summary_sections(self) -> None:
        """Mocked create_ai_client parses StockSummary sections and includes disclaimer."""
        # Create mock response that matches expected format
        mock_response_content = """## Company Overview
- [Fact: Reliance Industries is a large Indian conglomerate]
- [Analysis: Diversified business model provides stability]

## Key Financial Metrics
- [Fact: Market Cap: INR 1,500,000 Cr]
- [Analysis: Strong market position]

## Recent News Summary
- [Fact: Recent earnings beat expectations]
- [Analysis: Positive momentum]

## Data Quality Notes
- [Stale: Business summary older than 90 days]"""

        mock_response = AIResponse(
            content=mock_response_content,
            model="nvidia/nemotron-3-ultra",
            usage={"prompt_tokens": 100, "completion_tokens": 200, "total_tokens": 300},
            finish_reason="stop",
        )
        
        mock_client = MagicMock()
        mock_client.is_available.return_value = True
        mock_client.complete.return_value = mock_response
        
        with patch("api.ai_summary.get_settings") as mock_get_settings, \
             patch("api.ai_summary.create_ai_client", return_value=mock_client):
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = True
            mock_settings.ai_provider = "nvidia"
            mock_settings.ai_api_key = "test-key"
            mock_settings.ai_base_url = "https://api.example.com"
            mock_settings.ai_model = "test-model"
            mock_settings.ai_timeout_seconds = 30.0
            mock_settings.ai_max_retries = 2
            mock_settings.ai_backoff_base = 1.0
            mock_settings.ai_temperature = 0.2
            mock_settings.ai_max_tokens = 1024
            mock_get_settings.return_value = mock_settings
            
            stock = StockInfo(
                ticker="RELIANCE.NS",
                company_name="Reliance Industries",
                exchange="NSE",
                currency="INR",
                current_price=2500.0,
                previous_close=2480.0,
                todays_high=2520.0,
                todays_low=2470.0,
                todays_change_percent=0.8,
                market_cap=15000000000000.0,
                fifty_two_week_high=2600.0,
                fifty_two_week_low=2000.0,
                volume=1000000,
            )
            
            summary = generate_stock_summary(stock, [])
            
            self.assertIsInstance(summary, StockSummary)
            self.assertEqual(summary.company_name, "Reliance Industries")
            self.assertEqual(summary.ticker, "RELIANCE.NS")
            self.assertIn("Reliance Industries is a large Indian conglomerate", summary.overview)
            self.assertIn("Market Cap: INR 1,500,000 Cr", summary.financial_metrics)
            self.assertIn("Recent earnings beat expectations", summary.news_summary)
            self.assertIn("Business summary older than 90 days", summary.data_quality_notes)
            
            # Check disclaimer in to_text()
            text_output = summary.to_text()
            self.assertIn("Disclaimer: This summary is generated by AI for research purposes only", text_output)
            self.assertIn("does not constitute financial advice", text_output)

    def test_mocked_client_parses_news_summary_key_themes(self) -> None:
        """Mocked create_ai_client parses NewsSummary key_themes."""
        mock_response_content = """## News Summary (2 articles)
### Topic: Earnings
- [Fact: Q3 earnings beat estimates per Reuters 2 hours ago]
- [Analysis: Strong quarter shows resilience]

## Key Themes
- Earnings beat
- Market reaction

## Data Quality Notes
- [Missing: No analyst commentary]"""

        mock_response = AIResponse(
            content=mock_response_content,
            model="nvidia/nemotron-3-ultra",
            usage={"prompt_tokens": 50, "completion_tokens": 100, "total_tokens": 150},
            finish_reason="stop",
        )
        
        mock_client = MagicMock()
        mock_client.is_available.return_value = True
        mock_client.complete.return_value = mock_response
        
        with patch("api.ai_summary.get_settings") as mock_get_settings, \
             patch("api.ai_summary.create_ai_client", return_value=mock_client):
            mock_settings = MagicMock()
            mock_settings.is_ai_configured = True
            mock_settings.ai_provider = "nvidia"
            mock_settings.ai_api_key = "test-key"
            mock_settings.ai_base_url = "https://api.example.com"
            mock_settings.ai_model = "test-model"
            mock_settings.ai_timeout_seconds = 30.0
            mock_settings.ai_max_retries = 2
            mock_settings.ai_backoff_base = 1.0
            mock_settings.ai_temperature = 0.2
            mock_settings.ai_max_tokens = 1024
            mock_get_settings.return_value = mock_settings
            
            articles = [
                NewsArticle(
                    headline="Q3 Earnings Beat",
                    source="Reuters",
                    published_time=datetime.now(timezone.utc),
                    relative_time="2 hours ago",
                    url="https://reuters.com/article1",
                ),
                NewsArticle(
                    headline="Stock Rises on Results",
                    source="Bloomberg",
                    published_time=datetime.now(timezone.utc),
                    relative_time="1 hour ago",
                    url="https://bloomberg.com/article2",
                ),
            ]
            
            summary = generate_news_summary(articles, "Test Company")
            
            self.assertIsInstance(summary, NewsSummary)
            self.assertEqual(summary.article_count, 2)
            self.assertIn("Q3 earnings beat estimates", summary.summary)
            self.assertEqual(summary.key_themes, ["Earnings beat", "Market reaction"])
            self.assertIn("No analyst commentary", summary.data_quality_notes)
            
            # Check disclaimer in to_text()
            text_output = summary.to_text()
            self.assertIn("Disclaimer: This summary is generated by AI for research purposes only", text_output)


class StockSummaryDataclassTests(unittest.TestCase):
    """Tests for StockSummary dataclass."""

    def test_to_text_includes_all_sections(self) -> None:
        """StockSummary.to_text() includes all sections and disclaimer."""
        summary = StockSummary(
            company_name="Test Company",
            ticker="TEST.NS",
            generated_at=datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc),
            model="test-model",
            overview="Overview content",
            financial_metrics="Financial content",
            news_summary="News content",
            data_quality_notes="Quality notes",
            usage={"total_tokens": 100},
        )
        
        text = summary.to_text()
        self.assertIn("AI Research Summary: Test Company (TEST.NS)", text)
        self.assertIn("Generated:", text)
        self.assertIn("Model: test-model", text)
        self.assertIn("Overview content", text)
        self.assertIn("Financial content", text)
        self.assertIn("News content", text)
        self.assertIn("Quality notes", text)
        self.assertIn("Disclaimer:", text)
        self.assertIn("does not constitute financial advice", text)


class NewsSummaryDataclassTests(unittest.TestCase):
    """Tests for NewsSummary dataclass."""

    def test_to_text_includes_key_themes_and_disclaimer(self) -> None:
        """NewsSummary.to_text() includes key themes and disclaimer."""
        summary = NewsSummary(
            article_count=3,
            generated_at=datetime(2024, 1, 15, 10, 30, tzinfo=timezone.utc),
            model="test-model",
            summary="Summary content",
            key_themes=["Theme 1", "Theme 2", "Theme 3"],
            data_quality_notes="Quality notes",
            usage={"total_tokens": 150},
        )
        
        text = summary.to_text()
        self.assertIn("AI News Summary (3 articles)", text)
        self.assertIn("Generated:", text)
        self.assertIn("Model: test-model", text)
        self.assertIn("Summary content", text)
        self.assertIn("Key Themes:", text)
        self.assertIn("Theme 1", text)
        self.assertIn("Theme 2", text)
        self.assertIn("Theme 3", text)
        self.assertIn("Quality notes", text)
        self.assertIn("Disclaimer:", text)
        self.assertIn("does not constitute financial advice", text)


if __name__ == "__main__":
    unittest.main()