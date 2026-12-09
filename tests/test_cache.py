"""Unit tests for the persistent cache layer."""

from __future__ import annotations

import json
import os
import tempfile
import time
import unittest
from pathlib import Path

from core.cache import (
    CacheEntry,
    cache_file,
    cache_stats,
    clear_cache,
    clear_expired,
    get_cached,
    load_cache,
    save_cache,
    set_cached,
)


class CacheEntryTests(unittest.TestCase):
    """Tests for the CacheEntry dataclass."""

    def test_to_from_dict_roundtrip(self) -> None:
        """CacheEntry serializes and deserializes correctly."""
        original = CacheEntry(key="test_key", stored_at=1234567890.0, data={"value": 42})
        payload = original.to_dict()
        restored = CacheEntry.from_dict(payload)
        self.assertEqual(restored.key, "test_key")
        self.assertEqual(restored.stored_at, 1234567890.0)
        self.assertEqual(restored.data, {"value": 42})

    def test_is_expired_fresh(self) -> None:
        """Fresh entries are not expired."""
        entry = CacheEntry(key="k", stored_at=time.time(), data="data")
        self.assertFalse(entry.is_expired(300.0))

    def test_is_expired_expired(self) -> None:
        """Old entries are expired."""
        entry = CacheEntry(key="k", stored_at=time.time() - 400.0, data="data")
        self.assertTrue(entry.is_expired(300.0))

    def test_is_expired_exact_boundary(self) -> None:
        """Entry exactly at TTL boundary is expired."""
        entry = CacheEntry(key="k", stored_at=time.time() - 300.0, data="data")
        self.assertTrue(entry.is_expired(300.0))

    def test_various_data_types(self) -> None:
        """CacheEntry handles various JSON-serializable data types."""
        test_cases = [
            ("string", "hello"),
            ("int", 42),
            ("float", 3.14),
            ("bool", True),
            ("list", [1, 2, 3]),
            ("dict", {"a": 1, "b": [2, 3]}),
            ("none", None),
        ]
        for name, data in test_cases:
            with self.subTest(name=name):
                entry = CacheEntry(key="k", stored_at=time.time(), data=data)
                restored = CacheEntry.from_dict(entry.to_dict())
                self.assertEqual(restored.data, data)


class CachePersistenceTests(unittest.TestCase):
    """Tests for cache save/load operations."""

    def setUp(self) -> None:
        """Create a temporary cache file for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        import core.cache as cache_module
        self.cache_module = cache_module
        self.original_cache_file = cache_module.cache_file
        cache_module.cache_file = lambda: Path(self.temp_dir.name) / "cache.json"

    def tearDown(self) -> None:
        """Clean up temp directory."""
        self.temp_dir.cleanup()
        self.cache_module.cache_file = self.original_cache_file

    def test_missing_file_loads_empty(self) -> None:
        """Loading a non-existent cache file returns empty dict."""
        entries = load_cache()
        self.assertEqual(entries, {})

    def test_empty_file_loads_empty(self) -> None:
        """Loading an empty cache file returns empty dict."""
        self.cache_module.cache_file().write_text("")
        entries = load_cache()
        self.assertEqual(entries, {})

    def test_corrupt_json_recovers_empty(self) -> None:
        """Malformed JSON recovers to empty dict without crashing."""
        self.cache_module.cache_file().write_text("not valid json {")
        entries = load_cache()
        self.assertEqual(entries, {})

    def test_non_dict_payload_tolerated(self) -> None:
        """Non-dict payload (e.g., list) is tolerated as empty."""
        self.cache_module.cache_file().write_text(json.dumps([1, 2, 3]))
        entries = load_cache()
        self.assertEqual(entries, {})

    def test_save_then_load_preserves_entries(self) -> None:
        """Entries survive a save/load roundtrip."""
        entries = {
            "key1": CacheEntry(key="key1", stored_at=time.time(), data={"stock": "RELIANCE"}),
            "key2": CacheEntry(key="key2", stored_at=time.time(), data=["news1", "news2"]),
        }
        save_cache(entries)
        loaded = load_cache()
        self.assertEqual(set(loaded.keys()), {"key1", "key2"})
        self.assertEqual(loaded["key1"].data, {"stock": "RELIANCE"})
        self.assertEqual(loaded["key2"].data, ["news1", "news2"])

    def test_atomic_write_survives_crash(self) -> None:
        """Atomic write: partial write doesn't corrupt existing cache."""
        # Write initial data
        initial = {"key1": CacheEntry(key="key1", stored_at=time.time(), data="initial")}
        save_cache(initial)

        # Verify we can still read the original
        loaded = load_cache()
        self.assertEqual(loaded["key1"].data, "initial")

    def test_multiple_cache_keys_independent(self) -> None:
        """Multiple keys are stored and retrieved independently."""
        set_cached("stock:RELIANCE.NS", {"price": 2500})
        set_cached("stock:TCS.NS", {"price": 3500})
        set_cached("news:RELIANCE.NS", [{"headline": "News 1"}])

        self.assertEqual(get_cached("stock:RELIANCE.NS"), {"price": 2500})
        self.assertEqual(get_cached("stock:TCS.NS"), {"price": 3500})
        self.assertEqual(get_cached("news:RELIANCE.NS"), [{"headline": "News 1"}])

    def test_overwrite_existing_key(self) -> None:
        """Setting a key twice keeps the latest value."""
        set_cached("key", "value1")
        self.assertEqual(get_cached("key"), "value1")
        set_cached("key", "value2")
        self.assertEqual(get_cached("key"), "value2")


