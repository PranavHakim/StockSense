"""Market-data smoke tests with mocked yfinance responses.

Covers the existing :mod:`api.market` fetch functions using the local
``make_multi_download`` helper, so no live network call is made. Tests
verify happy-path return shapes and graceful handling of empty/malformed
downlaods.
"""

from __future__ import annotations

import unittest
from unittest import mock

import pandas as pd

import api.market as market
from tests.helpers import make_multi_download


class MarketDataSmokeTests(unittest.TestCase):
    """Exercises the market fetch functions with mocked yfinance.download."""

    def setUp(self) -> None:
        # Disable disk caching so unit tests don't pollute the live cache/ directory
        self._cache_patcher = mock.patch.object(market, "CACHE_ENABLED", False)
        self._cache_patcher.start()
        self.addCleanup(self._cache_patcher.stop)

    def test_market_overview_returns_indices(self) -> None:
        df = make_multi_download({
            "^NSEI": [24000.0, 24100.0],
            "^BSESN": [80000.0, 80200.0],
        })
        with mock.patch.object(market.yf, "download", return_value=df):
            indices = market.fetch_market_overview()
        self.assertGreater(len(indices), 0)
        names = {i.name for i in indices}
        self.assertIn("NIFTY 50", names)

    def test_market_overview_empty_download_is_safe(self) -> None:
        empty = pd.DataFrame()
        with mock.patch.object(market.yf, "download", return_value=empty):
            self.assertEqual(market.fetch_market_overview(), [])

    def test_market_overview_download_exception_is_safe(self) -> None:
        with mock.patch.object(market.yf, "download", side_effect=RuntimeError("boom")):
            self.assertEqual(market.fetch_market_overview(), [])

    def test_market_movers_returns_two_lists(self) -> None:
        # Movers use yf.screen, not yf.download. Mock screen to return empty
        # quote sets so we verify the (gainers, losers) tuple shape safely.
        def fake_screen(_query, **_kwargs):
            return {"quotes": []}
        with mock.patch.object(market.yf, "screen", side_effect=fake_screen):
            gainers, losers = market.fetch_market_movers(limit=5)
        self.assertEqual(gainers, [])
        self.assertEqual(losers, [])

    def test_market_movers_screen_exception_is_safe(self) -> None:
        with mock.patch.object(market.yf, "screen", side_effect=RuntimeError("boom")):
            gainers, losers = market.fetch_market_movers(limit=5)
        self.assertEqual(gainers, [])
        self.assertEqual(losers, [])

    def test_global_indices_returns_indices(self) -> None:
        df = make_multi_download({
            "^DJI": [42000.0, 42100.0],
            "^IXIC": [18000.0, 18050.0],
        })
        with mock.patch.object(market.yf, "download", return_value=df):
            indices = market.fetch_global_indices()
        self.assertGreater(len(indices), 0)
        self.assertIn("Dow Jones", {i.name for i in indices})

    def test_global_indices_empty_download_is_safe(self) -> None:
        with mock.patch.object(market.yf, "download", return_value=pd.DataFrame()):
            self.assertEqual(market.fetch_global_indices(), [])

    def test_commodities_returns_commodities(self) -> None:
        df = make_multi_download({
            "GC=F": [2400.0, 2410.0],
            "SI=F": [30.0, 30.5],
            "CL=F": [70.0, 69.0],
        })
        with mock.patch.object(market.yf, "download", return_value=df):
            commodities = market.fetch_commodities()
        self.assertGreater(len(commodities), 0)
        self.assertIn("Gold", {c.name for c in commodities})

    def test_commodities_empty_download_is_safe(self) -> None:
        with mock.patch.object(market.yf, "download", return_value=pd.DataFrame()):
            self.assertEqual(market.fetch_commodities(), [])

    def test_currency_rates_returns_rates(self) -> None:
        df = make_multi_download({
            "INR=X": [83.0, 83.2],
            "EURINR=X": [90.0, 90.4],
        })
        with mock.patch.object(market.yf, "download", return_value=df):
            rates = market.fetch_currency_rates()
        self.assertGreater(len(rates), 0)
        self.assertIn("USD/INR", {r.pair for r in rates})

    def test_currency_rates_empty_download_is_safe(self) -> None:
        with mock.patch.object(market.yf, "download", return_value=pd.DataFrame()):
            self.assertEqual(market.fetch_currency_rates(), [])


if __name__ == "__main__":
    unittest.main()