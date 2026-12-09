"""StockSense GUI Package.

Provides PySide6 desktop application shell for StockSense.
"""

from __future__ import annotations

from core.app_service import StockSenseService
from core.settings import Settings

__all__ = ["StockSenseService", "Settings", "launch_gui"]

# Imported lazily in launch_gui to avoid importing PySide6 unless needed