"""Shared filesystem paths for source and PyInstaller runs."""

from __future__ import annotations

import sys
from pathlib import Path


APP_NAME = "StockSense"


def app_dir() -> Path:
    """Return the directory containing source files or the frozen executable."""
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def resource_dir() -> Path:
    """Return the directory where bundled read-only resources live."""
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        return Path(sys._MEIPASS)  # type: ignore[attr-defined]
    return app_dir()


def data_file(filename: str) -> Path:
    """Return a bundled data-file path."""
    return resource_dir() / "data" / filename


def writable_dir(name: str) -> Path:
    """Return a writable application directory, creating it if needed."""
    path = app_dir() / name
    path.mkdir(parents=True, exist_ok=True)
    return path


def log_file() -> Path:
    """Return the runtime log file path."""
    return writable_dir("logs") / "stocksense.log"


def reports_dir() -> Path:
    """Return the Excel report output directory."""
    return writable_dir("reports")
