"""Export smoke tests.

Verifies the existing :func:`main.handle_export` counter behavior using a
minimal mocked :class:`StockInfo`/news payload. The actual Excel writer is
mocked so no filesystem artifacts are created during tests and behavior is
deterministic. Export logic itself is not modified.
"""

from __future__ import annotations

import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

from api.news import NewsArticle
from api.stock import StockInfo
from main import SessionState, handle_export


def _minimal_stock() -> StockInfo:
    """Return the smallest valid StockInfo for export plumbing."""
    return StockInfo(
        company_name="Test Company",
        ticker="TEST",
        current_price=100.0,
        previous_close=99.0,
        todays_high=101.0,
        todays_low=98.0,
        todays_change_percent=1.0,
        market_cap=1_000_000_000.0,
        fifty_two_week_high=110.0,
        fifty_two_week_low=90.0,
        volume=10_000,
        currency="INR",
        exchange="NSE",
    )


def _minimal_news() -> list[NewsArticle]:
    return [
        NewsArticle(
            relative_time="1 hour ago",
            published_time="01 Jan 2026 | 10:00 AM",
            source="Test Source",
            headline="Test headline",
            url="https://example.invalid/test",
        )
    ]


def _state_with_stock() -> SessionState:
    return SessionState(
        session_start=datetime(2026, 1, 1),
        previous_stock=_minimal_stock(),
        previous_news=_minimal_news(),
    )


class ExportCounterTests(unittest.TestCase):
    """The export counter must increment only on a successful export."""

    def test_successful_export_increments_counter_and_returns_true(self) -> None:
        state = _state_with_stock()
        self.assertEqual(state.export_count, 0)
        with mock.patch(
            "main.export_result_to_excel", return_value=Path("/tmp/fake.xlsx")
        ):
            result = handle_export(state)
        self.assertTrue(result)
        self.assertEqual(state.export_count, 1)

    def test_failed_export_does_not_increment_counter(self) -> None:
        state = _state_with_stock()
        self.assertEqual(state.export_count, 0)
        with mock.patch(
            "main.export_result_to_excel", side_effect=RuntimeError("disk full")
        ):
            result = handle_export(state)
        self.assertFalse(result)
        self.assertEqual(state.export_count, 0)

    def test_no_previous_stock_returns_false_without_increment(self) -> None:
        state = SessionState(session_start=datetime(2026, 1, 1))
        self.assertIsNone(state.previous_stock)
        with mock.patch(
            "main.export_result_to_excel", return_value=Path("/tmp/fake.xlsx")
        ) as writer:
            result = handle_export(state)
        self.assertFalse(result)
        self.assertEqual(state.export_count, 0)
        writer.assert_not_called()


if __name__ == "__main__":
    unittest.main()
