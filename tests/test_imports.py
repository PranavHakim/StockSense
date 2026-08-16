"""Import / startup smoke tests.

Verifies that the major application modules import cleanly. These tests
do not exercise behavior; they only confirm nothing at import time is
broken, which is the cheapest possible safety net for a CLI.
"""

from __future__ import annotations

import importlib
import unittest


_IMPORTABLE_MODULES = [
    "main",
    "api.stock",
    "api.market",
    "api.news",
    "core.search",
    "core.watchlist",
    "ui.display",
    "export",
]


class ImportSmokeTests(unittest.TestCase):
    """The major modules must import without raising."""

    def test_modules_import(self) -> None:
        for name in _IMPORTABLE_MODULES:
            with self.subTest(module=name):
                importlib.import_module(name)

    def test_main_importable_as_top_level(self) -> None:
        # `python -c "import main"` is the manual smoke check, so mirror it.
        importlib.import_module("main")


if __name__ == "__main__":
    unittest.main()
