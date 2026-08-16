"""Search smoke tests against the local company database.

Uses the existing :class:`CompanySearchEngine` and the bundled
``data/companies.csv``. No live network is involved; the CSV is a
shipped data file. Ranking logic is exercised against the real database
and against small synthetic :class:`ListedCompany` sets for precise
scoring assertions.
"""

from __future__ import annotations

import unittest

from core.search import (
    CompanySearchEngine,
    ListedCompany,
    _match_score,
    _normalize_search_text,
)


class SearchSmokeTests(unittest.TestCase):
    """Exercises the existing search engine with known data."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = CompanySearchEngine.load_from_csv()

    def test_database_loaded(self) -> None:
        self.assertGreater(len(self.engine), 0)

    def test_valid_query_returns_results(self) -> None:
        results = self.engine.search("TCS")
        self.assertGreater(len(results), 0)
        self.assertTrue(
            all(isinstance(r, ListedCompany) for r in results)
        )
        # "TCS" is an exact ticker; at least one result must carry it.
        self.assertIn("TCS", {r.ticker for r in results})

    def test_invalid_query_does_not_crash(self) -> None:
        # Nonsense query: may return nothing, but must not raise.
        results = self.engine.search("zzzqqqxx")
        self.assertIsInstance(results, list)

    def test_empty_query_returns_empty(self) -> None:
        self.assertEqual(self.engine.search(""), [])

    def test_ambiguous_query_returns_multiple_matches(self) -> None:
        # "Reliance" matches several distinct companies; verify several come
        # back without asserting on ranking specifics.
        results = self.engine.search("Reliance")
        names = {r.company_name for r in results}
        self.assertGreaterEqual(len(results), 4)
        self.assertGreater(len(names), 1)

    def test_exchange_filter_respected(self) -> None:
        nse = self.engine.search("Infosys", exchange="NSE")
        self.assertTrue(all(r.exchange == "NSE" for r in nse))
        self.assertGreater(len(nse), 0)

    def test_suggestions_do_not_crash(self) -> None:
        # get_suggestions is part of the public search API surface.
        suggestions = self.engine.get_suggestions("Relianc")
        self.assertIsInstance(suggestions, list)


class SearchRankingTests(unittest.TestCase):
    """Deterministic ranking assertions against the real companies.csv."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.engine = CompanySearchEngine.load_from_csv()

    def test_exact_ticker_beats_partial_name_matches(self) -> None:
        # Multiple companies contain "tcs" letters somewhere; the exact
        # ticker TCS must rank first.
        results = self.engine.search("tcs")
        self.assertGreater(len(results), 1)
        self.assertEqual(results[0].ticker, "TCS")

    def test_lowercase_ticker_behaves_like_uppercase(self) -> None:
        self.assertEqual(
            [r.ticker for r in self.engine.search("tcs")],
            [r.ticker for r in self.engine.search("TCS")],
        )

    def test_exact_company_name_ranks_first(self) -> None:
        results = self.engine.search("Tata Consultancy Services Limited")
        self.assertGreater(len(results), 0)
        top = results[0]
        self.assertEqual(top.ticker, "TCS")
        self.assertEqual(top.exchange, "NSE")

    def test_ticker_prefix_ranking_for_tata(self) -> None:
        # "tata" should surface ticker-prefix matches (TATACAP...) first.
        results = self.engine.search("tata")
        self.assertGreaterEqual(len(results), 4)
        self.assertTrue(results[0].ticker.startswith("TATA"))

    def test_company_name_prefix_ranking(self) -> None:
        # "reliance" exact-ticker RELIANCE ranks first, then ticker-prefix
        # matches (RELCHEMQ) must come before the company-name-prefix match
        # "Reliance Communications" (ticker RCOM, not a RELI* prefix).
        results = self.engine.search("reliance")
        self.assertEqual(results[0].ticker, "RELIANCE")
        tickers = [r.ticker for r in results]
        self.assertIn("RELCHEMQ", tickers)
        self.assertIn("RCOM", tickers)
        self.assertLess(tickers.index("RELCHEMQ"), tickers.index("RCOM"))

    def test_tata_remains_multi_result(self) -> None:
        results = self.engine.search("tata")
        self.assertGreater(len({r.ticker for r in results}), 1)

    def test_reliance_remains_multi_result(self) -> None:
        results = self.engine.search("reliance")
        self.assertGreater(len({r.company_name for r in results}), 1)

    def test_bank_remains_multi_result_and_bounded(self) -> None:
        from core.search import MAX_SEARCH_RESULTS
        results = self.engine.search("bank")
        self.assertGreaterEqual(len(results), 4)
        self.assertLessEqual(len(results), MAX_SEARCH_RESULTS)

    def test_repeated_identical_searches_are_deterministic(self) -> None:
        first = self.engine.search("tata")
        for _ in range(3):
            self.assertEqual(
                [r.display_name for r in first],
                [r.display_name for r in self.engine.search("tata")],
            )

    def test_nse_filter_remains_nse_only(self) -> None:
        nse = self.engine.search("tata", exchange="NSE")
        self.assertTrue(all(r.exchange == "NSE" for r in nse))
        self.assertGreater(len(nse), 0)
        self.assertFalse(any(r.exchange == "BSE" for r in nse))

    def test_bse_filter_remains_bse_only(self) -> None:
        bse = self.engine.search("tata", exchange="BSE")
        self.assertTrue(all(r.exchange == "BSE" for r in bse))
        self.assertGreater(len(bse), 0)
        self.assertFalse(any(r.exchange == "NSE" for r in bse))

    def test_no_filter_returns_both_exchanges(self) -> None:
        both = self.engine.search("tata", exchange="BOTH")
        exchanges = {r.exchange for r in both}
        self.assertIn("NSE", exchanges)
        self.assertIn("BSE", exchanges)

    def test_result_types_preserved(self) -> None:
        for r in self.engine.search("tata")[:5]:
            self.assertIsInstance(r, ListedCompany)


