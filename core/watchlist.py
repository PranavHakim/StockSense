"""Persistent local watchlist of saved companies.

Stores only the stable identifying information required to reconstruct a
company later (name, ticker, exchange). Live price, fundamental, and news
data are never persisted. The watchlist is persisted as JSON in the writable
application-data directory (see :func:`utils.paths.writable_dir`) so it works
for both source and PyInstaller-packaged runs.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path

from core.search import ListedCompany
from utils.paths import writable_dir


WATCHLIST_DIR_NAME = "data"
WATCHLIST_FILE_NAME = "watchlist.json"


@dataclass(frozen=True, slots=True)
class WatchlistEntry:
    """A single company saved in the watchlist.

    Only the minimum stable identity is stored. The composite key used for
    equality/dedup is ``(ticker, exchange)`` normalized to upper case.
    """

    name: str
    ticker: str
    exchange: str

    @classmethod
    def from_listed_company(cls, company: ListedCompany) -> "WatchlistEntry":
        """Build a watchlist entry from a :class:`ListedCompany`."""
        return cls(
            name=company.company_name.strip(),
            ticker=company.ticker.strip().upper(),
            exchange=company.exchange.strip().upper(),
        )

    @property
    def key(self) -> tuple[str, str]:
        """Return the stable identity key used for deduplication/ordering."""
        return (self.ticker, self.exchange)

    def to_dict(self) -> dict[str, str]:
        """Serialize to a plain dict for JSON persistence."""
        return {"name": self.name, "ticker": self.ticker, "exchange": self.exchange}

    @classmethod
    def from_dict(cls, data: dict) -> "WatchlistEntry":
        """Deserialize from a plain dict, normalizing text fields."""
        return cls(
            name=str(data.get("name", "")).strip(),
            ticker=str(data.get("ticker", "")).strip().upper(),
            exchange=str(data.get("exchange", "")).strip().upper(),
        )


def watchlist_file() -> Path:
    """Return the path to the watchlist JSON in the writable app-data dir.

    Uses :func:`utils.paths.writable_dir` so packed runs write beside the
    executable rather than into read-only bundled resources.
    """
    return writable_dir(WATCHLIST_DIR_NAME) / WATCHLIST_FILE_NAME


def load_watchlist(path: str | Path | None = None) -> list[WatchlistEntry]:
    """Load the watchlist from disk.

    A missing file, empty file, or malformed JSON all fail gracefully and
    return an empty watchlist rather than crashing the application. No network
    calls are performed. Ordering is the saved (insertion) order; malformed
    rows are skipped, and duplicate ``(ticker, exchange)`` keys are removed.
    """
    json_path = Path(path) if path is not None else watchlist_file()
    if not json_path.exists():
        return []

    try:
        with json_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logging.exception("Watchlist file could not be read; starting empty.")
        return _recover_empty(exc)

    if not isinstance(payload, dict):  # type: ignore[unreachable comparison]
        # A dict wrapper is the canonical format. A raw list is tolerated too.
        items = payload if isinstance(payload, list) else []
    else:
        items = payload.get("companies", [])

    if not isinstance(items, list):
        return []

    entries: list[WatchlistEntry] = []
    seen: set[tuple[str, str]] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            entry = WatchlistEntry.from_dict(item)
        except (TypeError, AttributeError, ValueError):
            continue
        if not (entry.name and entry.ticker and entry.exchange):
            continue
        if entry.exchange not in {"NSE", "BSE"}:
            continue
        if entry.key in seen:
            continue
        seen.add(entry.key)
        entries.append(entry)

    return entries


def save_watchlist(
    entries: list[WatchlistEntry], path: str | Path | None = None
) -> None:
    """Persist the watchlist to disk using an atomic write.

    Deduplicates and preserves insertion order before writing. No network
    calls are performed. Missing parent directories are created via
    :func:`utils.paths.writable_dir`.
    """
    normalized = _dedupe(entries)
    payload = {"companies": [entry.to_dict() for entry in normalized]}
    json_path = Path(path) if path is not None else watchlist_file()
    json_path.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write: create a temp file in the same directory, then rename.
    tmp_fd, tmp_name = tempfile.mkstemp(
        prefix=".watchlist_", suffix=".tmp", dir=str(json_path.parent)
    )
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(tmp_name, json_path)
    except Exception:
        # Ensure temp file is removed on failure.
        try:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
        except OSError:
            pass
        raise


def add_to_watchlist(
    entry: WatchlistEntry, path: str | Path | None = None
) -> list[WatchlistEntry]:
    """Add a company to the watchlist without creating duplicates.

    Returns the resulting watchlist. Adding an existing company is a no-op.
    """
    entries = load_watchlist(path)
    if not is_in_watchlist(entry, entries):
        entries.append(entry)
        save_watchlist(entries, path)
    return entries


def remove_from_watchlist(
    entry: WatchlistEntry, path: str | Path | None = None
) -> list[WatchlistEntry]:
    """Remove a company from the watchlist.

    Only the matching ``(ticker, exchange)`` listing is removed; a company
    with the same name on a different exchange survives. Removing an absent
    company is safe and leaves the watchlist unchanged. Returns the resulting
    watchlist. The watchlist is only rewritten if something was actually
    removed.
    """
    entries = load_watchlist(path)
    remaining: list[WatchlistEntry] = [
        item for item in entries if item.key != entry.key
    ]
    if len(remaining) != len(entries):
        save_watchlist(remaining, path)
    return remaining


def is_in_watchlist(
    entry: WatchlistEntry, entries: list[WatchlistEntry] | None = None
) -> bool:
    """Return True if ``entry`` is already in the watchlist.

    If ``entries`` is provided (already loaded), no disk read occurs; this
    lets the company submenu check membership from an in-memory list.
    """
    cache = entries if entries is not None else load_watchlist()
    return any(item.key == entry.key for item in cache)


def _dedupe(entries: list[WatchlistEntry]) -> list[WatchlistEntry]:
    """De-duplicate by ``(ticker, exchange)`` preserving insertion order."""
    seen: set[tuple[str, str]] = set()
    result: list[WatchlistEntry] = []
    for entry in entries:
        if entry.key in seen:
            continue
        seen.add(entry.key)
        result.append(entry)
    return result


def _recover_empty(exc: Exception) -> list[WatchlistEntry]:
    """Log a malformed watchlist and recover to an empty list.

    Factored so tests can assert graceful recovery without touching the log
    machinery.
    """
    logging.warning("Watchlist JSON was malformed: %s. Starting empty.", exc)
    return []