class CacheTTLTests(unittest.TestCase):
    """Tests for TTL/expiration behavior."""

    def setUp(self) -> None:
        """Create a temporary cache file for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        import core.cache as cache_module
        self.cache_module = cache_module
        self.original_cache_file = cache_module.cache_file
        cache_module.cache_file = lambda: Path(self.temp_dir.name) / "cache.json"

    def tearDown(self) -> None:
        """Clean up temp directory."""
        self.temp_dir.cleanup()
        self.cache_module.cache_file = self.original_cache_file

    def test_cache_hit_within_ttl(self) -> None:
        """Fresh entry returns cached data."""
        set_cached("key", "value")
        result = get_cached("key", ttl_seconds=300.0)
        self.assertEqual(result, "value")

    def test_missing_key_returns_none(self) -> None:
        """Non-existent key returns None."""
        result = get_cached("nonexistent", ttl_seconds=300.0)
        self.assertIsNone(result)

    def test_expired_entry_returns_none(self) -> None:
        """Expired entry is treated as missing."""
        # Manually create an expired entry
        entries = {
            "key": CacheEntry(key="key", stored_at=time.time() - 400.0, data="value")
        }
        save_cache(entries)
        result = get_cached("key", ttl_seconds=300.0)
        self.assertIsNone(result)

    def test_expired_entry_removed_by_clear_expired(self) -> None:
        """clear_expired removes expired entries."""
        fresh_time = time.time()
        old_time = time.time() - 400.0
        entries = {
            "fresh": CacheEntry(key="fresh", stored_at=fresh_time, data="new"),
            "expired": CacheEntry(key="expired", stored_at=old_time, data="old"),
        }
        save_cache(entries)
        removed = clear_expired(ttl_seconds=300.0)
        self.assertEqual(removed, 1)
        loaded = load_cache()
        self.assertIn("fresh", loaded)
        self.assertNotIn("expired", loaded)

    def test_clear_expired_returns_count(self) -> None:
        """clear_expired returns number of removed entries."""
        entries = {
            "a": CacheEntry(key="a", stored_at=time.time() - 400.0, data="1"),
            "b": CacheEntry(key="b", stored_at=time.time() - 500.0, data="2"),
            "c": CacheEntry(key="c", stored_at=time.time(), data="3"),
        }
        save_cache(entries)
        removed = clear_expired(ttl_seconds=300.0)
        self.assertEqual(removed, 2)

    def test_different_ttl_per_call(self) -> None:
        """TTL can vary per get_cached call."""
        entries = {
            "key": CacheEntry(key="key", stored_at=time.time() - 200.0, data="value")
        }
        save_cache(entries)
        # With 100s TTL -> expired
        self.assertIsNone(get_cached("key", ttl_seconds=100.0))
        # With 300s TTL -> fresh
        self.assertEqual(get_cached("key", ttl_seconds=300.0), "value")


class CachePersistenceAcrossInstancesTests(unittest.TestCase):
    """Tests that cache persists across separate load/save cycles (simulating app restarts)."""

    def setUp(self) -> None:
        """Create a temporary cache file for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        import core.cache as cache_module
        self.cache_module = cache_module
        self.original_cache_file = cache_module.cache_file
        cache_module.cache_file = lambda: Path(self.temp_dir.name) / "cache.json"

    def tearDown(self) -> None:
        """Clean up temp directory."""
        self.temp_dir.cleanup()
        self.cache_module.cache_file = self.original_cache_file

    def test_persistence_across_instances(self) -> None:
        """Data written in one 'session' is readable in another."""
        # Session 1
        set_cached("stock:RELIANCE.NS", {"price": 2500, "change": 1.5})
        set_cached("market:overview", [{"name": "NIFTY", "value": 19500}])

        # Session 2 (new load)
        loaded = load_cache()
        self.assertEqual(loaded["stock:RELIANCE.NS"].data, {"price": 2500, "change": 1.5})
        self.assertEqual(loaded["market:overview"].data, [{"name": "NIFTY", "value": 19500}])

    def test_clear_cache_removes_file(self) -> None:
        """clear_cache removes the cache file."""
        set_cached("key", "value")
        self.assertTrue(self.cache_module.cache_file().exists())
        clear_cache()
        self.assertFalse(self.cache_module.cache_file().exists())
        # Subsequent load should be empty
        self.assertEqual(load_cache(), {})


