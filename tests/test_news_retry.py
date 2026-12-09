"""NewsAPI retry/timeout hardening tests.

Uses mocked ``requests.get`` and ``time.sleep`` so the suite is fully
deterministic and offline. Covers the v0.3 hardening behavior:
successful request, transient-then-success retries (timeout, 5xx, 429),
permanent client errors (400/401/403) that must NOT retry, retries
exhausted, and the pre-existing missing-key fast-fail path.
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import requests

import api.news as news
from api.news import NewsError, fetch_stock_news


def _ok_response(articles: list[dict]) -> requests.Response:
    """Build a fake 200 OK NewsAPI response."""
    resp = requests.Response()
    resp.status_code = 200
    resp._content = json.dumps({"status": "ok", "articles": articles}).encode()
    return resp


def _error_response(status: int, message: str = "failure") -> requests.Response:
    """Build a fake non-200 NewsAPI response."""
    resp = requests.Response()
    resp.status_code = status
    resp._content = json.dumps({"status": "error", "message": message}).encode()
    return resp


class NewsRetryTests(unittest.TestCase):
    """Exercises the retry/timeout behavior added in v0.3 hardening."""

    def setUp(self) -> None:
        # A non-empty key so the missing-key guard never short-circuits, and
        # time.sleep is a no-op so tests run fast.
        self._key_patch = mock.patch("api.news.NEWS_API_KEY", "test-key")
        self._key_patch.start()
        self.addCleanup(self._key_patch.stop)

        self._sleep_patch = mock.patch.object(news.time, "sleep", return_value=None)
        self._sleep_patch.start()
        self.addCleanup(self._sleep_patch.stop)

        # Clear cache before each test for isolation
        from core.cache import clear_cache
        clear_cache()

    def _patch_get(self, side_effect=None, return_value=None) -> mock._patch:
        if return_value is not None:
            return mock.patch.object(news.requests, "get", return_value=return_value)
        return mock.patch.object(news.requests, "get", side_effect=side_effect)

    def test_successful_request_returns_articles(self) -> None:
        ok = _ok_response([{
            "title": "Reliance Q1", "url": "https://x",
            "source": {"name": "Reuters"},
            "publishedAt": "2026-07-15T10:00:00Z",
        }])
        with self._patch_get(return_value=ok):
            articles = fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(len(articles), 1)
        self.assertEqual(articles[0].headline, "Reliance Q1")

    def test_timeout_then_successful_retry(self) -> None:
        ok = _ok_response([{
            "title": "Story", "url": "https://x",
            "source": {"name": "S"}, "publishedAt": "2026-07-15T10:00:00Z",
        }])
        with self._patch_get(side_effect=[requests.Timeout("boom"), ok]):
            articles = fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(len(articles), 1)

    def test_5xx_then_successful_retry(self) -> None:
        ok = _ok_response([{
            "title": "Story", "url": "https://x",
            "source": {"name": "S"}, "publishedAt": "2026-07-15T10:00:00Z",
        }])
        with self._patch_get(side_effect=[_error_response(503, "down"), ok]):
            articles = fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(len(articles), 1)

    def test_429_then_successful_retry(self) -> None:
        ok = _ok_response([{
            "title": "Story", "url": "https://x",
            "source": {"name": "S"}, "publishedAt": "2026-07-15T10:00:00Z",
        }])
        with self._patch_get(side_effect=[_error_response(429, "slow down"), ok]):
            articles = fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(len(articles), 1)

    def test_400_does_not_retry(self) -> None:
        with self._patch_get(return_value=_error_response(400, "bad request")) as get:
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(get.call_count, 1)

    def test_401_does_not_retry(self) -> None:
        with self._patch_get(return_value=_error_response(401, "unauthorized")) as get:
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(get.call_count, 1)

    def test_403_does_not_retry(self) -> None:
        with self._patch_get(return_value=_error_response(403, "forbidden")) as get:
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(get.call_count, 1)

    def test_retries_exhausted_on_persistent_5xx(self) -> None:
        # 3 total attempts (1 + NEWS_API_MAX_RETRIES=2), all 503.
        with self._patch_get(return_value=_error_response(503, "down")) as get:
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(get.call_count, news.NEWS_API_MAX_RETRIES + 1)

    def test_retries_exhausted_on_persistent_timeouts(self) -> None:
        with self._patch_get(side_effect=requests.Timeout("boom")) as get:
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)
        self.assertEqual(get.call_count, news.NEWS_API_MAX_RETRIES + 1)

    def test_exponential_backoff_increases(self) -> None:
        # Verify backoff grows (sleep called with 1s then 2s for base exponent).
        ok = _ok_response([{
            "title": "S", "url": "https://x",
            "source": {"name": "S"}, "publishedAt": "2026-07-15T10:00:00Z",
        }])
        with self._patch_get(side_effect=[_error_response(503), _error_response(503), ok]):
            with mock.patch.object(news.time, "sleep") as sleep:
                fetch_stock_news("Reliance", article_count=5)
        waits = [call.args[0] for call in sleep.call_args_list]
        self.assertEqual(waits, [news.NEWS_API_BACKOFF_BASE, news.NEWS_API_BACKOFF_BASE * 2])

    def test_missing_key_fails_immediately_without_get(self) -> None:
        # Override the setUp key patch: empty key must short-circuit.
        with mock.patch("api.news.NEWS_API_KEY", ""):
            with mock.patch.object(news.requests, "get") as get:
                with self.assertRaises(NewsError):
                    fetch_stock_news("Reliance", article_count=5)
        get.assert_not_called()


if __name__ == "__main__":
    unittest.main()
