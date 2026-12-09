"""Unified Cache Manager for StockSense v0.4.

Provides thread-safe caching with TTL policies, stale-while-revalidate,
offline-first access, and cache statistics.
"""

from __future__ import annotations

import hashlib
import json
import logging
import os
import pickle
import threading
import time
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import Enum
from pathlib import Path
from typing import Any, Callable, Generic, TypeVar

from core.settings import Settings, get_settings


logger = logging.getLogger(__name__)

T = TypeVar("T")


class CachePolicy(Enum):
    """Cache behavior policies."""
    STRICT = "strict"           # Only serve fresh, error if stale
    STALE_WHILE_REVALIDATE = "stale_while_revalidate"  # Serve stale, refresh async
    OFFLINE_FIRST = "offline_first"  # Always serve cached, fetch opportunistically


@dataclass(slots=True)
class CacheEntry(Generic[T]):
    """A cached value with metadata."""
    value: T
    created_at: float
    expires_at: float
    access_count: int = 0
    last_accessed: float = field(default_factory=time.time)
    etag: str | None = None
    stale: bool = False
    
    def is_fresh(self) -> bool:
        """Check if entry is still fresh (not expired)."""
        return time.time() < self.expires_at
    
    def is_stale(self) -> bool:
        """Check if entry is stale (expired but within grace period)."""
        return time.time() >= self.expires_at
    
    def touch(self) -> None:
        """Update access metadata."""
        self.access_count += 1
        self.last_accessed = time.time()


@dataclass(slots=True)
class CacheStats:
    """Cache statistics."""
    hits: int = 0
    misses: int = 0
    evictions: int = 0
    errors: int = 0
    total_size_bytes: int = 0
    entry_count: int = 0
    
    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return self.hits / total if total > 0 else 0.0


class CacheBackend:
    """Abstract cache backend."""
    
    def get(self, key: str) -> CacheEntry | None:
        raise NotImplementedError
    
    def set(self, key: str, entry: CacheEntry) -> None:
        raise NotImplementedError
    
    def delete(self, key: str) -> bool:
        raise NotImplementedError
    
    def clear(self) -> None:
        raise NotImplementedError
    
    def keys(self) -> list[str]:
        raise NotImplementedError
    
    def stats(self) -> CacheStats:
        raise NotImplementedError


class MemoryCacheBackend(CacheBackend):
    """In-memory cache backend with LRU eviction."""
    
    def __init__(self, max_entries: int = 1000, max_size_mb: int = 50):
        self._cache: dict[str, CacheEntry] = {}
        self._lock = threading.RLock()
        self._max_entries = max_entries
        self._max_size_bytes = max_size_mb * 1024 * 1024
        self._stats = CacheStats()
        self._access_order: list[str] = []
    
    def _estimate_size(self, entry: CacheEntry) -> int:
        """Estimate entry size in bytes."""
        try:
            return len(pickle.dumps(entry.value))
        except Exception:
            return 1024  # default estimate
    
    def _evict_lru(self) -> None:
        """Evict least recently used entries until under limits."""
        while (len(self._cache) >= self._max_entries or 
               self._stats.total_size_bytes >= self._max_size_bytes):
            if not self._access_order:
                break
            lru_key = self._access_order.pop(0)
            if lru_key in self._cache:
                entry = self._cache.pop(lru_key)
                self._stats.total_size_bytes -= self._estimate_size(entry)
                self._stats.evictions += 1
                self._stats.entry_count -= 1
    
    def get(self, key: str) -> CacheEntry | None:
        with self._lock:
            entry = self._cache.get(key)
            if entry is None:
                self._stats.misses += 1
                return None
            
            entry.touch()
            
            # Update access order
            if key in self._access_order:
                self._access_order.remove(key)
            self._access_order.append(key)
            
            self._stats.hits += 1
            return entry
    
    def set(self, key: str, entry: CacheEntry) -> None:
        with self._lock:
            # Remove old if exists
            if key in self._cache:
                old_entry = self._cache[key]
                self._stats.total_size_bytes -= self._estimate_size(old_entry)
            
            self._evict_lru()
            
            self._cache[key] = entry
            self._access_order.append(key)
            self._stats.total_size_bytes += self._estimate_size(entry)
            self._stats.entry_count = len(self._cache)
    
    def delete(self, key: str) -> bool:
        with self._lock:
            if key in self._cache:
                entry = self._cache.pop(key)
                self._stats.total_size_bytes -= self._estimate_size(entry)
                self._stats.entry_count = len(self._cache)
                if key in self._access_order:
                    self._access_order.remove(key)
                return True
            return False
    
    def clear(self) -> None:
        with self._lock:
            self._cache.clear()
            self._access_order.clear()
            self._stats = CacheStats()
    
    def keys(self) -> list[str]:
        with self._lock:
            return list(self._cache.keys())
    
    def stats(self) -> CacheStats:
        with self._lock:
            return CacheStats(
                hits=self._stats.hits,
                misses=self._stats.misses,
                evictions=self._stats.evictions,
                errors=self._stats.errors,
                total_size_bytes=self._stats.total_size_bytes,
                entry_count=self._stats.entry_count,
            )


