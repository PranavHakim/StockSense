"""NewsAPI configuration tests.

Verifies the existing NewsAPI behavior without making any network call
and without placing any real API key in tests. The production code raises
:class:`NewsError` when ``NEWS_API_KEY`` is empty/missing before reaching
the network, so the missing-key path is fully deterministic and offline.
"""

from __future__ import annotations

import unittest
from unittest import mock

from api.news import NewsError, fetch_stock_news


class NewsConfigTests(unittest.TestCase):
    """Exercises the existing missing-key NewsAPI behavior."""

    def test_missing_key_raises_news_error_before_network(self) -> None:
        # Patch the imported reference in api.news so the key looks empty.
        with mock.patch("api.news.NEWS_API_KEY", ""):
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)

    def test_whitespace_only_key_raises_news_error(self) -> None:
        with mock.patch("api.news.NEWS_API_KEY", "   "):
            with self.assertRaises(NewsError):
                fetch_stock_news("Reliance", article_count=5)

    def test_error_message_mentions_env(self) -> None:
        with mock.patch("api.news.NEWS_API_KEY", ""):
            try:
                fetch_stock_news("Reliance", article_count=5)
            except NewsError as exc:
                self.assertIn("NEWS_API_KEY", str(exc))
            else:
                self.fail("expected NewsError for missing key")


if __name__ == "__main__":
    unittest.main()
