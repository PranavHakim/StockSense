"""Watchlist tests for the local persistent company watchlist.

Tests use a temp directory for ``writable_dir`` so the real user watchlist
is NEVER modified. No network calls are expected during load/save; this is
enforced by monkeypatching ``socket`` to raise if used.
"""

from __future__ import annotations

import importlib
import json
import socket
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.search import ListedCompany
import core.watchlist as watchlist_module
from core.watchlist import (
    WatchlistEntry,
    add_to_watchlist,
    is_in_watchlist,
    load_watchlist,
    remove_from_watchlist,
    save_watchlist,
    watchlist_file,
)


class _TempWatchlistDir:
    """Context manager that redirects ``writable_dir`` to a temp dir."""

    def __init__(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.dir = Path(self._tmp.name)

    def __enter__(self) -> "_TempWatchlistDir":
        self._patcher = mock.patch(
            "core.watchlist.writable_dir",
            return_value=self.dir,
        )
        self._patcher.start()
        return self

    def __exit__(self, *exc) -> None:
        self._patcher.stop()  # type: ignore[union-attr]
        self._tmp.cleanup()

    @property
    def path(self) -> Path:
        return self.dir / "watchlist.json"


class _NoNetworkGuard:
    """Patch socket primitives so ANY network calls raise during the test."""

    def __enter__(self) -> "_NoNetworkGuard":
        self._socket_patcher = mock.patch(
            "socket.socket", side_effect=AssertionError("network used")
        )
        self._socket_patcher.start()
        return self

    def __exit__(self, *exc) -> None:
        self._socket_patcher.stop()  # type: ignore[union-attr]


def _entry(name: str, ticker: str, exchange: str = "NSE") -> WatchlistEntry:
    return WatchlistEntry(name=name, ticker=ticker, exchange=exchange)


class WatchlistEntryModelTests(unittest.TestCase):
    """Tests for the WatchlistEntry dataclass and ListedCompany conversion."""

    def test_from_listed_company_builds_entry(self) -> None:
        listed = ListedCompany(
            company_name="Tata Consultancy Services",
            ticker="TCS",
            exchange="NSE",
        )
        entry = WatchlistEntry.from_listed_company(listed)
        self.assertEqual(entry.name, "Tata Consultancy Services")
        self.assertEqual(entry.ticker, "TCS")
        self.assertEqual(entry.exchange, "NSE")

    def test_from_listed_company_normalizes_case_and_whitespace(self) -> None:
        listed = ListedCompany(
            company_name="  Reliance Industries  ",
            ticker="reliance",
            exchange="bse",
        )
        entry = WatchlistEntry.from_listed_company(listed)
        self.assertEqual(entry.ticker, "RELIANCE")
        self.assertEqual(entry.exchange, "BSE")
        self.assertEqual(entry.name, "Reliance Industries")

    def test_key_is_ticker_exchange_tuple(self) -> None:
        entry = _entry("Info Edge", "NAUKRI", "NSE")
        self.assertEqual(entry.key, ("NAUKRI", "NSE"))

    def test_same_name_different_exchange_keys_differ(self) -> None:
        nse = _entry("Reliance", "RELIANCE", "NSE")
        bse = _entry("Reliance", "RELIANCE", "BSE")
        self.assertNotEqual(nse.key, bse.key)

    def test_to_from_dict_roundtrip(self) -> None:
        entry = _entry("HDFC Bank", "HDFCBANK", "NSE")
        data = entry.to_dict()
        self.assertEqual(
            data, {"name": "HDFC Bank", "ticker": "HDFCBANK", "exchange": "NSE"}
        )
        rebuilt = WatchlistEntry.from_dict(data)
        self.assertEqual(rebuilt, entry)


class WatchlistPersistenceTests(unittest.TestCase):
    """Core load/save/add/remove/is_in behavior against temp paths."""

    def test_missing_file_loads_empty(self) -> None:
        with _TempWatchlistDir() as tmp:
            self.assertFalse(tmp.path.exists())
            self.assertEqual(load_watchlist(tmp.path), [])

    def test_corrupt_json_recovers_empty(self) -> None:
        with _TempWatchlistDir() as tmp:
            tmp.path.write_text("{ not valid json", encoding="utf-8")
            result = load_watchlist(tmp.path)
            self.assertEqual(result, [])

    def test_empty_file_recovers_empty(self) -> None:
        with _TempWatchlistDir() as tmp:
            tmp.path.write_text("", encoding="utf-8")
            result = load_watchlist(tmp.path)
            self.assertEqual(result, [])

    def test_non_dict_payload_tolerated_as_empty(self) -> None:
        with _TempWatchlistDir() as tmp:
            tmp.path.write_text("42", encoding="utf-8")
            self.assertEqual(load_watchlist(tmp.path), [])

    def test_raw_list_payload_tolerated(self) -> None:
        # A bare list (instead of {"companies": [...]}) is tolerated.
        with _TempWatchlistDir() as tmp:
            tmp.path.write_text(
                json.dumps(
                    [
                        {"name": "A", "ticker": "A", "exchange": "NSE"},
                    ]
                ),
                encoding="utf-8",
            )
            entries = load_watchlist(tmp.path)
            self.assertEqual(len(entries), 1)
            self.assertEqual(entries[0].ticker, "A")

    def test_save_then_load_preserves_companies(self) -> None:
        with _TempWatchlistDir() as tmp:
            entries = [
                _entry("Tata Consultancy Services", "TCS", "NSE"),
                _entry("Reliance Industries", "RELIANCE", "NSE"),
            ]
            save_watchlist(entries, tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(loaded, entries)

    def test_persistence_survives_a_new_load_operation(self) -> None:
        # Save, drop in-memory state, reload independently: data survives.
        with _TempWatchlistDir() as tmp:
            save_watchlist([_entry("Infosys", "INFY", "NSE")], tmp.path)
            # Fresh independent load (no in-memory reuse).
            reloaded = load_watchlist(tmp.path)
            self.assertEqual(len(reloaded), 1)
            self.assertEqual(reloaded[0].ticker, "INFY")

    def test_duplicate_add_does_not_duplicate(self) -> None:
        with _TempWatchlistDir() as tmp:
            entry = _entry("TCS", "TCS", "NSE")
            add_to_watchlist(entry, tmp.path)
            add_to_watchlist(entry, tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(len(loaded), 1)

    def test_add_preserves_deterministic_ordering(self) -> None:
        with _TempWatchlistDir() as tmp:
            add_to_watchlist(_entry("Tata Consultancy", "TCS", "NSE"), tmp.path)
            add_to_watchlist(_entry("Reliance", "RELIANCE", "NSE"), tmp.path)
            add_to_watchlist(_entry("Infosys", "INFY", "NSE"), tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(
                [e.name for e in loaded],
                ["Tata Consultancy", "Reliance", "Infosys"],
            )

    def test_remove_works(self) -> None:
        with _TempWatchlistDir() as tmp:
            tcs = _entry("Tata Consultancy Services", "TCS", "NSE")
            infy = _entry("Infosys", "INFY", "NSE")
            add_to_watchlist(tcs, tmp.path)
            add_to_watchlist(infy, tmp.path)
            remaining = remove_from_watchlist(tcs, tmp.path)
            tickers = [e.ticker for e in remaining]
            self.assertIn("INFY", tickers)
            self.assertNotIn("TCS", tickers)

    def test_remove_only_removes_matching_exchange_listing(self) -> None:
        # Same name+ticker on two exchanges: removing one exchange keeps the
        # other exchange listing intact.
        with _TempWatchlistDir() as tmp:
            nse = _entry("Reliance", "RELIANCE", "NSE")
            bse = _entry("Reliance", "RELIANCE", "BSE")
            save_watchlist([nse, bse], tmp.path)
            remove_from_watchlist(nse, tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(len(loaded), 1)
            self.assertEqual(loaded[0].exchange, "BSE")

    def test_remove_missing_company_is_safe(self) -> None:
        with _TempWatchlistDir() as tmp:
            # Nothing saved at all.
            result = remove_from_watchlist(_entry("Ghost", "GHOST", "NSE"), tmp.path)
            self.assertEqual(result, [])

    def test_remove_missing_company_does_not_rewrite_file(self) -> None:
        with _TempWatchlistDir() as tmp:
            save_watchlist([_entry("Infosys", "INFY", "NSE")], tmp.path)
            mtime_before = tmp.path.stat().st_mtime_ns
            remove_from_watchlist(_entry("Ghost", "GHOST", "NSE"), tmp.path)
            # Removing something absent must not rewrite.
            self.assertEqual(tmp.path.stat().st_mtime_ns, mtime_before)

    def test_is_in_watchlist_true_false(self) -> None:
        with _TempWatchlistDir() as tmp:
            tcs = _entry("Tata Consultancy Services", "TCS", "NSE")
            self.assertFalse(is_in_watchlist(tcs, load_watchlist(tmp.path)))
            add_to_watchlist(tcs, tmp.path)
            self.assertTrue(is_in_watchlist(tcs, load_watchlist(tmp.path)))
            # Same name+ticker on BSE is a different key: not "in".
            tcs_bse = _entry("Tata Consultancy Services", "TCS", "BSE")
            self.assertFalse(is_in_watchlist(tcs_bse, load_watchlist(tmp.path)))

    def test_is_in_watchlist_accepts_in_memory_list(self) -> None:
        entries = [_entry("Infosys", "INFY", "NSE")]
        self.assertTrue(is_in_watchlist(_entry("Infosys", "INFY", "NSE"), entries))
        self.assertFalse(is_in_watchlist(_entry("Ghost", "GHOST", "NSE"), entries))

    def test_malformed_rows_skipped_on_load(self) -> None:
        with _TempWatchlistDir() as tmp:
            tmp.path.write_text(
                json.dumps(
                    {
                        "companies": [
                            {"name": "A", "ticker": "A", "exchange": "NSE"},
                            "not-a-dict",
                            {"name": "", "ticker": "X", "exchange": "NSE"},
                            {"name": "Y", "ticker": "", "exchange": "NSE"},
                            {"name": "Z", "ticker": "Z", "exchange": "CSE"},
                            {"name": "B", "ticker": "B", "exchange": "BSE"},
                        ]
                    }
                ),
                encoding="utf-8",
            )
            loaded = load_watchlist(tmp.path)
            tickers = sorted(e.ticker for e in loaded)
            # Only valid NSE/BSE rows remain.
            self.assertEqual(tickers, ["A", "B"])

    def test_watchlist_file_uses_writable_dir(self) -> None:
        with _TempWatchlistDir() as tmp:
            self.assertTrue(str(watchlist_file()).endswith("watchlist.json"))


class WatchlistNoNetworkTests(unittest.TestCase):
    """Confirm no network occurs merely during load/save of the watchlist."""

    def test_load_missing_file_uses_no_network(self) -> None:
        with _TempWatchlistDir() as tmp, _NoNetworkGuard():
            result = load_watchlist(tmp.path)
            self.assertEqual(result, [])

    def test_save_and_load_use_no_network(self) -> None:
        with _TempWatchlistDir() as tmp, _NoNetworkGuard():
            save_watchlist([_entry("TCS", "TCS", "NSE")], tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(len(loaded), 1)

    def test_add_remove_is_in_use_no_network(self) -> None:
        with _TempWatchlistDir() as tmp, _NoNetworkGuard():
            entry = _entry("TCS", "TCS", "NSE")
            add_to_watchlist(entry, tmp.path)
            self.assertTrue(is_in_watchlist(entry, load_watchlist(tmp.path)))
            remove_from_watchlist(entry, tmp.path)
            self.assertFalse(is_in_watchlist(entry, load_watchlist(tmp.path)))


class WatchlistIntegrationTests(unittest.TestCase):
    """Integration: the watchlist module and main app wiring import cleanly."""

    def test_core_watchlist_imports(self) -> None:
        self.assertTrue(importlib.import_module("core.watchlist"))

    def test_main_imports_with_watchlist(self) -> None:
        importlib.import_module("main")

    def test_display_imports_watchlist_helpers(self) -> None:
        display = importlib.import_module("ui.display")
        self.assertTrue(hasattr(display, "show_watchlist"))
        self.assertTrue(hasattr(display, "show_watchlist_empty"))
        self.assertTrue(hasattr(display, "ask_watchlist_selection"))

    def test_main_exposes_watchlist_handlers(self) -> None:
        main = importlib.import_module("main")
        self.assertTrue(hasattr(main, "handle_watchlist_toggle"))
        self.assertTrue(hasattr(main, "handle_watchlist_view"))
        self.assertTrue(hasattr(main, "_company_in_watchlist"))


class WatchlistEndToEndSmokeTests(unittest.TestCase):
    """Offline end-to-end smoke mirroring the manual checklist."""

    def test_empty_then_add_dup_add_remove_reload(self) -> None:
        with _TempWatchlistDir() as tmp, _NoNetworkGuard():
            # Empty watchlist loads as empty.
            self.assertEqual(load_watchlist(tmp.path), [])

            # Add TCS.
            add_to_watchlist(_entry("Tata Consultancy Services", "TCS", "NSE"), tmp.path)
            self.assertEqual(len(load_watchlist(tmp.path)), 1)

            # Add TCS again: no duplicate.
            add_to_watchlist(_entry("Tata Consultancy Services", "TCS", "NSE"), tmp.path)
            self.assertEqual(len(load_watchlist(tmp.path)), 1)

            # Add another company.
            add_to_watchlist(_entry("Reliance Industries", "RELIANCE", "NSE"), tmp.path)
            loaded = load_watchlist(tmp.path)
            self.assertEqual(len(loaded), 2)
            self.assertEqual(
                [e.ticker for e in loaded], ["TCS", "RELIANCE"]
            )

            # Remove TCS.
            remove_from_watchlist(
                _entry("Tata Consultancy Services", "TCS", "NSE"), tmp.path
            )
            loaded = load_watchlist(tmp.path)
            self.assertEqual([e.ticker for e in loaded], ["RELIANCE"])

    def test_reload_from_disk_preserves_companies(self) -> None:
        with _TempWatchlistDir() as tmp, _NoNetworkGuard():
            save_watchlist(
                [
                    _entry("Tata Consultancy Services", "TCS", "NSE"),
                    _entry("Infosys", "INFY", "NSE"),
                    _entry("Reliance", "RELIANCE", "BSE"),
                ],
                tmp.path,
            )
            self.assertListEqual(  # type: ignore[arg-type]
                [e.ticker for e in load_watchlist(tmp.path)],
                ["TCS", "INFY", "RELIANCE"],
            )


if __name__ == "__main__":
    unittest.main()