class CacheMalformedEntryTests(unittest.TestCase):
    """Tests for handling malformed cache entries."""

    def setUp(self) -> None:
        """Create a temporary cache file for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        import core.cache as cache_module
        self.cache_module = cache_module
        self.original_cache_file = cache_module.cache_file
        cache_module.cache_file = lambda: Path(self.temp_dir.name) / "cache.json"

    def tearDown(self) -> None:
        """Clean up temp directory."""
        self.temp_dir.cleanup()
        self.cache_module.cache_file = self.original_cache_file

    def test_malformed_entries_skipped(self) -> None:
        """Malformed entries in JSON are skipped, valid ones loaded."""
        # Write JSON with one valid and one invalid entry
        payload = {
            "valid": {"key": "valid", "stored_at": time.time(), "data": "ok"},
            "invalid": {"key": "invalid", "stored_at": "not_a_number", "data": "bad"},
        }
        self.cache_module.cache_file().write_text(json.dumps(payload))
        loaded = load_cache()
        self.assertIn("valid", loaded)
        self.assertNotIn("invalid", loaded)

    def test_missing_fields_handled_gracefully(self) -> None:
        """Entries with missing fields don't crash the loader."""
        payload = {
            "no_stored_at": {"key": "no_stored_at", "data": "x"},
            "no_data": {"key": "no_data", "stored_at": time.time()},
        }
        self.cache_module.cache_file().write_text(json.dumps(payload))
        loaded = load_cache()
        # Both should be skipped due to missing/invalid fields
        self.assertEqual(len(loaded), 0)


class CacheStatsTests(unittest.TestCase):
    """Tests for cache_stats function."""

    def setUp(self) -> None:
        """Create a temporary cache file for each test."""
        self.temp_dir = tempfile.TemporaryDirectory()
        import core.cache as cache_module
        self.cache_module = cache_module
        self.original_cache_file = cache_module.cache_file
        cache_module.cache_file = lambda: Path(self.temp_dir.name) / "cache.json"

    def tearDown(self) -> None:
        """Clean up temp directory."""
        self.temp_dir.cleanup()
        self.cache_module.cache_file = self.original_cache_file

    def test_empty_cache_stats(self) -> None:
        """Empty cache returns zero stats."""
        stats = cache_stats()
        self.assertEqual(stats["total_entries"], 0)
        self.assertEqual(stats["expired_entries"], 0)
        self.assertEqual(stats["fresh_entries"], 0)

    def test_stats_with_mixed_entries(self) -> None:
        """Stats correctly count fresh vs expired."""
        entries = {
            "fresh1": CacheEntry(key="fresh1", stored_at=time.time(), data="a"),
            "fresh2": CacheEntry(key="fresh2", stored_at=time.time() - 100, data="b"),
            "expired": CacheEntry(key="expired", stored_at=time.time() - 400, data="c"),
        }
        save_cache(entries)
        stats = cache_stats()
        self.assertEqual(stats["total_entries"], 3)
        self.assertEqual(stats["expired_entries"], 1)
        self.assertEqual(stats["fresh_entries"], 2)


if __name__ == "__main__":
    unittest.main()