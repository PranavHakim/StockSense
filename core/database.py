"""
SQLite persistence layer for StockSense with JSON migration support.

Provides lightweight SQLite storage for watchlist, alerts, screener presets,
and API cache with TTL expiration. Automatically migrates from legacy JSON files.
"""

from __future__ import annotations

import json
import logging
import os
import sqlite3
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from datetime import datetime
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


@dataclass
class WatchlistItem:
    """Watchlist entry."""
    ticker: str
    target_price: float | None = None
    direction: str | None = None  # "above" or "below"
    enabled: bool = True
    notes: str = ""
    created_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> WatchlistItem:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class AlertRule:
    """Price alert rule."""
    id: int | None = None
    ticker: str = ""
    target_price: float = 0.0
    direction: str = "above"  # "above" or "below"
    enabled: bool = True
    created_at: str = ""
    triggered_at: str | None = None


@dataclass
class ScreenerPreset:
    """Screener preset configuration."""
    name: str
    filters: dict[str, Any]
    created_at: str = ""
    updated_at: str = ""


@dataclass
class CacheEntry:
    """API cache entry with TTL."""
    key: str
    value: str  # JSON serialized
    expires_at: float  # Unix timestamp
    created_at: float


# Database schema
SCHEMA = """
-- Watchlist table
CREATE TABLE IF NOT EXISTS watchlist (
    ticker TEXT PRIMARY KEY,
    target_price REAL,
    direction TEXT,
    enabled INTEGER DEFAULT 1,
    notes TEXT DEFAULT '',
    created_at TEXT NOT NULL
);

-- Alerts table
CREATE TABLE IF NOT EXISTS alerts (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ticker TEXT NOT NULL,
    target_price REAL NOT NULL,
    direction TEXT NOT NULL,
    enabled INTEGER DEFAULT 1,
    created_at TEXT NOT NULL,
    triggered_at TEXT
);

-- Screener presets table
CREATE TABLE IF NOT EXISTS screener_presets (
    name TEXT PRIMARY KEY,
    filters TEXT NOT NULL,  -- JSON
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

-- API cache table with TTL
CREATE TABLE IF NOT EXISTS api_cache (
    key TEXT PRIMARY KEY,
    value TEXT NOT NULL,  -- JSON serialized
    expires_at REAL NOT NULL,  -- Unix timestamp
    created_at REAL NOT NULL
);

-- Index for cache cleanup
CREATE INDEX IF NOT EXISTS idx_api_cache_expires ON api_cache(expires_at);
"""


