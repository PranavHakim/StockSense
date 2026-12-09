"""Screener filter preset persistence for StockSense v0.6.

Provides atomic JSON persistence for ScreenerCriteria presets with
corrupted-file recovery. Follows the same patterns as watchlist and alerts storage.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Any

from utils.paths import writable_dir


SCREENER_DIR_NAME = "data"
SCREENER_FILE_NAME = "screener_presets.json"

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class ScreenerCriteria:
    """Screener filter criteria that can be saved as a preset.

    Immutable after creation. Use replace() or new instance for modifications.
    """
    name: str = "Custom"
    exchange: str = "ALL"          # ALL, NSE, BSE, US
    sector: str | None = None
    min_pe: float | None = None
    max_pe: float | None = None
    min_roe: float | None = None
    min_market_cap: float | None = None
    max_market_cap: float | None = None
    max_rsi: float | None = None
    min_rsi: float | None = None
    trend_regime: str | None = None  # BULLISH, BEARISH, SIDEWAYS, or None
    limit: int = 25

    def to_dict(self) -> dict[str, Any]:
        """Serialize to a plain dict for JSON persistence."""
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "ScreenerCriteria":
        """Deserialize from a plain dict, normalizing text fields."""
        return cls(
            name=str(data.get("name", "Custom")).strip() or "Custom",
            exchange=str(data.get("exchange", "ALL")).strip().upper(),
            sector=(str(data["sector"]).strip() if data.get("sector") else None),
            min_pe=_safe_float(data.get("min_pe")),
            max_pe=_safe_float(data.get("max_pe")),
            min_roe=_safe_float(data.get("min_roe")),
            min_market_cap=_safe_float(data.get("min_market_cap")),
            max_market_cap=_safe_float(data.get("max_market_cap")),
            max_rsi=_safe_float(data.get("max_rsi")),
            min_rsi=_safe_float(data.get("min_rsi")),
            trend_regime=(str(data["trend_regime"]).strip().upper() if data.get("trend_regime") else None),
            limit=int(data.get("limit", 25)) if data.get("limit") else 25,
        )


def _safe_float(value: Any) -> float | None:
    """Safely convert a value to float, returning None on failure."""
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (ValueError, TypeError):
        return None


def screener_presets_file() -> Path:
    """Return the path to the screener presets JSON in the writable app-data dir.

    Uses :func:`utils.paths.writable_dir` so packed runs write beside the
    executable rather than into read-only bundled resources.
    """
    return writable_dir(SCREENER_DIR_NAME) / SCREENER_FILE_NAME


def load_screener_presets(path: str | Path | None = None) -> list[ScreenerCriteria]:
    """Load screener presets from disk.

    A missing file, empty file, or malformed JSON all fail gracefully and
    return an empty list rather than crashing the application.

    Args:
        path: Optional override path for testing.

    Returns:
        List of ScreenerCriteria objects.
    """
    file_path = Path(path) if path else screener_presets_file()

    try:
        if not file_path.exists():
            return []

        content = file_path.read_text(encoding="utf-8").strip()
        if not content:
            return []

        data = json.loads(content)
        if not isinstance(data, list):
            logger.warning("Screener presets file does not contain a list, resetting")
            return []

        presets = []
        for item in data:
            if isinstance(item, dict):
                try:
                    presets.append(ScreenerCriteria.from_dict(item))
                except Exception as e:
                    logger.warning("Failed to parse screener preset: %s", e)
                    continue
        return presets

    except json.JSONDecodeError as e:
        logger.error("Corrupted screener presets file (%s), returning empty list", e)
        return []
    except OSError as e:
        logger.error("Failed to read screener presets: %s", e)
        return []


def save_screener_presets(presets: list[ScreenerCriteria], path: str | Path | None = None) -> bool:
    """Save screener presets to disk atomically.

    Uses a temporary file + os.replace for atomicity on POSIX and Windows.

    Args:
        presets: List of ScreenerCriteria to persist.
        path: Optional override path for testing.

    Returns:
        True on success, False on failure.
    """
    file_path = Path(path) if path else screener_presets_file()

    # Ensure parent directory exists
    try:
        file_path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        logger.error("Failed to create screener presets directory: %s", e)
        return False

    # Serialize
    try:
        data = [p.to_dict() for p in presets]
        json_text = json.dumps(data, indent=2, ensure_ascii=False)
    except Exception as e:
        logger.error("Failed to serialize screener presets: %s", e)
        return False

    # Atomic write: write to temp file, then replace
    try:
        with tempfile.NamedTemporaryFile(
            mode="w",
            encoding="utf-8",
            dir=file_path.parent,
            delete=False,
            suffix=".tmp",
        ) as tmp:
            tmp.write(json_text)
            tmp_path = Path(tmp.name)

        # Atomic replace (POSIX) or best-effort on Windows
        try:
            os.replace(tmp_path, file_path)
        except OSError:
            # Fallback for Windows if os.replace fails
            try:
                if file_path.exists():
                    file_path.unlink()
                tmp_path.rename(file_path)
            except OSError as e:
                logger.error("Failed to replace screener presets file: %s", e)
                if tmp_path.exists():
                    tmp_path.unlink(missing_ok=True)
                return False

        return True

    except OSError as e:
        logger.error("Failed to write screener presets temp file: %s", e)
        return False


def add_screener_preset(criteria: ScreenerCriteria, path: str | Path | None = None) -> bool:
    """Add a new screener preset, replacing any with the same name.

    Args:
        criteria: ScreenerCriteria to add.
        path: Optional override path for testing.

    Returns:
        True on success, False on failure.
    """
    presets = load_screener_presets(path)
    # Remove existing with same name
    presets = [p for p in presets if p.name != criteria.name]
    presets.append(criteria)
    return save_screener_presets(presets, path)


def remove_screener_preset(name: str, path: str | Path | None = None) -> bool:
    """Remove a screener preset by name.

    Args:
        name: Name of the preset to remove.
        path: Optional override path for testing.

    Returns:
        True if removed, False if not found or on failure.
    """
    presets = load_screener_presets(path)
    original_len = len(presets)
    presets = [p for p in presets if p.name != name]
    if len(presets) == original_len:
        return False  # Not found
    return save_screener_presets(presets, path)


def get_screener_preset(name: str, path: str | Path | None = None) -> ScreenerCriteria | None:
    """Get a single screener preset by name.

    Args:
        name: Name of the preset.
        path: Optional override path for testing.

    Returns:
        ScreenerCriteria or None if not found.
    """
    presets = load_screener_presets(path)
    for p in presets:
        if p.name == name:
            return p
    return None