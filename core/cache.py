"""Persistent local cache for StockSense.

Provides a simple JSON-based cache with TTL support for stock, news, and market data.
Cache entries contain a key, stored timestamp, and data payload.
Expired entries are treated as missing. Corrupt cache files fail safely.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import time
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any, TypeVar, Generic

from utils.paths import writable_dir

T = TypeVar("T")

CACHE_DIR_NAME = "cache"
CACHE_FILE_NAME = "cache.json"


@dataclass(slots=True)
class CacheEntry(Generic[T]):
    """A single cache entry with metadata."""

    key: str
    stored_at: float
    data: T

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for JSON persistence."""
        return {
            "key": self.key,
            "stored_at": self.stored_at,
            "data": self.data,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "CacheEntry[Any]":
        """Deserialize from a plain dict."""
        return cls(
            key=str(data.get("key", "")),
            stored_at=float(data.get("stored_at", 0.0)),
            data=data.get("data"),
        )

    def is_expired(self, ttl_seconds: float) -> bool:
        """Return True if this entry has exceeded its TTL."""
        return time.time() - self.stored_at >= ttl_seconds


def cache_file() -> Path:
    """Return the path to the cache JSON in the writable app-data dir."""
    return writable_dir(CACHE_DIR_NAME) / CACHE_FILE_NAME


def load_cache() -> dict[str, CacheEntry[Any]]:
    """Load the entire cache from disk.

    Returns an empty dict on missing file, empty file, malformed JSON,
    or any other read error. No network calls are performed.
    """
    json_path = cache_file()
    if not json_path.exists():
        return {}

    try:
        with json_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logging.warning("Cache file could not be read; starting empty: %s", exc)
        return {}

    if not isinstance(payload, dict):
        logging.warning("Cache payload is not a dict; starting empty")
        return {}

    entries: dict[str, CacheEntry[Any]] = {}
    for key, value in payload.items():
        if not isinstance(value, dict):
            continue
        # Validate required fields
        if "key" not in value or "stored_at" not in value or "data" not in value:
            continue
        try:
            entry = CacheEntry.from_dict(value)
            if entry.key:
                entries[entry.key] = entry
        except (TypeError, ValueError, KeyError):
            # Skip malformed entries
            continue

    return entries


def save_cache(entries: dict[str, CacheEntry[Any]]) -> None:
    """Persist the cache to disk using an atomic write.

    Deduplicates by key (keeps the most recent entry per key).
    No network calls are performed. Missing parent directories are created.
    """
    payload = {key: entry.to_dict() for key, entry in entries.items()}
    json_path = cache_file()
    json_path.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write: create a temp file in the same directory, then rename.
    tmp_fd, tmp_name = tempfile.mkstemp(
        prefix=".cache_", suffix=".tmp", dir=str(json_path.parent)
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


def get_cached(key: str, ttl_seconds: float = 300.0) -> Any | None:
    """Retrieve a cached value if present and not expired.

    Args:
        key: Cache key to look up.
        ttl_seconds: Time-to-live in seconds (default 5 minutes).

    Returns:
        The cached data if found and fresh, None otherwise.
    """
    entries = load_cache()
    entry = entries.get(key)
    if entry is None:
        return None

    if entry.is_expired(ttl_seconds):
        return None

    return entry.data


def set_cached(key: str, data: Any) -> None:
    """Store a value in the cache with the current timestamp.

    Args:
        key: Cache key.
        data: Data to cache (must be JSON-serializable).
    """
    entries = load_cache()
    entries[key] = CacheEntry(key=key, stored_at=time.time(), data=data)
    save_cache(entries)


def clear_cache() -> None:
    """Remove all cached entries."""
    json_path = cache_file()
    if json_path.exists():
        try:
            json_path.unlink()
        except OSError:
            pass


def clear_expired(ttl_seconds: float = 300.0) -> int:
    """Remove expired entries from the cache.

    Args:
        ttl_seconds: Time-to-live in seconds.

    Returns:
        Number of entries removed.
    """
    entries = load_cache()
    original_count = len(entries)
    fresh_entries = {
        key: entry for key, entry in entries.items()
        if not entry.is_expired(ttl_seconds)
    }
    if len(fresh_entries) != original_count:
        save_cache(fresh_entries)
    return original_count - len(fresh_entries)


def cache_stats() -> dict[str, Any]:
    """Return cache statistics for debugging."""
    entries = load_cache()
    now = time.time()
    expired = sum(1 for e in entries.values() if e.is_expired(300.0))
    return {
        "total_entries": len(entries),
        "expired_entries": expired,
        "fresh_entries": len(entries) - expired,
        "cache_file": str(cache_file()),
        "cache_file_size": cache_file().stat().st_size if cache_file().exists() else 0,
    }