"""Historical chart rendering tests.

Tests behavior, not exact terminal pixels: empty price data must produce
the "unavailable" notice, and a small known price series must render
through the chart helper without crashing.

Uses a captured Rich Console so render output can be inspected textually
without polluting the real terminal.
"""

from __future__ import annotations

import io
import unittest
import unittest.mock

from rich.console import Console

from api.stock import HistoricalPrice, HistoricalPrices
from ui.display import show_historical_chart


class HistoricalChartTests(unittest.TestCase):
    """Exercises the v0.3 chart renderer's safe behavior."""

    def _render(self, name: str, prices: HistoricalPrices) -> str:
        """Render to a captured console and return the text output."""
        buffer = io.StringIO()
        captured = Console(
            file=buffer, width=100, force_terminal=False, color_system=None
        )
        # Patch the module's console so the real terminal is untouched.
        with unittest.mock.patch("ui.display.console", captured):
            show_historical_chart(name, prices)
        return buffer.getvalue()

    def test_empty_prices_shows_unavailable_notice(self) -> None:
        output = self._render("Unknown Co", HistoricalPrices())
        self.assertIn("unavailable", output.lower())

    def test_small_known_series_renders_without_crash(self) -> None:
        prices = HistoricalPrices(
            currency="INR", period="1mo",
            prices=[
                HistoricalPrice(date="2026-01-02", close=100.0),
                HistoricalPrice(date="2026-01-03", close=102.0),
                HistoricalPrice(date="2026-01-06", close=101.0),
                HistoricalPrice(date="2026-01-07", close=105.0),
            ],
        )
        output = self._render("Test Co", prices)
        # Company name and latest price should appear; chart area should
        # contain block characters (the filled area) rather than be blank.
        self.assertIn("Test Co", output)
        self.assertIn("105.00", output)
        self.assertTrue(
            any(ch in output for ch in "█▇▆▅▄▃▂▁")
        )


# unittest.mock is imported at the top of the module.


if __name__ == "__main__":
    unittest.main()
