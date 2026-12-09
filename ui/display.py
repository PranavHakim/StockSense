"""Rich terminal display helpers for StockSense."""

from __future__ import annotations

import random
from collections.abc import Iterable
from datetime import datetime, time, timedelta, timezone

from decimal import Decimal

from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.prompt import IntPrompt, Prompt
from rich.table import Table
from rich.text import Text

from api.market import Commodity, CurrencyRate, MarketIndex, MarketMover
from core.metadata import APP_VERSION
from api.news import NewsArticle
from core.search import ListedCompany
from core.watchlist import WatchlistEntry
from core.portfolio import Holding, Portfolio, Transaction, TransactionType, HoldingStatus
from api.stock import (
    DividendHistory,
    HistoricalPrices,
    QuarterlyResults,
    ShareholdingPattern,
    StockInfo,
)
from utils.utils import (
    format_currency,
    format_large_number,
    format_percent,
    format_plain_number,
)

from ui.logo import render_logo


console = Console()
IST = timezone(timedelta(hours=5, minutes=30))
_last_loading_message: str | None = None


def _colorize_init_line(line: str) -> Text:
    """Colorize the status token of a system-init line.

    The real init lines produced by ``main._build_init_lines`` are plain
    text of the form ``> Label............... STATUS`` or
    ``> Label............... OK  (NN notes)`` or ``> Ready.``. STATUS is one
    of ``OK`` / ``OPEN`` (green), ``CLOSED`` / ``FAIL`` / ``ERROR`` (red), or
    ``Ready.`` (green); a parenthetical note following ``OK`` is left in the
    default cyan so it does not compete with the status word. Nothing is
    fabricated; only existing tokens are styled so the boot screen has a
    clear hierarchy.
    """
    stripped = line.lstrip()
    prefix, rest = stripped[:2], stripped[2:]
    leading = line[: len(line) - len(stripped)] + (prefix if prefix == "> " else "")

    status_style = {
        "OK": "bold bright_green",
        "OPEN": "bold bright_green",
        "READY.": "bold bright_green",
        "CLOSED": "bold bright_red",
        "FAIL": "bold bright_red",
        "ERROR": "bold bright_red",
    }

    if rest.endswith("Ready."):
        return Text.assemble((leading, "bright_white"), ("Ready.", "bold bright_green"))

    # Try to split off a trailing parenthetical note, e.g. "OK  (12 companies)".
    ridx = rest.rfind("(")
    note = ""
    main_part = rest
    if ridx != -1 and rest.endswith(")"):
        main_part = rest[:ridx].rstrip()
        note = "  " + rest[ridx:]

    main_part = main_part.rstrip()
    last = main_part.rsplit(maxsplit=1)
    if len(last) == 2:
        label_part, status_word = last[0], last[1]
    else:
        label_part, status_word = "", main_part

    style = status_style.get(status_word.upper(), "bold bright_yellow")
    return Text.assemble(
        (leading, "bright_white"),
        (f"{label_part}{' ' if label_part else ''}", "bright_white"),
        (status_word, style),
        (note, "bright_black"),
    )


def show_startup_splash(init_lines: list[str]) -> None:
    """Display the full-screen StockSense startup splash/login screen.

    Takes over the terminal before the main dashboard. ``init_lines`` is a
    list of completed system-initialization status strings produced by the
    real startup logic (company database, market cache, market status, etc.),
    not fabricated values. Blocks until the user presses ENTER, then the
    caller clears the screen and shows the existing dashboard.

    Layout (a proper terminal boot/login screen):

        full-width rule
        STOCKSENSE SS mark (intertwined SS + magnifier + rising chart)
        stacked STOCK / SENSE clean block wordmark + tagline
        full-width rule
        SYSTEM INITIALIZATION (real statuses, colorized tokens)
        full-width rule
        version line
        full-width rule
        PRESS ENTER TO CONTINUE  (near the bottom)
    """
    console.clear()
    width = _terminal_width()
    rule = "=" * width

    # --- Top frame ---------------------------------------------------------
    console.print(f"[bright_black]{rule}[/bright_black]")
    console.print(Align.center(render_logo(use_color=True)))
    console.print(f"[bright_black]{rule}[/bright_black]")

    # --- System initialization (real statuses from the launch sequence) ----
    console.print(
        Align.center(Text("[ SYSTEM INITIALIZATION ]", style="bold bright_yellow"))
    )
    console.print()
    for line in init_lines:
        console.print(Align.center(_colorize_init_line(line)))
    console.print()

    # --- Bottom frame: version + ENTER prompt ------------------------------
    console.print(
        Align.center(
            Text(
                f"StockSense {APP_VERSION}   |   Python   |   Pranav Hakim",
                style="bright_black",
            )
        )
    )
    console.print(f"[bright_black]{rule}[/bright_black]")
    console.print()
    console.print(
        Align.center(
            Text("[ PRESS ENTER TO CONTINUE ]", style="bold bright_green blink")
        )
    )
    console.input()


