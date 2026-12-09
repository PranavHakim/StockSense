"""v0.3 stock-feature smoke tests with mocked yfinance.

Covers the shareholding-pattern, quarterly-results, dividend-history and
historical-prices fetchers in :mod:`api.stock` using the local
:mod:`tests.helpers` fakes. No live network call is made, and missing
data is verified to degrade gracefully.
"""

from __future__ import annotations

import json
import unittest
from unittest import mock

import pandas as pd

import api.stock as stock
from api.stock import (
    DividendHistory,
    HistoricalPrices,
    QuarterlyResults,
    QuarterlyResult,
    ShareholdingPattern,
)
from tests.helpers import (
    FakeTicker,
    make_dividends,
    make_history,
    make_major_holders,
    make_quarterly_income_stmt,
)


class ShareholdingPatternTests(unittest.TestCase):
    """Exercises fetch_shareholding_pattern with mocked yfinance."""

    def setUp(self) -> None:
        # Disable disk caching so unit tests don't pollute the live cache/ directory
        self._cache_patcher = mock.patch.object(stock, "CACHE_ENABLED", False)
        self._cache_patcher.start()
        self.addCleanup(self._cache_patcher.stop)

    def _patch_ticker(self, ticker: FakeTicker) -> mock._patch:
        return mock.patch.object(stock.yf, "Ticker", return_value=ticker)

    def test_populates_from_major_holders(self) -> None:
        ticker = FakeTicker(
            info={"currency": "INR", "floatShares": 1000.0, "sharesOutstanding": 2000.0},
            major_holders=make_major_holders(
                insiders=0.20, institutions=0.30,
                institutions_float=0.25, institutions_count=42,
            ),
        )
        with self._patch_ticker(ticker):
            pattern = stock.fetch_shareholding_pattern("RELIANCE.NS")
        self.assertIsInstance(pattern, ShareholdingPattern)
        self.assertAlmostEqual(pattern.promoters_percent, 20.0)
        self.assertAlmostEqual(pattern.institutional_percent, 30.0)
        self.assertAlmostEqual(pattern.institutional_float_percent, 25.0)
        self.assertEqual(pattern.institutions_count, 42)
        self.assertEqual(pattern.float_shares, 1000)
        self.assertEqual(pattern.shares_outstanding, 2000)

    def test_empty_ticker_is_safe(self) -> None:
        ticker = FakeTicker(info={}, major_holders=pd.DataFrame())
        with self._patch_ticker(ticker):
            pattern = stock.fetch_shareholding_pattern("ZZZZZZ.NS")
        self.assertIsInstance(pattern, ShareholdingPattern)
        self.assertIsNone(pattern.promoters_percent)


class QuarterlyResultsTests(unittest.TestCase):
    """Exercises fetch_quarterly_results with mocked yfinance."""

    def setUp(self) -> None:
        # Disable disk caching so unit tests don't pollute the live cache/ directory
        self._cache_patcher = mock.patch.object(stock, "CACHE_ENABLED", False)
        self._cache_patcher.start()
        self.addCleanup(self._cache_patcher.stop)

    def test_populates_quarters_from_income_stmt(self) -> None:
        stmt = make_quarterly_income_stmt([
            ("2026-06-30", {
                "Total Revenue": 3.09e12, "Operating Income": 3.24e11,
                "Net Income": 2.09e11, "EBITDA": 3.89e11,
                "Diluted EPS": 15.48, "Basic EPS": 15.48,
            }),
            ("2026-03-31", {
                "Total Revenue": 2.94e12, "Net Income": 1.697e11,
            }),
        ])
        ticker = FakeTicker(info={"currency": "INR"}, quarterly_income_stmt=stmt)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            results = stock.fetch_quarterly_results("RELIANCE.NS")
        self.assertIsInstance(results, QuarterlyResults)
        self.assertEqual(len(results.quarters), 2)
        self.assertEqual(results.quarters[0].period_end, "2026-06-30")
        self.assertAlmostEqual(results.quarters[0].total_revenue, 3.09e12)
        self.assertAlmostEqual(results.quarters[0].diluted_eps, 15.48)
        # Second quarter has missing EBITDA -> stays None (never fabricated).
        self.assertIsNone(results.quarters[1].ebitda)
        self.assertIsNone(results.quarters[1].basic_eps)

    def test_empty_income_stmt_is_safe(self) -> None:
        ticker = FakeTicker(quarterly_income_stmt=pd.DataFrame())
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            results = stock.fetch_quarterly_results("ZZZZZZ.NS")
        self.assertIsInstance(results, QuarterlyResults)
        self.assertEqual(results.quarters, [])

    def test_from_dict_round_trips_through_json(self) -> None:
        """Verify QuarterlyResults.from_dict(to_dict()) survives json serialization."""
        original = QuarterlyResults(
            currency="INR",
            quarters=[
                QuarterlyResult(
                    period_end="2026-06-30",
                    total_revenue=3.09e12,
                    operating_income=3.24e11,
                    net_income=2.09e11,
                    ebitda=3.89e11,
                    diluted_eps=15.48,
                    basic_eps=15.48,
                ),
                QuarterlyResult(
                    period_end="2026-03-31",
                    total_revenue=2.94e12,
                    net_income=1.697e11,
                ),
            ],
        )
        # Serialize to dict -> JSON -> dict -> from_dict
        json_str = json.dumps(original.to_dict())
        loaded = json.loads(json_str)
        restored = QuarterlyResults.from_dict(loaded)

        self.assertEqual(restored.currency, original.currency)
        self.assertEqual(len(restored.quarters), len(original.quarters))
        for orig_q, rest_q in zip(original.quarters, restored.quarters):
            self.assertEqual(rest_q.period_end, orig_q.period_end)
            self.assertEqual(rest_q.total_revenue, orig_q.total_revenue)
            self.assertEqual(rest_q.operating_income, orig_q.operating_income)
            self.assertEqual(rest_q.net_income, orig_q.net_income)
            self.assertEqual(rest_q.ebitda, orig_q.ebitda)
            self.assertEqual(rest_q.diluted_eps, orig_q.diluted_eps)
            self.assertEqual(rest_q.basic_eps, orig_q.basic_eps)