class SearchScoreUnitTests(unittest.TestCase):
    """Precise _match_score tier ordering using synthetic companies."""

    def _score(self, query: str, company: ListedCompany) -> int | None:
        return _match_score(
            _normalize_search_text(query),
            company.company_name.upper(),
            _normalize_search_text(company.company_name),
            _normalize_search_text(company.ticker),
        )

    def test_exact_ticker_is_tier_0(self) -> None:
        c = ListedCompany("Tata Consultancy Services Limited", "TCS", "NSE")
        self.assertEqual(self._score("TCS", c), 0)
        self.assertEqual(self._score("tcs", c), 0)

    def test_exact_company_name_is_tier_1(self) -> None:
        c = ListedCompany("Reliance Industries Limited", "RELIANCE", "NSE")
        self.assertEqual(self._score("RELIANCEINDUSTRIESLIMITED", c), 1)

    def test_ticker_prefix_is_tier_2(self) -> None:
        c = ListedCompany("Tata Capital Limited", "TATACAP", "NSE")
        self.assertEqual(self._score("TATA", c), 2)

    def test_company_prefix_is_tier_3(self) -> None:
        # Ticker does not start with REL; company name does -> tier 3.
        c = ListedCompany("Reliance Communications Ltd", "RCOM", "BSE")
        self.assertEqual(self._score("RELIANCE", c), 3)

    def test_ticker_prefix_outranks_company_prefix(self) -> None:
        # RELINFRA's ticker starts with RELI (ticker-prefix, tier 2); RCOM's
        # name starts with "Reliance" but its ticker does not start with RELI
        # (company-prefix, tier 3). The ticker-prefix match must rank higher.
        prefix_ticker = ListedCompany("Reliance Infrastructure Limited", "RELINFRA", "NSE")
        prefix_name = ListedCompany("Reliance Communications Ltd", "RCOM", "BSE")
        self.assertLess(
            self._score("RELI", prefix_ticker),
            self._score("RELI", prefix_name),
        )

    def test_word_match_is_tier_4(self) -> None:
        # Query "CONSULTANCY" is a whole word but the name does not start
        # with it and the ticker does not start with it -> word prefix tier 4.
        c = ListedCompany("Tata Consultancy Services Limited", "TCS", "NSE")
        self.assertEqual(self._score("CONSULTANCY", c), 4)

    def test_company_substring_is_tier_5(self) -> None:
        # "SULTANCY" is inside the normalized name but not a prefix/word.
        c = ListedCompany("Tata Consultancy Services Limited", "TCS", "NSE")
        self.assertEqual(self._score("SULTANCY", c), 5)

    def test_ticker_substring_requires_min_length(self) -> None:
        c = ListedCompany("Some Co", "APACHE", "NSE")
        # 3-char query: no ticker substring match allowed.
        self.assertIsNone(self._score("PAC", c))
        # 4-char query: ticker substring -> tier 6.
        self.assertEqual(self._score("PACH", c), 6)

    def test_no_match_returns_none(self) -> None:
        c = ListedCompany("Tata Consultancy Services Limited", "TCS", "NSE")
        self.assertIsNone(self._score("ZZQQXX", c))


class SyntheticEngineTests(unittest.TestCase):
    """Engine-level ordering on a tiny synthetic database for determinism."""

    def _engine(self) -> CompanySearchEngine:
        return CompanySearchEngine([
            ListedCompany("Reliance Communications Ltd", "RCOM", "BSE"),
            ListedCompany("Reliance Chemotex Industries Limited", "RELCHEMQ", "NSE"),
            ListedCompany("Reliance Industries Limited", "RELIANCE", "NSE"),
        ])

    def test_reliance_orders_by_tier_then_name(self) -> None:
        r = self._engine().search("reliance")
        self.assertEqual([c.ticker for c in r], ["RELIANCE", "RELCHEMQ", "RCOM"])

    def test_nse_filter_excludes_bse(self) -> None:
        r = self._engine().search("reliance", exchange="NSE")
        self.assertEqual([c.ticker for c in r], ["RELIANCE", "RELCHEMQ"])

    def test_bse_filter_excludes_nse(self) -> None:
        r = self._engine().search("reliance", exchange="BSE")
        self.assertEqual([c.ticker for c in r], ["RCOM"])

    def test_yahoo_ticker_normalization_preserved(self) -> None:
        nse = ListedCompany("Co", "ABC", "NSE")
        bse = ListedCompany("Co", "ABC", "BSE")
        self.assertEqual(nse.yahoo_ticker, "ABC.NS")
        self.assertEqual(bse.yahoo_ticker, "ABC.BO")


if __name__ == "__main__":
    unittest.main()