class DiskCacheBackend(CacheBackend):
    """Persistent disk cache backend using JSON/pickle."""
    
    def __init__(self, cache_dir: Path, max_entries: int = 5000, max_size_mb: int = 200):
        self._cache_dir = Path(cache_dir)
        self._cache_dir.mkdir(parents=True, exist_ok=True)
        self._max_entries = max_entries
        self._max_size_bytes = max_size_mb * 1024 * 1024
        self._lock = threading.RLock()
        self._index_file = self._cache_dir / "index.json"
        self._index: dict[str, dict] = {}
        self._stats = CacheStats()
        self._load_index()
    
    def _load_index(self) -> None:
        """Load index from disk."""
        try:
            if self._index_file.exists():
                with open(self._index_file, "r") as f:
                    self._index = json.load(f)
                self._stats.entry_count = len(self._index)
                # Calculate total size
                total = 0
                for meta in self._index.values():
                    total += meta.get("size_bytes", 0)
                self._stats.total_size_bytes = total
        except Exception as e:
            logger.warning(f"Failed to load cache index: {e}")
            self._index = {}
    
    def _save_index(self) -> None:
        """Save index to disk atomically."""
        try:
            temp_file = self._index_file.with_suffix(".tmp")
            with open(temp_file, "w") as f:
                json.dump(self._index, f)
            temp_file.replace(self._index_file)
        except Exception as e:
            logger.error(f"Failed to save cache index: {e}")
            self._stats.errors += 1
    
    def _entry_path(self, key: str) -> Path:
        """Get file path for cache entry."""
        # Use hash to avoid filesystem issues with long keys
        key_hash = hashlib.sha256(key.encode()).hexdigest()[:32]
        return self._cache_dir / f"{key_hash}.cache"
    
    def get(self, key: str) -> CacheEntry | None:
        with self._lock:
            meta = self._index.get(key)
            if not meta:
                self._stats.misses += 1
                return None
            
            path = self._entry_path(key)
            if not path.exists():
                # Orphaned index entry
                del self._index[key]
                self._save_index()
                self._stats.misses += 1
                return None
            
            try:
                with open(path, "rb") as f:
                    entry = pickle.load(f)
                
                entry.touch()
                
                # Update metadata
                meta["access_count"] = entry.access_count
                meta["last_accessed"] = entry.last_accessed
                self._save_index()
                
                self._stats.hits += 1
                return entry
            except Exception as e:
                logger.warning(f"Failed to load cache entry {key}: {e}")
                self._stats.errors += 1
                self.delete(key)
                return None
    
    def set(self, key: str, entry: CacheEntry) -> None:
        with self._lock:
            path = self._entry_path(key)
            
            # Estimate size
            try:
                size = len(pickle.dumps(entry.value))
            except Exception:
                size = 1024
            
            # Check size limit
            if self._stats.total_size_bytes + size > self._max_size_bytes:
                self._evict_lru()
            
            # Check entry limit
            if len(self._index) >= self._max_entries:
                self._evict_lru()
            
            try:
                # Write entry
                with open(path, "wb") as f:
                    pickle.dump(entry, f)
                
                # Update index
                self._index[key] = {
                    "created_at": entry.created_at,
                    "expires_at": entry.expires_at,
                    "access_count": entry.access_count,
                    "last_accessed": entry.last_accessed,
                    "etag": entry.etag,
                    "size_bytes": size,
                }
                self._save_index()
                
                self._stats.total_size_bytes += size
                self._stats.entry_count = len(self._index)
            except Exception as e:
                logger.error(f"Failed to write cache entry {key}: {e}")
                self._stats.errors += 1
    
    def _evict_lru(self) -> None:
        """Evict least recently used entries."""
        if not self._index:
            return
        
        # Sort by last_accessed
        sorted_keys = sorted(
            self._index.keys(),
            key=lambda k: self._index[k].get("last_accessed", 0)
        )
        
        # Evict oldest 10% or at least 1
        evict_count = max(1, len(sorted_keys) // 10)
        for key in sorted_keys[:evict_count]:
            self.delete(key)
    
    def delete(self, key: str) -> bool:
        with self._lock:
            if key not in self._index:
                return False
            
            meta = self._index[key]
            path = self._entry_path(key)
            
            try:
                if path.exists():
                    path.unlink()
            except Exception as e:
                logger.warning(f"Failed to delete cache file {path}: {e}")
            
            self._stats.total_size_bytes -= meta.get("size_bytes", 0)
            del self._index[key]
            self._save_index()
            self._stats.entry_count = len(self._index)
            return True
    
    def clear(self) -> None:
        with self._lock:
            for key in list(self._index.keys()):
                self.delete(key)
            self._stats = CacheStats()
    
    def keys(self) -> list[str]:
        with self._lock:
            return list(self._index.keys())
    
    def stats(self) -> CacheStats:
        with self._lock:
            return CacheStats(
                hits=self._stats.hits,
                misses=self._stats.misses,
                evictions=self._stats.evictions,
                errors=self._stats.errors,
                total_size_bytes=self._stats.total_size_bytes,
                entry_count=self._stats.entry_count,
            )


class UnifiedCache:
    """Unified cache manager with tiered storage and policies."""
    
    def __init__(self, settings: Settings | None = None):
        self._settings = settings or get_settings()
        
        # Tiered backends
        self._memory = MemoryCacheBackend(
            max_entries=self._settings.cache_max_memory_entries,
            max_size_mb=self._settings.cache_max_memory_mb,
        )
        self._disk = DiskCacheBackend(
            cache_dir=self._settings.cache_disk_cache_dir,
            max_entries=self._settings.cache_max_disk_entries,
            max_size_mb=self._settings.cache_max_disk_mb,
        )
        
        # Default TTLs by category (seconds)
        self._default_ttls = {
            "stock": self._settings.cache_ttl_stock_seconds,
            "news": self._settings.cache_ttl_news_seconds,
            "market": self._settings.cache_ttl_market_seconds,
            "analytics": 3600,  # 1 hour
            "search": 86400,    # 24 hours
        }
        
        # Grace period for stale-while-revalidate (seconds)
        self._stale_grace_period = self._settings.cache_stale_grace_seconds
        
        # Background refresh callbacks
        self._refresh_callbacks: dict[str, Callable[[], Any]] = {}
    
    def _make_key(self, category: str, *parts: str) -> str:
        """Create a cache key from category and parts."""
        return f"{category}:{':'.join(parts)}"
    
    def _get_ttl(self, category: str) -> int:
        """Get TTL for category."""
        return self._default_ttls.get(category, 300)
    
    def get(
        self,
        category: str,
        *key_parts: str,
        policy: CachePolicy = CachePolicy.STALE_WHILE_REVALIDATE,
    ) -> tuple[T | None, bool]:
        """Get value from cache.
        
        Returns:
            Tuple of (value, is_fresh). is_fresh is False if serving stale data.
        """
        key = self._make_key(category, *key_parts)
        
        # Try memory first
        entry = self._memory.get(key)
        if entry:
            if entry.is_fresh():
                return entry.value, True
            elif policy == CachePolicy.STALE_WHILE_REVALIDATE and not entry.stale:
                # Mark as stale and return
                entry.stale = True
                return entry.value, False
            elif policy == CachePolicy.OFFLINE_FIRST:
                return entry.value, False
        
        # Try disk
        entry = self._disk.get(key)
        if entry:
            if entry.is_fresh():
                # Promote to memory
                self._memory.set(key, entry)
                return entry.value, True
            elif policy in (CachePolicy.STALE_WHILE_REVALIDATE, CachePolicy.OFFLINE_FIRST):
                entry.stale = True
                # Promote to memory
                self._memory.set(key, entry)
                return entry.value, False
        
        return None, False
    
    def set(
        self,
        category: str,
        *key_parts: str,
        value: T,
        ttl: int | None = None,
        etag: str | None = None,
    ) -> None:
        """Set value in cache."""
        key = self._make_key(category, *key_parts)
        ttl = ttl or self._get_ttl(category)
        now = time.time()
        
        entry = CacheEntry(
            value=value,
            created_at=now,
            expires_at=now + ttl,
            etag=etag,
        )
        
        # Write to both tiers
        self._memory.set(key, entry)
        self._disk.set(key, entry)
    
    def delete(self, category: str, *key_parts: str) -> bool:
        """Delete value from cache."""
        key = self._make_key(category, *key_parts)
        mem_deleted = self._memory.delete(key)
        disk_deleted = self._disk.delete(key)
        return mem_deleted or disk_deleted
    
    def clear_category(self, category: str) -> int:
        """Clear all entries for a category."""
        prefix = f"{category}:"
        count = 0
        
        for key in self._memory.keys():
            if key.startswith(prefix):
                self._memory.delete(key)
                count += 1
        
        for key in self._disk.keys():
            if key.startswith(prefix):
                self._disk.delete(key)
                count += 1
        
        return count
    
    def clear_all(self) -> None:
        """Clear all caches."""
        self._memory.clear()
        self._disk.clear()
    
    def get_or_fetch(
        self,
        category: str,
        *key_parts: str,
        fetcher: Callable[[], T],
        policy: CachePolicy = CachePolicy.STALE_WHILE_REVALIDATE,
        ttl: int | None = None,
        background_refresh: bool = True,
    ) -> T:
        """Get from cache or fetch if missing/stale.
        
        This is the main entry point for cached operations.
        """
        value, is_fresh = self.get(category, *key_parts, policy=policy)
        
        if value is not None:
            if not is_fresh and background_refresh and policy == CachePolicy.STALE_WHILE_REVALIDATE:
                # Trigger background refresh
                self._schedule_background_refresh(category, key_parts, fetcher, ttl)
            return value
        
        # Cache miss - fetch fresh
        try:
            fresh_value = fetcher()
            self.set(category, *key_parts, value=fresh_value, ttl=ttl)
            return fresh_value
        except Exception as e:
            logger.error(f"Cache fetch failed for {category}:{key_parts}: {e}")
            raise
    
    def _schedule_background_refresh(
        self,
        category: str,
        key_parts: tuple[str, ...],
        fetcher: Callable[[], T],
        ttl: int | None,
    ) -> None:
        """Schedule a background refresh of stale data."""
        key = self._make_key(category, *key_parts)
        
        # Simple approach: spawn a thread
        def refresh():
            try:
                fresh_value = fetcher()
                self.set(category, *key_parts, value=fresh_value, ttl=ttl)
                logger.debug(f"Background refresh completed for {key}")
            except Exception as e:
                logger.warning(f"Background refresh failed for {key}: {e}")
        
        thread = threading.Thread(target=refresh, daemon=True)
        thread.start()
    
    def get_stats(self) -> dict[str, CacheStats]:
        """Get statistics for all cache tiers."""
        return {
            "memory": self._memory.stats(),
            "disk": self._disk.stats(),
        }
    
    def get_stats_summary(self) -> str:
        """Get human-readable stats summary."""
        stats = self.get_stats()
        mem = stats["memory"]
        disk = stats["disk"]
        
        total_hits = mem.hits + disk.hits
        total_misses = mem.misses + disk.misses
        total_entries = mem.entry_count + disk.entry_count
        total_size_mb = (mem.total_size_bytes + disk.total_size_bytes) / (1024 * 1024)
        
        return (
            f"Cache Stats:\n"
            f"  Memory: {mem.entry_count} entries, {mem.total_size_bytes/1024:.1f} KB, "
            f"hit rate: {mem.hit_rate:.1%}\n"
            f"  Disk: {disk.entry_count} entries, {disk.total_size_bytes/1024:.1f} KB, "
            f"hit rate: {disk.hit_rate:.1%}\n"
            f"  Total: {total_entries} entries, {total_size_mb:.1f} MB, "
            f"overall hit rate: {total_hits/(total_hits+total_misses):.1%}" if (total_hits+total_misses) > 0 else "  Total: 0 entries"
        )
    
    @contextmanager
    def offline_mode(self):
        """Context manager for offline-first mode."""
        old_policy = CachePolicy.STALE_WHILE_REVALIDATE
        # This would require threading local storage for full implementation
        # For now, just use OFFLINE_FIRST policy explicitly
        yield


# Global cache instance
_cache_instance: UnifiedCache | None = None
_cache_lock = threading.Lock()


def get_cache(settings: Settings | None = None) -> UnifiedCache:
    """Get or create the global cache instance."""
    global _cache_instance
    with _cache_lock:
        if _cache_instance is None:
            _cache_instance = UnifiedCache(settings)
        return _cache_instance


def invalidate_cache(category: str | None = None) -> None:
    """Invalidate cache entries."""
    cache = get_cache()
    if category:
        cache.clear_category(category)
    else:
        cache.clear_all()


# Convenience decorators
def cached(category: str, ttl: int | None = None, key_prefix: str = ""):
    """Decorator for caching function results.
    
    Usage:
        @cached("stock", ttl=300)
        def fetch_stock_data(ticker: str) -> StockInfo:
            ...
    """
    def decorator(func: Callable) -> Callable:
        def wrapper(*args, **kwargs):
            cache = get_cache()
            # Build key from function name and args
            key_parts = [key_prefix] if key_prefix else []
            key_parts.append(func.__name__)
            key_parts.extend(str(a) for a in args)
            key_parts.extend(f"{k}={v}" for k, v in sorted(kwargs.items()))
            
            def fetcher():
                return func(*args, **kwargs)
            
            return cache.get_or_fetch(category, *key_parts, fetcher=fetcher, ttl=ttl)
        return wrapper
    return decorator