class DividendHistoryTests(unittest.TestCase):
    """Exercises fetch_dividend_history with mocked yfinance."""

    def setUp(self) -> None:
        # Disable disk caching so unit tests don't pollute the live cache/ directory
        self._cache_patcher = mock.patch.object(stock, "CACHE_ENABLED", False)
        self._cache_patcher.start()
        self.addCleanup(self._cache_patcher.stop)

    def test_populates_payments_from_series(self) -> None:
        dividends = make_dividends([
            ("2026-01-15", 12.0),
            ("2026-04-15", 15.0),
            ("2026-07-15", 20.0),
        ])
        ticker = FakeTicker(info={"currency": "INR"}, dividends=dividends)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            history = stock.fetch_dividend_history("TCS.NS")
        self.assertIsInstance(history, DividendHistory)
        self.assertEqual(len(history.payments), 3)
        # Series is oldest first; fetch reverses to most-recent first.
        self.assertEqual(history.payments[0].date, "2026-07-15")
        self.assertAlmostEqual(history.payments[0].amount, 20.0)

    def test_no_dividends_is_safe(self) -> None:
        ticker = FakeTicker(info={}, dividends=pd.Series(dtype=float))
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            history = stock.fetch_dividend_history("ZZZZZZ.NS")
        self.assertIsInstance(history, DividendHistory)
        self.assertEqual(history.payments, [])

    def test_none_dividends_is_safe(self) -> None:
        # yfinance can return None (delisted); must not crash.
        ticker = FakeTicker(info={}, dividends=None)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            history = stock.fetch_dividend_history("ZZZZZZ.NS")
        self.assertEqual(history.payments, [])


class HistoricalPricesTests(unittest.TestCase):
    """Exercises fetch_historical_prices with mocked yfinance."""

    def setUp(self) -> None:
        # Disable disk caching so unit tests don't pollute the live cache/ directory
        self._cache_patcher = mock.patch.object(stock, "CACHE_ENABLED", False)
        self._cache_patcher.start()
        self.addCleanup(self._cache_patcher.stop)

    def test_populates_closes_from_history(self) -> None:
        history_df = make_history([
            ("2026-01-02", 100.0),
            ("2026-01-03", 102.0),
            ("2026-01-06", 104.0),
        ])
        ticker = FakeTicker(info={"currency": "INR"}, history_df=history_df)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            prices = stock.fetch_historical_prices("TCS.NS", "1mo")
        self.assertIsInstance(prices, HistoricalPrices)
        self.assertEqual(prices.period, "1mo")
        self.assertEqual(len(prices.prices), 3)
        self.assertEqual(prices.prices[-1].date, "2026-01-06")
        self.assertAlmostEqual(prices.prices[-1].close, 104.0)

    def test_empty_history_is_safe(self) -> None:
        ticker = FakeTicker(info={}, history_df=pd.DataFrame())
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            prices = stock.fetch_historical_prices("ZZZZZZ.NS", "1y")
        self.assertIsInstance(prices, HistoricalPrices)
        self.assertEqual(prices.prices, [])

    def test_none_history_is_safe(self) -> None:
        ticker = FakeTicker(info={}, history_df=None)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            prices = stock.fetch_historical_prices("ZZZZZZ.NS", "1y")
        self.assertEqual(prices.prices, [])

    def test_unsupported_period_normalizes(self) -> None:
        history_df = make_history([("2026-01-02", 100.0), ("2026-01-03", 101.0)])
        ticker = FakeTicker(info={"currency": "INR"}, history_df=history_df)
        with mock.patch.object(stock.yf, "Ticker", return_value=ticker):
            prices = stock.fetch_historical_prices("TCS.NS", "99y")
        self.assertEqual(prices.period, "1y")

    def test_empty_ticker_raises_stock_data_error(self) -> None:
        with self.assertRaises(stock.StockDataError):
            stock.fetch_historical_prices("", "1y")


if __name__ == "__main__":
    unittest.main()