class Database:
    """
    SQLite database manager with automatic JSON migration.
    
    Thread-safe with connection pooling via thread-local storage.
    """

    def __init__(self, db_path: str | Path = "stocksense.db", json_dir: str | Path = "."):
        """
        Initialize database.
        
        Args:
            db_path: Path to SQLite database file
            json_dir: Directory containing legacy JSON files for migration
        """
        self.db_path = Path(db_path)
        self.json_dir = Path(json_dir)
        self._local = threading.local()
        self._migration_done = False
        self._init_db()

    def _get_connection(self) -> sqlite3.Connection:
        """Get thread-local database connection."""
        if not hasattr(self._local, 'conn') or self._local.conn is None:
            self._local.conn = sqlite3.connect(
                self.db_path,
                check_same_thread=False,
                timeout=30.0
            )
            self._local.conn.row_factory = sqlite3.Row
            # Enable WAL mode for better concurrency
            self._local.conn.execute("PRAGMA journal_mode=WAL")
            self._local.conn.execute("PRAGMA busy_timeout=5000")
        return self._local.conn

    @contextmanager
    def transaction(self):
        """Context manager for database transactions."""
        conn = self._get_connection()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise

    def _init_db(self) -> None:
        """Initialize database schema and run migration if needed."""
        with self.transaction() as conn:
            conn.executescript(SCHEMA)
        
        # Run one-time migration from JSON files
        if not self._migration_done:
            self._migrate_from_json()
            self._migration_done = True

    def _migrate_from_json(self) -> None:
        """Migrate data from legacy JSON files to SQLite."""
        migrated_any = False

        # Migrate watchlist.json
        watchlist_path = self.json_dir / "watchlist.json"
        if watchlist_path.exists():
            try:
                with open(watchlist_path, 'r') as f:
                    data = json.load(f)
                
                if isinstance(data, list):
                    for item in data:
                        self.add_watchlist_item(WatchlistItem.from_dict(item))
                elif isinstance(data, dict):
                    for ticker, config in data.items():
                        item = WatchlistItem(
                            ticker=ticker,
                            target_price=config.get("target_price"),
                            direction=config.get("direction"),
                            enabled=config.get("enabled", True),
                            notes=config.get("notes", ""),
                            created_at=config.get("created_at", datetime.now().isoformat())
                        )
                        self.add_watchlist_item(item)
                
                logger.info(f"Migrated watchlist from {watchlist_path}")
                migrated_any = True
            except Exception as e:
                logger.warning(f"Failed to migrate watchlist.json: {e}")

        # Migrate screener_presets.json
        presets_path = self.json_dir / "screener_presets.json"
        if presets_path.exists():
            try:
                with open(presets_path, 'r') as f:
                    data = json.load(f)
                
                if isinstance(data, dict):
                    for name, filters in data.items():
                        preset = ScreenerPreset(
                            name=name,
                            filters=filters,
                            created_at=datetime.now().isoformat(),
                            updated_at=datetime.now().isoformat()
                        )
                        self.save_screener_preset(preset)
                
                logger.info(f"Migrated screener presets from {presets_path}")
                migrated_any = True
            except Exception as e:
                logger.warning(f"Failed to migrate screener_presets.json: {e}")

        if migrated_any:
            logger.info("JSON migration completed successfully")

    # ==================== Watchlist Operations ====================

    def add_watchlist_item(self, item: WatchlistItem) -> bool:
        """Add or update a watchlist item."""
        if not item.created_at:
            item.created_at = datetime.now().isoformat()

        with self.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO watchlist (ticker, target_price, direction, enabled, notes, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (item.ticker.upper(), item.target_price, item.direction, 
                  1 if item.enabled else 0, item.notes, item.created_at))
        return True

    def get_watchlist(self) -> list[WatchlistItem]:
        """Get all watchlist items."""
        with self.transaction() as conn:
            cursor = conn.execute("SELECT * FROM watchlist ORDER BY ticker")
            return [WatchlistItem(
                ticker=row["ticker"],
                target_price=row["target_price"],
                direction=row["direction"],
                enabled=bool(row["enabled"]),
                notes=row["notes"],
                created_at=row["created_at"]
            ) for row in cursor.fetchall()]

    def get_watchlist_item(self, ticker: str) -> WatchlistItem | None:
        """Get a single watchlist item."""
        with self.transaction() as conn:
            cursor = conn.execute("SELECT * FROM watchlist WHERE ticker = ?", (ticker.upper(),))
            row = cursor.fetchone()
            if row:
                return WatchlistItem(
                    ticker=row["ticker"],
                    target_price=row["target_price"],
                    direction=row["direction"],
                    enabled=bool(row["enabled"]),
                    notes=row["notes"],
                    created_at=row["created_at"]
                )
        return None

    def remove_watchlist_item(self, ticker: str) -> bool:
        """Remove a watchlist item."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM watchlist WHERE ticker = ?", (ticker.upper(),))
            return cursor.rowcount > 0

    def update_watchlist_item(self, item_ticker: str, **kwargs) -> bool:
        """Update specific fields of a watchlist item."""
        allowed_fields = {"target_price", "direction", "enabled", "notes"}
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}
        if not updates:
            return False

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [item_ticker.upper()]

        with self.transaction() as conn:
            cursor = conn.execute(f"UPDATE watchlist SET {set_clause} WHERE ticker = ?", values)
            return cursor.rowcount > 0

    # Backward-compatible JSON interface
    def load_watchlist_json(self) -> list[dict]:
        """Load watchlist as JSON-compatible list (backward compatibility)."""
        items = self.get_watchlist()
        return [item.to_dict() for item in items]

    def save_watchlist_json(self, items: list[dict]) -> None:
        """Save watchlist from JSON-compatible list (backward compatibility)."""
        for item_dict in items:
            self.add_watchlist_item(WatchlistItem.from_dict(item_dict))

    # ==================== Alerts Operations ====================

    def add_alert(self, alert: AlertRule) -> int:
        """Add a new alert rule. Returns alert ID."""
        if not alert.created_at:
            alert.created_at = datetime.now().isoformat()

        with self.transaction() as conn:
            cursor = conn.execute("""
                INSERT INTO alerts (ticker, target_price, direction, enabled, created_at, triggered_at)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (alert.ticker.upper(), alert.target_price, alert.direction,
                  1 if alert.enabled else 0, alert.created_at, alert.triggered_at))
            return cursor.lastrowid

    def get_alerts(self, enabled_only: bool = False) -> list[AlertRule]:
        """Get all alert rules."""
        query = "SELECT * FROM alerts ORDER BY created_at DESC, id DESC"
        params = ()
        if enabled_only:
            query = "SELECT * FROM alerts WHERE enabled = 1 ORDER BY created_at DESC, id DESC"

        with self.transaction() as conn:
            cursor = conn.execute(query, params)
            return [AlertRule(
                id=row["id"],
                ticker=row["ticker"],
                target_price=row["target_price"],
                direction=row["direction"],
                enabled=bool(row["enabled"]),
                created_at=row["created_at"],
                triggered_at=row["triggered_at"]
            ) for row in cursor.fetchall()]

    def get_alert(self, alert_id: int) -> AlertRule | None:
        """Get a single alert by ID."""
        with self.transaction() as conn:
            cursor = conn.execute("SELECT * FROM alerts WHERE id = ?", (alert_id,))
            row = cursor.fetchone()
            if row:
                return AlertRule(
                    id=row["id"],
                    ticker=row["ticker"],
                    target_price=row["target_price"],
                    direction=row["direction"],
                    enabled=bool(row["enabled"]),
                    created_at=row["created_at"],
                    triggered_at=row["triggered_at"]
                )
        return None

    def update_alert(self, alert_id: int, **kwargs) -> bool:
        """Update an alert rule."""
        allowed_fields = {"target_price", "direction", "enabled", "triggered_at"}
        updates = {k: v for k, v in kwargs.items() if k in allowed_fields}
        if not updates:
            return False

        set_clause = ", ".join(f"{k} = ?" for k in updates)
        values = list(updates.values()) + [alert_id]

        with self.transaction() as conn:
            cursor = conn.execute(f"UPDATE alerts SET {set_clause} WHERE id = ?", values)
            return cursor.rowcount > 0

    def delete_alert(self, alert_id: int) -> bool:
        """Delete an alert rule."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM alerts WHERE id = ?", (alert_id,))
            return cursor.rowcount > 0

    # ==================== Screener Presets Operations ====================

    def save_screener_preset(self, preset: ScreenerPreset) -> bool:
        """Save or update a screener preset."""
        now = datetime.now().isoformat()
        existing = self.get_screener_preset(preset.name)
        if existing is not None:
            preset.created_at = existing.created_at
        elif not preset.created_at:
            preset.created_at = now
        preset.updated_at = now

        with self.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO screener_presets (name, filters, created_at, updated_at)
                VALUES (?, ?, ?, ?)
            """, (preset.name, json.dumps(preset.filters), preset.created_at, preset.updated_at))
        return True

    def get_screener_preset(self, name: str) -> ScreenerPreset | None:
        """Get a screener preset by name."""
        with self.transaction() as conn:
            cursor = conn.execute("SELECT * FROM screener_presets WHERE name = ?", (name,))
            row = cursor.fetchone()
            if row:
                return ScreenerPreset(
                    name=row["name"],
                    filters=json.loads(row["filters"]),
                    created_at=row["created_at"],
                    updated_at=row["updated_at"]
                )
        return None

    def get_all_screener_presets(self) -> list[ScreenerPreset]:
        """Get all screener presets."""
        with self.transaction() as conn:
            cursor = conn.execute("SELECT * FROM screener_presets ORDER BY name")
            return [ScreenerPreset(
                name=row["name"],
                filters=json.loads(row["filters"]),
                created_at=row["created_at"],
                updated_at=row["updated_at"]
            ) for row in cursor.fetchall()]

    def delete_screener_preset(self, name: str) -> bool:
        """Delete a screener preset."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM screener_presets WHERE name = ?", (name,))
            return cursor.rowcount > 0

    # Backward-compatible JSON interface
    def load_screener_presets_json(self) -> dict[str, dict]:
        """Load screener presets as JSON-compatible dict (backward compatibility)."""
        presets = self.get_all_screener_presets()
        return {p.name: p.filters for p in presets}

    def save_screener_presets_json(self, presets: dict[str, dict]) -> None:
        """Save screener presets from JSON-compatible dict (backward compatibility)."""
        for name, filters in presets.items():
            self.save_screener_preset(ScreenerPreset(name=name, filters=filters))

    # ==================== API Cache Operations ====================

    def cache_set(self, key: str, value: Any, ttl_seconds: int = 3600) -> bool:
        """Store a value in cache with TTL."""
        expires_at = time.time() + ttl_seconds
        created_at = time.time()
        json_value = json.dumps(value)

        with self.transaction() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO api_cache (key, value, expires_at, created_at)
                VALUES (?, ?, ?, ?)
            """, (key, json_value, expires_at, created_at))
        return True

    def cache_get(self, key: str) -> Any | None:
        """Get a value from cache if not expired."""
        with self.transaction() as conn:
            cursor = conn.execute(
                "SELECT value, expires_at FROM api_cache WHERE key = ?", (key,)
            )
            row = cursor.fetchone()
            if row and row["expires_at"] > time.time():
                return json.loads(row["value"])
            elif row:
                # Expired - delete it
                conn.execute("DELETE FROM api_cache WHERE key = ?", (key,))
        return None

    def cache_delete(self, key: str) -> bool:
        """Delete a cache entry."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM api_cache WHERE key = ?", (key,))
            return cursor.rowcount > 0

    def cache_clear_expired(self) -> int:
        """Remove all expired cache entries. Returns count removed."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM api_cache WHERE expires_at <= ?", (time.time(),))
            return cursor.rowcount

    def cache_clear_all(self) -> int:
        """Clear all cache entries. Returns count removed."""
        with self.transaction() as conn:
            cursor = conn.execute("DELETE FROM api_cache")
            return cursor.rowcount

    # ==================== Utility ====================

    def close(self) -> None:
        """Close database connection for current thread."""
        if hasattr(self._local, 'conn') and self._local.conn:
            self._local.conn.close()
            self._local.conn = None

    def vacuum(self) -> None:
        """Run VACUUM to reclaim space."""
        with self.transaction() as conn:
            conn.execute("VACUUM")

    def get_stats(self) -> dict[str, int]:
        """Get database statistics."""
        with self.transaction() as conn:
            stats = {}
            for table in ["watchlist", "alerts", "screener_presets", "api_cache"]:
                cursor = conn.execute(f"SELECT COUNT(*) as cnt FROM {table}")
                stats[table] = cursor.fetchone()["cnt"]
            return stats


# Global database instance
_db_instance: Database | None = None


def get_database(db_path: str | Path = "stocksense.db", json_dir: str | Path = ".") -> Database:
    """Get or create the global database instance."""
    global _db_instance
    if _db_instance is None:
        _db_instance = Database(db_path, json_dir)
    return _db_instance


def init_database(db_path: str | Path = "stocksense.db", json_dir: str | Path = ".") -> Database:
    """Initialize the global database instance."""
    global _db_instance
    _db_instance = Database(db_path, json_dir)
    return _db_instance