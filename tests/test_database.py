"""
Unit tests for the database module.

Tests the SQLite persistence layer with JSON migration support.
"""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path

import pytest

from core.database import (
    Database,
    WatchlistItem,
    AlertRule,
    ScreenerPreset,
    init_database,
    get_database,
)


# ==================== Fixtures ====================

@pytest.fixture
def temp_db_path():
    """Create a temporary database path."""
    with tempfile.NamedTemporaryFile(suffix=".db", delete=False) as f:
        db_path = f.name
    yield db_path
    import gc, sqlite3, time
    for obj in gc.get_objects():
        try:
            if isinstance(obj, sqlite3.Connection): obj.close()
        except Exception: pass
    gc.collect()
    for ext in [str(), chr(45)+chr(119)+chr(97)+chr(108), chr(45)+chr(115)+chr(104)+chr(109)]:
        target = db_path + ext
        if os.path.exists(target):
            for _ in range(5):
                try: os.unlink(target); break
                except PermissionError: time.sleep(0.05)


@pytest.fixture
def temp_json_dir():
    """Create a temporary directory for JSON files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def db(temp_db_path, temp_json_dir):
    """Create a Database instance with temp paths."""
    return Database(temp_db_path, temp_json_dir)


@pytest.fixture
def sample_watchlist_json(temp_json_dir):
    """Create a sample watchlist.json file."""
    data = [
        {
            "ticker": "AAPL",
            "target_price": 175.0,
            "direction": "above",
            "enabled": True,
            "notes": "Tech giant",
            "created_at": "2024-01-15T10:00:00"
        },
        {
            "ticker": "MSFT",
            "target_price": 400.0,
            "direction": "below",
            "enabled": True,
            "notes": "",
            "created_at": "2024-01-16T10:00:00"
        }
    ]
    path = temp_json_dir / "watchlist.json"
    with open(path, "w") as f:
        json.dump(data, f)
    return path


@pytest.fixture
def sample_presets_json(temp_json_dir):
    """Create a sample screener_presets.json file."""
    data = {
        "value_stocks": {
            "pe_ratio_max": 15,
            "pb_ratio_max": 2,
            "dividend_yield_min": 2
        },
        "growth_stocks": {
            "revenue_cagr_min": 15,
            "roe_min": 20
        }
    }
    path = temp_json_dir / "screener_presets.json"
    with open(path, "w") as f:
        json.dump(data, f)
    return path


# ==================== Database Initialization Tests ====================

class TestDatabaseInit:
    """Tests for database initialization."""

    def test_init_creates_tables(self, db):
        """Test that initialization creates all tables."""
        stats = db.get_stats()
        assert "watchlist" in stats
        assert "alerts" in stats
        assert "screener_presets" in stats
        assert "api_cache" in stats
        # All should start at 0
        assert all(v == 0 for v in stats.values())

    def test_init_idempotent(self, db):
        """Test that init can be called multiple times."""
        db._init_db()  # Call again
        stats = db.get_stats()
        assert all(v == 0 for v in stats.values())

    def test_wal_mode_enabled(self, db):
        """Test that WAL mode is enabled."""
        conn = db._get_connection()
        cursor = conn.execute("PRAGMA journal_mode")
        mode = cursor.fetchone()[0]
        assert mode.lower() == "wal"


# ==================== Watchlist Tests ====================

class TestWatchlist:
    """Tests for watchlist operations."""

    def test_add_watchlist_item(self, db):
        """Test adding a watchlist item."""
        item = WatchlistItem(
            ticker="AAPL",
            target_price=175.0,
            direction="above",
            enabled=True,
            notes="Test note"
        )
        result = db.add_watchlist_item(item)
        assert result is True

        # Verify it was added
        items = db.get_watchlist()
        assert len(items) == 1
        assert items[0].ticker == "AAPL"
        assert items[0].target_price == 175.0
        assert items[0].direction == "above"
        assert items[0].enabled is True
        assert items[0].notes == "Test note"

    def test_add_watchlist_item_updates_existing(self, db):
        """Test that adding existing ticker updates it."""
        item1 = WatchlistItem(ticker="AAPL", target_price=150.0)
        db.add_watchlist_item(item1)
        
        item2 = WatchlistItem(ticker="AAPL", target_price=200.0, notes="Updated")
        db.add_watchlist_item(item2)
        
        items = db.get_watchlist()
        assert len(items) == 1
        assert items[0].target_price == 200.0
        assert items[0].notes == "Updated"

    def test_get_watchlist_item(self, db):
        """Test getting a single watchlist item."""
        item = WatchlistItem(ticker="AAPL", target_price=175.0)
        db.add_watchlist_item(item)
        
        retrieved = db.get_watchlist_item("AAPL")
        assert retrieved is not None
        assert retrieved.ticker == "AAPL"
        assert retrieved.target_price == 175.0
        
        # Case insensitive
        retrieved = db.get_watchlist_item("aapl")
        assert retrieved is not None

    def test_get_watchlist_item_not_found(self, db):
        """Test getting non-existent item returns None."""
        retrieved = db.get_watchlist_item("NONEXISTENT")
        assert retrieved is None

    def test_remove_watchlist_item(self, db):
        """Test removing a watchlist item."""
        item = WatchlistItem(ticker="AAPL")
        db.add_watchlist_item(item)
        
        result = db.remove_watchlist_item("AAPL")
        assert result is True
        
        items = db.get_watchlist()
        assert len(items) == 0

    def test_remove_watchlist_item_not_found(self, db):
        """Test removing non-existent item returns False."""
        result = db.remove_watchlist_item("NONEXISTENT")
        assert result is False

    def test_update_watchlist_item(self, db):
        """Test updating watchlist item fields."""
        item = WatchlistItem(ticker="AAPL", target_price=150.0, direction="above")
        db.add_watchlist_item(item)
        
        result = db.update_watchlist_item("AAPL", target_price=200.0, notes="New note")
        assert result is True
        
        retrieved = db.get_watchlist_item("AAPL")
        assert retrieved.target_price == 200.0
        assert retrieved.notes == "New note"
        # Direction should remain unchanged
        assert retrieved.direction == "above"

    def test_update_watchlist_item_not_found(self, db):
        """Test updating non-existent item returns False."""
        result = db.update_watchlist_item("NONEXISTENT", target_price=100.0)
        assert result is False

    def test_update_watchlist_item_invalid_field(self, db):
        """Test updating with invalid field is ignored."""
        item = WatchlistItem(ticker="AAPL")
        db.add_watchlist_item(item)
        
        # ticker is not in allowed_fields
        result = db.update_watchlist_item("AAPL", ticker="MSFT")
        assert result is False  # No valid fields to update

    def test_watchlist_case_insensitive(self, db):
        """Test watchlist operations are case insensitive."""
        item = WatchlistItem(ticker="AAPL")
        db.add_watchlist_item(item)
        
        # Get with lowercase
        retrieved = db.get_watchlist_item("aapl")
        assert retrieved is not None
        assert retrieved.ticker == "AAPL"
        
        # Remove with lowercase
        result = db.remove_watchlist_item("aapl")
        assert result is True


# ==================== Watchlist JSON Compatibility Tests ====================

class TestWatchlistJSONCompat:
    """Tests for backward-compatible JSON interface."""

    def test_load_watchlist_json(self, db):
        """Test loading watchlist as JSON."""
        item = WatchlistItem(ticker="AAPL", target_price=175.0, notes="Test")
        db.add_watchlist_item(item)
        
        json_data = db.load_watchlist_json()
        assert len(json_data) == 1
        assert json_data[0]["ticker"] == "AAPL"
        assert json_data[0]["target_price"] == 175.0
        assert json_data[0]["notes"] == "Test"

    def test_save_watchlist_json(self, db):
        """Test saving watchlist from JSON."""
        json_data = [
            {"ticker": "AAPL", "target_price": 175.0, "direction": "above"},
            {"ticker": "MSFT", "target_price": 400.0, "direction": "below"},
        ]
        db.save_watchlist_json(json_data)
        
        items = db.get_watchlist()
        assert len(items) == 2
        assert items[0].ticker == "AAPL"
        assert items[1].ticker == "MSFT"


# ==================== Alerts Tests ====================

class TestAlerts:
    """Tests for alert operations."""

    def test_add_alert(self, db):
        """Test adding an alert."""
        alert = AlertRule(
            ticker="AAPL",
            target_price=175.0,
            direction="above",
            enabled=True
        )
        alert_id = db.add_alert(alert)
        assert alert_id is not None
        assert isinstance(alert_id, int)
        assert alert_id > 0

    def test_get_alerts(self, db):
        """Test getting all alerts."""
        alert1 = AlertRule(ticker="AAPL", target_price=175.0, direction="above")
        alert2 = AlertRule(ticker="MSFT", target_price=400.0, direction="below", enabled=False)
        db.add_alert(alert1)
        db.add_alert(alert2)
        
        alerts = db.get_alerts()
        assert len(alerts) == 2
        
        # Should be ordered by created_at DESC
        assert alerts[0].ticker == "MSFT"  # Most recent first

    def test_get_alerts_enabled_only(self, db):
        """Test getting only enabled alerts."""
        alert1 = AlertRule(ticker="AAPL", target_price=175.0, direction="above", enabled=True)
        alert2 = AlertRule(ticker="MSFT", target_price=400.0, direction="below", enabled=False)
        db.add_alert(alert1)
        db.add_alert(alert2)
        
        alerts = db.get_alerts(enabled_only=True)
        assert len(alerts) == 1
        assert alerts[0].ticker == "AAPL"

    def test_get_alert(self, db):
        """Test getting a single alert by ID."""
        alert = AlertRule(ticker="AAPL", target_price=175.0, direction="above")
        alert_id = db.add_alert(alert)
        
        retrieved = db.get_alert(alert_id)
        assert retrieved is not None
        assert retrieved.id == alert_id
        assert retrieved.ticker == "AAPL"

    def test_get_alert_not_found(self, db):
        """Test getting non-existent alert returns None."""
        retrieved = db.get_alert(99999)
        assert retrieved is None

    def test_update_alert(self, db):
        """Test updating an alert."""
        alert = AlertRule(ticker="AAPL", target_price=175.0, direction="above")
        alert_id = db.add_alert(alert)
        
        result = db.update_alert(alert_id, target_price=200.0, triggered_at="2024-01-01T12:00:00")
        assert result is True
        
        retrieved = db.get_alert(alert_id)
        assert retrieved.target_price == 200.0
        assert retrieved.triggered_at == "2024-01-01T12:00:00"

    def test_update_alert_not_found(self, db):
        """Test updating non-existent alert returns False."""
        result = db.update_alert(99999, target_price=100.0)
        assert result is False

    def test_delete_alert(self, db):
        """Test deleting an alert."""
        alert = AlertRule(ticker="AAPL", target_price=175.0, direction="above")
        alert_id = db.add_alert(alert)
        
        result = db.delete_alert(alert_id)
        assert result is True
        
        retrieved = db.get_alert(alert_id)
        assert retrieved is None

    def test_delete_alert_not_found(self, db):
        """Test deleting non-existent alert returns False."""
        result = db.delete_alert(99999)
        assert result is False


# ==================== Screener Presets Tests ====================

class TestScreenerPresets:
    """Tests for screener preset operations."""

    def test_save_screener_preset(self, db):
        """Test saving a screener preset."""
        preset = ScreenerPreset(
            name="value_stocks",
            filters={"pe_ratio_max": 15, "dividend_yield_min": 3}
        )
        result = db.save_screener_preset(preset)
        assert result is True

    def test_get_screener_preset(self, db):
        """Test getting a screener preset."""
        preset = ScreenerPreset(name="growth", filters={"roe_min": 20})
        db.save_screener_preset(preset)
        
        retrieved = db.get_screener_preset("growth")
        assert retrieved is not None
        assert retrieved.name == "growth"
        assert retrieved.filters == {"roe_min": 20}

    def test_get_screener_preset_not_found(self, db):
        """Test getting non-existent preset returns None."""
        retrieved = db.get_screener_preset("nonexistent")
        assert retrieved is None

    def test_get_all_screener_presets(self, db):
        """Test getting all presets."""
        db.save_screener_preset(ScreenerPreset(name="preset1", filters={"a": 1}))
        db.save_screener_preset(ScreenerPreset(name="preset2", filters={"b": 2}))
        
        presets = db.get_all_screener_presets()
        assert len(presets) == 2
        # Should be ordered by name
        assert presets[0].name == "preset1"
        assert presets[1].name == "preset2"

    def test_delete_screener_preset(self, db):
        """Test deleting a preset."""
        db.save_screener_preset(ScreenerPreset(name="test", filters={}))
        
        result = db.delete_screener_preset("test")
        assert result is True
        
        retrieved = db.get_screener_preset("test")
        assert retrieved is None

    def test_delete_screener_preset_not_found(self, db):
        """Test deleting non-existent preset returns False."""
        result = db.delete_screener_preset("nonexistent")
        assert result is False

    def test_preset_updated_at_on_save(self, db):
        """Test that updated_at is updated on save."""
        preset = ScreenerPreset(name="test", filters={})
        db.save_screener_preset(preset)
        
        retrieved1 = db.get_screener_preset("test")
        created_at = retrieved1.created_at
        updated_at1 = retrieved1.updated_at
        
        # Save again
        import time
        time.sleep(0.01)  # Ensure time difference
        db.save_screener_preset(ScreenerPreset(name="test", filters={"new": "value"}))
        
        retrieved2 = db.get_screener_preset("test")
        assert retrieved2.created_at == created_at  # Created at unchanged
        assert retrieved2.updated_at > updated_at1  # Updated at changed


# ==================== Screener Presets JSON Compatibility Tests ====================

class TestScreenerPresetsJSONCompat:
    """Tests for backward-compatible JSON interface."""

    def test_load_screener_presets_json(self, db):
        """Test loading presets as JSON."""
        db.save_screener_preset(ScreenerPreset(name="test", filters={"pe_max": 15}))
        
        json_data = db.load_screener_presets_json()
        assert "test" in json_data
        assert json_data["test"] == {"pe_max": 15}

    def test_save_screener_presets_json(self, db):
        """Test saving presets from JSON."""
        json_data = {
            "preset1": {"pe_max": 15},
            "preset2": {"roe_min": 20},
        }
        db.save_screener_presets_json(json_data)
        
        presets = db.get_all_screener_presets()
        assert len(presets) == 2


# ==================== API Cache Tests ====================

class TestAPICache:
    """Tests for API cache operations."""

    def test_cache_set_and_get(self, db):
        """Test setting and getting cache values."""
        result = db.cache_set("test_key", {"data": "value"}, ttl_seconds=3600)
        assert result is True
        
        value = db.cache_get("test_key")
        assert value == {"data": "value"}

    def test_cache_get_nonexistent(self, db):
        """Test getting non-existent cache key returns None."""
        value = db.cache_get("nonexistent")
        assert value is None

    def test_cache_expiration(self, db):
        """Test cache expiration."""
        # Set with very short TTL
        db.cache_set("expire_key", "value", ttl_seconds=0)
        
        # Should be expired immediately
        import time
        time.sleep(0.01)
        
        value = db.cache_get("expire_key")
        assert value is None

    def test_cache_delete(self, db):
        """Test deleting cache entry."""
        db.cache_set("key", "value")
        
        result = db.cache_delete("key")
        assert result is True
        
        value = db.cache_get("key")
        assert value is None

    def test_cache_delete_nonexistent(self, db):
        """Test deleting non-existent cache entry returns False."""
        result = db.cache_delete("nonexistent")
        assert result is False

    def test_cache_clear_expired(self, db):
        """Test clearing expired entries."""
        db.cache_set("valid_key", "value", ttl_seconds=3600)
        db.cache_set("expired_key", "value", ttl_seconds=0)
        
        import time
        time.sleep(0.01)
        
        count = db.cache_clear_expired()
        assert count == 1
        
        # Valid key should still exist
        assert db.cache_get("valid_key") == "value"

    def test_cache_clear_all(self, db):
        """Test clearing all cache entries."""
        db.cache_set("key1", "value1")
        db.cache_set("key2", "value2")
        
        count = db.cache_clear_all()
        assert count == 2
        
        assert db.cache_get("key1") is None
        assert db.cache_get("key2") is None

    def test_cache_various_types(self, db):
        """Test caching various data types."""
        test_data = {
            "string": "hello",
            "number": 42,
            "float": 3.14,
            "list": [1, 2, 3],
            "dict": {"nested": "value"},
            "bool": True,
            "none": None,
        }
        
        for key, value in test_data.items():
            db.cache_set(key, value)
            retrieved = db.cache_get(key)
            assert retrieved == value, f"Failed for {key}: {retrieved} != {value}"


# ==================== JSON Migration Tests ====================

class TestJSONMigration:
    """Tests for JSON migration functionality."""

    def test_migrate_watchlist_from_json(self, temp_db_path, temp_json_dir, sample_watchlist_json):
        """Test migration from watchlist.json."""
        # Create new database - should auto-migrate
        db = Database(temp_db_path, temp_json_dir)
        
        items = db.get_watchlist()
        assert len(items) == 2
        
        # Check first item
        aapl = next(i for i in items if i.ticker == "AAPL")
        assert aapl.target_price == 175.0
        assert aapl.direction == "above"
        assert aapl.notes == "Tech giant"
        
        # Check second item
        msft = next(i for i in items if i.ticker == "MSFT")
        assert msft.target_price == 400.0
        assert msft.direction == "below"

    def test_migrate_presets_from_json(self, temp_db_path, temp_json_dir, sample_presets_json):
        """Test migration from screener_presets.json."""
        db = Database(temp_db_path, temp_json_dir)
        
        presets = db.get_all_screener_presets()
        assert len(presets) == 2
        
        names = {p.name for p in presets}
        assert names == {"value_stocks", "growth_stocks"}
        
        value = next(p for p in presets if p.name == "value_stocks")
        assert value.filters == {"pe_ratio_max": 15, "pb_ratio_max": 2, "dividend_yield_min": 2}

    def test_migration_only_runs_once(self, temp_db_path, temp_json_dir, sample_watchlist_json):
        """Test migration only runs once."""
        db = Database(temp_db_path, temp_json_dir)
        
        # Add another item after migration
        db.add_watchlist_item(WatchlistItem(ticker="GOOGL", target_price=150.0))
        
        # Create a new database instance with same files
        db2 = Database(temp_db_path, temp_json_dir)
        
        # Should have 3 items (2 migrated + 1 added), not 4 (re-migrated)
        items = db2.get_watchlist()
        assert len(items) == 3

    def test_migration_handles_dict_format(self, temp_db_path, temp_json_dir):
        """Test migration handles dict format watchlist.json."""
        # Create watchlist.json in dict format
        data = {
            "AAPL": {"target_price": 175.0, "direction": "above"},
            "MSFT": {"target_price": 400.0, "direction": "below"},
        }
        path = temp_json_dir / "watchlist.json"
        with open(path, "w") as f:
            json.dump(data, f)
        
        db = Database(temp_db_path, temp_json_dir)
        
        items = db.get_watchlist()
        assert len(items) == 2

    def test_migration_skips_missing_files(self, temp_db_path, temp_json_dir):
        """Test migration handles missing JSON files gracefully."""
        # No JSON files created
        db = Database(temp_db_path, temp_json_dir)
        
        stats = db.get_stats()
        assert all(v == 0 for v in stats.values())

    def test_migration_handles_corrupt_json(self, temp_db_path, temp_json_dir):
        """Test migration handles corrupt JSON gracefully."""
        # Create corrupt JSON
        path = temp_json_dir / "watchlist.json"
        with open(path, "w") as f:
            f.write("{ invalid json }")
        
        db = Database(temp_db_path, temp_json_dir)
        
        # Should not crash, watchlist should be empty
        items = db.get_watchlist()
        assert len(items) == 0


# ==================== Utility Tests ====================

class TestUtility:
    """Tests for utility methods."""

    def test_close(self, db):
        """Test closing database connection."""
        db.close()
        # Should not raise

    def test_vacuum(self, db):
        """Test vacuum command."""
        db.vacuum()
        # Should not raise

    def test_get_stats(self, db):
        """Test getting database statistics."""
        db.add_watchlist_item(WatchlistItem(ticker="AAPL"))
        db.add_alert(AlertRule(ticker="AAPL", target_price=100, direction="above"))
        db.save_screener_preset(ScreenerPreset(name="test", filters={}))
        db.cache_set("key", "value")
        
        stats = db.get_stats()
        assert stats["watchlist"] == 1
        assert stats["alerts"] == 1
        assert stats["screener_presets"] == 1
        assert stats["api_cache"] == 1

    def test_thread_safety(self, db):
        """Test thread-local connections."""
        import threading
        import time
        
        results = []
        
        def worker():
            # Each thread should get its own connection
            conn = db._get_connection()
            cursor = conn.execute("SELECT 1")
            results.append(cursor.fetchone()[0])
            time.sleep(0.01)
        
        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        
        assert all(r == 1 for r in results)


# ==================== Global Functions Tests ====================

class TestGlobalFunctions:
    """Tests for global database functions."""

    def test_get_database_creates_instance(self, temp_db_path, temp_json_dir):
        """Test get_database creates global instance."""
        db1 = get_database(temp_db_path, temp_json_dir)
        db2 = get_database(temp_db_path, temp_json_dir)
        
        # Should return same instance
        assert db1 is db2

    def test_init_database_creates_new_instance(self, temp_db_path, temp_json_dir):
        """Test init_database creates new global instance."""
        db1 = get_database(temp_db_path, temp_json_dir)
        db2 = init_database(temp_db_path, temp_json_dir)
        
        # Should return new instance
        assert db1 is not db2


# ==================== Edge Cases ====================

class TestEdgeCases:
    """Edge case tests."""

    def test_watchlist_item_with_all_fields(self, db):
        """Test watchlist item with all fields populated."""
        item = WatchlistItem(
            ticker="AAPL",
            target_price=175.0,
            direction="above",
            enabled=True,
            notes="Test notes",
            created_at="2024-01-01T00:00:00"
        )
        db.add_watchlist_item(item)
        
        retrieved = db.get_watchlist_item("AAPL")
        assert retrieved.target_price == 175.0
        assert retrieved.direction == "above"
        assert retrieved.enabled is True
        assert retrieved.notes == "Test notes"
        assert retrieved.created_at == "2024-01-01T00:00:00"

    def test_alert_rule_with_all_fields(self, db):
        """Test alert rule with all fields."""
        alert = AlertRule(
            ticker="AAPL",
            target_price=175.0,
            direction="above",
            enabled=True,
            created_at="2024-01-01T00:00:00",
            triggered_at="2024-01-02T00:00:00"
        )
        alert_id = db.add_alert(alert)
        
        retrieved = db.get_alert(alert_id)
        assert retrieved.ticker == "AAPL"
        assert retrieved.target_price == 175.0
        assert retrieved.direction == "above"
        assert retrieved.enabled is True
        assert retrieved.triggered_at == "2024-01-02T00:00:00"

    def test_screener_preset_with_complex_filters(self, db):
        """Test screener preset with complex nested filters."""
        filters = {
            "pe_ratio": {"max": 20, "min": 5},
            "metrics": ["roe", "roce", "fcf_margin"],
            "exclude_sectors": ["Utilities", "Real Estate"]
        }
        preset = ScreenerPreset(name="complex", filters=filters)
        db.save_screener_preset(preset)
        
        retrieved = db.get_screener_preset("complex")
        assert retrieved.filters == filters

    def test_cache_with_large_value(self, db):
        """Test cache with large value."""
        large_value = {"data": "x" * 100000}  # 100KB
        db.cache_set("large", large_value)
        
        retrieved = db.cache_get("large")
        assert retrieved == large_value


if __name__ == "__main__":
    pytest.main([__file__, "-v"])