"""Start-to-main-menu probe (offline).

Drives main.main() until the main menu is shown and the exit choice is
taken, without making any network call. Mocks the market-cache refresh
(which would otherwise hit Yahoo Finance), the menu-choice prompt, and
the exit sleep so the run is deterministic and fast.
"""

from __future__ import annotations

import unittest
import unittest.mock


class StartupProbeTest(unittest.TestCase):
    """main() must reach the main-menu loop and exit cleanly."""

    def test_startup_reaches_main_menu_then_exits(self) -> None:
        import main

        with unittest.mock.patch.object(
            main.SessionState, "refresh_market_cache", lambda self: None
        ), unittest.mock.patch.object(
            main, "ask_menu_choice", return_value=11
        ), unittest.mock.patch.object(main.time, "sleep", lambda _: None), \
            unittest.mock.patch.object(
                main.console, "input", lambda *a, **k: ""
            ):
            # If startup fails before the main-menu loop main() raises.
            main.main([])

        # Reaching here means the splash rendered, ENTER was pressed, the
        # main menu rendered, and the exit path ran.


if __name__ == "__main__":
    unittest.main()