# Compact ASCII banner: two clear "S" letters (8 lines total).
# Pure ASCII so it renders reliably on Windows Terminal and legacy console.
BANNER = (
    " ####    ####  \n"
    "#    #  #    # \n"
    "####    ####   \n"
    "#       #      \n"
    " ####    ####  \n"
    "\n"
    "S T O C K   S E N S E\n"
    "Indian Stock Intelligence Terminal"
)

LOADING_MESSAGES = {
    "Investing Tips": [
        "Tip: Diversify your portfolio to reduce risk.",
        "Tip: Avoid chasing every market move.",
        "Tip: Review fundamentals before buying.",
        "Tip: Patience often beats panic.",
    ],
    "StockSense Tips": [
        'Tip: Search using partial company names like "tata".',
        "Tip: Try ticker symbols when company names are broad.",
        "Tip: Export results after checking news.",
        "Tip: Use short keywords for faster matches.",
    ],
    "Fun Loading Messages": [
        "Bulls and bears are fighting...",
        "Contacting market servers...",
        "Brewing fresh stock prices...",
        "Reading the market pulse...",
    ],
    "Dashboard Tips": [
        "Tip: Use stock tickers for faster searches.",
        "Tip: Select the correct exchange before searching.",
        "Tip: Press Refresh Dashboard to update the time.",
        "Tip: Export your last search with Option 2.",
        "Tip: Use Session Statistics to track your research.",
        "Tip: StockSense is a research tool, not financial advice.",
        "Tip: Exact ticker symbols usually return the best result.",
        "Tip: Try shorter keywords for broader matches.",
        "Tip: Search by company name or ticker.",
    ],
}


def show_header() -> None:
    """Display the StockSense header."""
    ist_now = datetime.now(IST)
    tip = random.choice(LOADING_MESSAGES["Dashboard Tips"])

    console.print(
        _responsive_panel(
            Align.center(
                Text.assemble(
                    render_logo(use_color=True),
                    "\n\n",
                    Text(_format_ist_now(ist_now), style="bright_white"),
                    "\n",
                    _get_market_status(ist_now),
                    "\n",
                    Text("-" * 40, style="bright_black"),
                    "\n",
                    Text(tip, style="bold bright_blue"),
                )
            ),
            border_style="bright_cyan",
            padding=(1, 2),
        )
    )


def show_main_menu() -> None:
    """Display the main menu."""
    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column("Option", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Action", style="white")
    table.add_row("[bold bright_yellow][1][/bold bright_yellow]", "Search Stock")
    table.add_row(
        "[bold bright_yellow][2][/bold bright_yellow]",
        "Export Previous Result",
    )
    table.add_row("[bold bright_yellow][3][/bold bright_yellow]", "About")
    table.add_row(
        "[bold bright_yellow][4][/bold bright_yellow]",
        "Refresh Dashboard",
    )
    table.add_row("[bold bright_yellow][5][/bold bright_yellow]", "Portfolio Manager")
    table.add_row("[bold bright_yellow][6][/bold bright_yellow]", "Watchlist")
    table.add_row(
        "[bold bright_yellow][7][/bold bright_yellow]",
        "Market Movers / Indices",
    )
    table.add_row("[bold bright_yellow][8][/bold bright_yellow]", "Commodities / FX")
    table.add_row("[bold bright_yellow][9][/bold bright_yellow]", "News & Analysis")
    table.add_row("[bold bright_yellow][10][/bold bright_yellow]", "Settings")
    table.add_row("[bold bright_yellow][11][/bold bright_yellow]", "Session Stats")
    table.add_row("[bold bright_yellow][12][/bold bright_yellow]", "Exit")
    console.print(table)