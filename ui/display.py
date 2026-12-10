"""Rich terminal display helpers for StockSense."""

from __future__ import annotations

import random
from collections.abc import Iterable
from datetime import datetime, time, timedelta, timezone

from decimal import Decimal

from rich.align import Align
from rich.console import Console
from ui.logo import render_logo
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
from api.technicals import (
    TechnicalAnalysisReport,
    TimeframeSummary,
    TrendRegime,
    MomentumState,
    IndicatorReading,
    SupportResistanceLevel,
)
from api.backtester import (
    StrategyType,
    BacktestResult,
    BacktestTrade,
    EquityPoint,
)
from utils.utils import (
    format_currency,
    format_large_number,
    format_percent,
    format_plain_number,
)


console = Console()
IST = timezone(timedelta(hours=5, minutes=30))
_last_loading_message: str | None = None

# Compact StockSense terminal mark (~12 rows, same silhouette).
# Hand-authored single connected ASCII silhouette representing the
# StockSense identity from the branding sheet's "ASCII LOGO (TERMINAL)"
# panel: two intertwined stylized S strokes sharing a central joint form
# ONE coherent SS (not two separate giant letters); a magnifying glass
# sits at the lower-left; a rising market-chart line with ascending bars
# and exactly ONE upward "^" arrow flows to the lower-right. Dense "#"
# ink defines the SS, with / \ _ | used only where they help form the
# glass, chart, and arrow. Pure ASCII, Windows-safe; ~40 columns wide.
SPLASH_MARK = (
    "    #########   ########   ########     \n"
    "   #########  ####   ########   ####   \n"
    "   ######## ## ### ########## ### ##   \n"
    "   ######## ### #  ####  #### #  ###   \n"
    "   ######## ##     ##########     ##   \n"
    "   ########################## ########  \n"
    "    #################################  \n"
    "      /                         ^     \n"
    "     | O          __---___----_/      \n"
    "      \\__  _----'           \\_--'    \n"
    "        \\__| |  | | | | | |           \n"
    "          \\||_ ||_||_||_||            \n"
)

# StockSense clean small wordmark.
# Plain letters with generous inter-letter spacing for a compact terminal
# wordmark that reads clearly under the SS mark without competing with it.
# Two stacked lines: S T O C K / S E N S E.
SPLASH_WORDMARK = (
    "S T O C K\n"
    "S E N S E\n"
)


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
    console.print(
        Align.center(
            Text("Indian Stock Market Research Companion", style="bright_blue")
        )
    )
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
    table.add_row(
        "[bold bright_yellow][5][/bold bright_yellow]",
        "Session Statistics",
    )
    table.add_row(
        "[bold bright_yellow][6][/bold bright_yellow]",
        "Market Movers",
    )
    table.add_row(
        "[bold bright_yellow][7][/bold bright_yellow]",
        "Global Indices",
    )
    table.add_row(
        "[bold bright_yellow][8][/bold bright_yellow]",
        "Commodities",
    )
    table.add_row(
        "[bold bright_yellow][9][/bold bright_yellow]",
        "Currency Rates",
    )
    table.add_row(
        "[bold bright_yellow][10][/bold bright_yellow]",
        "Watchlist",
    )
    table.add_row(
        "[bold bright_yellow][11][/bold bright_yellow]",
        "Portfolio Management",
    )
    table.add_row(
        "[bold bright_yellow][12][/bold bright_yellow]",
        "Stock Screener",
    )
    table.add_row(
        "[bold bright_yellow][13][/bold bright_yellow]",
        "Strategy Backtester",
    )
    table.add_row("[bold bright_yellow][14][/bold bright_yellow]", "Exit")
    console.print(
        _responsive_panel(
            Align.center(table),
            title="Main Menu",
            border_style="green",
        )
    )


def ask_menu_choice() -> int:
    """Ask the user for a menu choice."""
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select an option[/bold bright_cyan]",
        choices=["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13", "14", "15"],
    )
    labels = {
        1: "Search Stock",
        2: "Export Previous Result",
        3: "About",
        4: "Refresh Dashboard",
        5: "Session Statistics",
        6: "Market Movers",
        7: "Global Indices",
        8: "Commodities",
        9: "Currency Rates",
        10: "Watchlist",
        11: "Portfolio Management",
        12: "Stock Screener",
        13: "Strategy Backtester",
        14: "Compare Tickers",
        15: "Exit",
    }
    return choice


def ask_exchange() -> int:
    """Ask the user which exchange to search."""
    console.print(
        _responsive_panel(
            "[1] NSE\n[2] BSE",
            title="Select Exchange",
            border_style="bright_blue",
        )
    )
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select Exchange[/bold bright_cyan]",
        choices=["1", "2"],
    )
    labels = {1: "NSE", 2: "BSE"}
    return choice


def ask_stock_name(examples: list[str]) -> str:
    """Ask for a stock name."""
    show_search_examples(examples)
    return Prompt.ask("Enter company name or ticker").strip()


def build_loading_message(action: str) -> str:
    """Return a short spinner message with a non-repeating friendly tip."""
    global _last_loading_message

    messages = [
        message
        for category_messages in LOADING_MESSAGES.values()
        for message in category_messages
    ]
    available_messages = [
        message for message in messages if message != _last_loading_message
    ]
    selected_message = random.choice(available_messages or messages)
    _last_loading_message = selected_message
    return f"[bold bright_cyan]{action}[/bold bright_cyan]\n[dim]{selected_message}[/dim]"


def show_search_examples(examples: list[str]) -> None:
    """Display sample searches before prompting the user."""
    console.print(
        _responsive_panel(
            "\n".join(examples),
            title="Examples",
            border_style="bright_blue",
            padding=(1, 4),
        )
    )


def show_company_matches(companies: list[ListedCompany]) -> None:
    """Display matching companies for user selection."""
    table = Table(show_header=False, box=None, padding=(0, 2))
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Company", style="white")
    table.add_column("Ticker", style="bright_cyan", no_wrap=True)
    table.add_column("Exchange", style="green", no_wrap=True)

    for index, company in enumerate(companies, start=1):
        table.add_row(
            str(index),
            company.company_name,
            company.ticker,
            company.exchange,
        )

    console.print(
        _responsive_panel(
            table,
            title=f"Found {len(companies)} matching companies",
            border_style="bright_yellow",
        )
    )


def ask_company_selection(companies: list[ListedCompany]) -> ListedCompany | None:
    """Ask the user to select one company from search results."""
    if not companies:
        return None

    choice = IntPrompt.ask(
        "Select company number",
        choices=[str(number) for number in range(1, len(companies) + 1)],
    )
    return companies[choice - 1]


def show_watchlist(entries: list[WatchlistEntry]) -> None:
    """Display the watchlist in a compact Rich table."""
    if not entries:
        show_watchlist_empty()
        return

    table = Table(title="Watchlist", title_style="bold bright_white")
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Company", style="white")
    table.add_column("Ticker", style="bright_cyan", no_wrap=True)
    table.add_column("Exchange", style="green", no_wrap=True)

    for index, entry in enumerate(entries, start=1):
        table.add_row(
            str(index),
            entry.name,
            entry.ticker,
            entry.exchange,
        )

    console.print(
        _responsive_panel(
            table,
            title=f"Watchlist ({len(entries)} companies)",
            border_style="bright_yellow",
        )
    )


def show_watchlist_empty() -> None:
    """Display a clean message when the watchlist is empty."""
    console.print(
        _responsive_panel(
            "[dim]Your watchlist is empty.[/dim]\n\n"
            "Search a company and choose [bright_yellow]Add to Watchlist[/bright_yellow] "
            "from the company menu to save it here.",
            title="Watchlist",
            border_style="bright_yellow",
            padding=(1, 2),
        )
    )


def ask_watchlist_selection(entries: list[WatchlistEntry]) -> WatchlistEntry | None:
    """Ask the user to select a saved company, or 0 to go back."""
    if not entries:
        console.input("\nPress Enter to return...")
        return None

    console.print(
        "\n[bright_black]Enter 0 to go back to the Main Menu.[/bright_black]"
    )
    choice = IntPrompt.ask(
        "Select company number",
        choices=["0"] + [str(n) for n in range(1, len(entries) + 1)],
        default="0",
    )
    if choice == 0:
        return None
    return entries[choice - 1]


def ask_article_count(default: int = 10) -> int:
    """Ask how many news articles to fetch."""
    raw = Prompt.ask("Number of news articles", default=str(default)).strip()
    try:
        value = int(raw)
    except ValueError:
        show_warning(f"Invalid number. Using default: {default}.")
        return default
    return max(1, min(value, 100))


def show_stock_info(stock: StockInfo) -> None:
    """Display stock data in a Rich table."""
    currency = stock.currency or "INR"
    change = stock.todays_change_percent
    change_style = "green" if change is not None and change >= 0 else "red"

    table = Table(title=stock.company_name, title_style="bold bright_white")
    table.add_column("Metric", style="bold bright_cyan")
    table.add_column("Value", style="bright_white")
    table.add_row("Company Name", stock.company_name)
    table.add_row("Ticker", stock.ticker)
    table.add_row("Current Price", format_currency(stock.current_price, currency))
    table.add_row("Previous Close", format_currency(stock.previous_close, currency))
    table.add_row("Today's High", format_currency(stock.todays_high, currency))
    table.add_row("Today's Low", format_currency(stock.todays_low, currency))
    table.add_row(
        "Today's Change %",
        f"[{change_style}]{format_percent(change)}[/{change_style}]",
    )
    table.add_row("Market Cap", format_large_number(stock.market_cap))
    table.add_row("52 Week High", format_currency(stock.fifty_two_week_high, currency))
    table.add_row("52 Week Low", format_currency(stock.fifty_two_week_low, currency))
    table.add_row("Volume", format_plain_number(stock.volume))
    table.add_row("Currency", stock.currency)
    table.add_row("Exchange", stock.exchange)
    console.print(_responsive_panel(table, border_style="bright_blue"))


def show_company_profile(stock: StockInfo) -> None:
    """Display detailed company information."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style="cyan", justify="right")
    table.add_column()
    headquarters = ", ".join(part for part in [stock.city, stock.country] if part)

    table.add_row("Name", stock.company_name)
    table.add_row("Ticker", stock.ticker)
    table.add_row("Exchange", stock.exchange)
    table.add_row("ISIN", stock.isin or "N/A")
    table.add_section()
    table.add_row("Sector", stock.sector or "N/A")
    table.add_row("Industry", stock.industry or "N/A")
    table.add_row("Market Cap Category", stock.market_cap_category or "N/A")
    table.add_row("Market Cap", format_large_number(stock.market_cap))
    table.add_row("Enterprise Value", format_large_number(stock.enterprise_value))
    table.add_section()
    table.add_row("Employees", format_plain_number(stock.employees))
    table.add_row("Headquarters", headquarters or "N/A")
    table.add_row("Phone", stock.phone or "N/A")
    table.add_row("Website", stock.website or "N/A")
    table.add_row("CEO", stock.ceo or "N/A")

    console.print(
        _responsive_panel(
            table,
            title="Company Profile",
            border_style="bright_blue",
            padding=(1, 2),
        )
    )


def show_financial_metrics(stock: StockInfo) -> None:
    """Display valuation and profitability metrics."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style="cyan", justify="right")
    table.add_column()

    table.add_row("PE Ratio", str(stock.trailing_pe or "N/A"))
    table.add_row("Forward PE", str(stock.forward_pe or "N/A"))
    table.add_row("Beta", str(stock.beta or "N/A"))
    table.add_section()
    table.add_row("Book Value", str(stock.book_value or "N/A"))
    table.add_row("Price / Book", str(stock.price_to_book or "N/A"))
    table.add_section()
    table.add_row("ROE", _format_ratio_percent(stock.return_on_equity))
    table.add_row("ROA", _format_ratio_percent(stock.return_on_assets))
    table.add_row("Profit Margin", _format_ratio_percent(stock.profit_margin))
    table.add_row("Operating Margin", _format_ratio_percent(stock.operating_margin))
    table.add_row("Gross Margin", _format_ratio_percent(stock.gross_margin))
    table.add_row("Revenue Growth", _format_ratio_percent(stock.revenue_growth))
    table.add_row("Dividend Yield", _format_ratio_percent(stock.dividend_yield))

    console.print(
        _responsive_panel(
            table,
            title="Key Metrics",
            border_style="green",
            padding=(1, 2),
        )
    )


def show_business_summary(stock: StockInfo) -> None:
    """Display company description."""
    summary = (stock.business_summary or "Business summary unavailable.").strip()
    if len(summary) > 700:
        summary = summary[:700] + "..."

    console.print(
        _responsive_panel(
            summary,
            title="Business Summary",
            border_style="cyan",
            padding=(1, 2),
        )
    )


def show_shareholding_pattern(pattern: ShareholdingPattern) -> None:
    """Display shareholding pattern (promoter / institutional holdings)."""
    table = Table.grid(padding=(0, 2))
    table.add_column(style="cyan", justify="right")
    table.add_column()

    table.add_row("Promoters", format_percent(pattern.promoters_percent))
    table.add_row(
        "Institutional", format_percent(pattern.institutional_percent)
    )
    table.add_row(
        "Institutional (Float)",
        format_percent(pattern.institutional_float_percent),
    )
    table.add_row(
        "Institutions Count", format_plain_number(pattern.institutions_count)
    )
    table.add_section()
    table.add_row("Float Shares", format_plain_number(pattern.float_shares))
    table.add_row(
        "Shares Outstanding", format_plain_number(pattern.shares_outstanding)
    )

    console.print(
        _responsive_panel(
            table,
            title="Shareholding Pattern",
            border_style="bright_magenta",
            padding=(1, 2),
        )
    )


def _format_eps(value: float | None) -> str:
    """Format an EPS value to two decimals, or 'N/A' when unavailable."""
    if value is None:
        return "N/A"
    return f"{value:.2f}"


def show_quarterly_results(results: QuarterlyResults) -> None:
    """Display the most recent quarterly financial results.

    Renders one column per quarter (most-recent first) with a metric
    label column. Missing values are shown as "N/A" and are never
    fabricated. When no quarterly data is available a friendly notice
    is shown instead of an empty table.
    """
    quarters = results.quarters
    if not quarters:
        console.print(
            _responsive_panel(
                "[yellow]Quarterly results are unavailable for this "
                "company.[/yellow]",
                title="Quarterly Results",
                border_style="green",
                padding=(1, 2),
            )
        )
        return

    cur = results.currency or "INR"
    table = Table(title="Quarterly Results", title_style="bold bright_white")
    table.add_column("Metric", style="bold bright_cyan", no_wrap=True)
    for quarter in quarters:
        table.add_column(
            quarter.period_end, style="bright_white", justify="right"
        )

    metric_rows: list[tuple[str, str, str]] = [
        ("Total Revenue", "total_revenue", "currency"),
        ("Operating Income", "operating_income", "currency"),
        ("EBITDA", "ebitda", "currency"),
        ("Net Income", "net_income", "currency"),
        ("Diluted EPS", "diluted_eps", "eps"),
        ("Basic EPS", "basic_eps", "eps"),
    ]

    for label, field_name, kind in metric_rows:
        cells: list[str] = []
        for quarter in quarters:
            value = getattr(quarter, field_name)
            if kind == "currency":
                cells.append(format_large_number(value))
            else:  # eps
                cells.append(_format_eps(value))
        table.add_row(label, *cells)

    console.print(
        _responsive_panel(
            table,
            title=f"Quarterly Results ({cur})",
            border_style="green",
            padding=(1, 2),
        )
    )


def show_dividend_history(history: DividendHistory) -> None:
    """Display the most recent dividend payments.

    Renders one row per payment (most-recent first) with the payment
    date and per-share amount. Amounts come directly from yfinance and
    are never fabricated. When the company has no dividend history a
    clean notice is shown instead of an empty table. No yield is
    computed here; only values reported by Yahoo Finance are shown.
    """
    payments = history.payments
    if not payments:
        console.print(
            _responsive_panel(
                "[yellow]No dividend history available for this "
                "company.[/yellow]",
                title="Dividend History",
                border_style="bright_green",
                padding=(1, 2),
            )
        )
        return

    cur = history.currency or "INR"
    symbol = "Rs." if cur == "INR" else cur
    table = Table(title="Dividend History", title_style="bold bright_white")
    table.add_column("Date", style="bold bright_cyan", no_wrap=True)
    table.add_column(
        f"Amount ({symbol})", style="bright_white", justify="right"
    )

    for payment in payments:
        table.add_row(payment.date, f"{payment.amount:.2f}")

    console.print(
        _responsive_panel(
            table,
            title=f"Dividend History ({cur}) · {len(payments)} payment"
            + ("s" if len(payments) != 1 else "")
            + " shown",
            border_style="bright_green",
            padding=(1, 2),
        )
    )


# Chart rendering constants (kept module-level so they are not hardcoded
# throughout the renderer and can be tuned in one place).
CHART_HEIGHT = 12
CHART_WIDTH = 70
# Unicode block element ramp, from empty to full, used to draw the price line.
# Each glyph fills roughly one more eighth of a character cell vertically.
_CHART_BLOCKS = " ▁▂▃▄▅▆▇█"


def _price_sparkline_chart(
    closes: list[float], width: int, height: int
) -> list[str]:
    """Render a compact Unicode price chart from closing prices.

    Returns ``height`` lines of text, each ``width`` columns wide. The
    price line is drawn with shaded block characters; values come only
    from ``closes`` and are never fabricated or interpolated. When fewer
    prices than columns are available each price maps to its own column;
    when more, prices are downsampled by index so the overall movement
    stays visible without distorting the high/low envelope.
    """
    if not closes:
        return []

    hi = max(closes)
    lo = min(closes)
    span = hi - lo
    if span <= 0:
        # Flat series: draw a single line in the middle band.
        mid = height // 2
        lines = [" " * width for _ in range(height)]
        lines[mid] = "─" * width
        return lines

    # Map closes onto the available columns (downsample if needed).
    n = len(closes)
    col_indices = [
        closes[int(i * (n - 1) / max(1, width - 1))] if n > 1 else closes[0]
        for i in range(width)
    ]

    # For each column compute the fractional vertical position (0 at the
    # bottom band, height-eps at the top band) and the block character that
    # represents the filled fraction of that cell.
    lines: list[list[str]] = [[" "] * width for _ in range(height)]
    for x, price in enumerate(col_indices):
        # vertical position in [0, 1]; 1 == highest price (top).
        frac = (price - lo) / span
        # absolute row position (0 = top). height rows => y in [0, height).
        y_float = (1.0 - frac) * (height - 1)
        y_int = int(round(y_float))
        # Fill from the chosen cell down to the baseline so the chart reads
        # as a filled area rather than a thin 1-cell line (clearer movement).
        for row in range(y_int, height):
            lines[row][x] = "█"
        # Soften the top cell with a block glyph matching the remainder so
        # sub-row movement is still visible while keeping the fill readable.
        remainder = y_float - int(y_float)
        if 0 < remainder < 1 and y_int >= 0:
            idx = 1 + int(remainder * (len(_CHART_BLOCKS) - 2))
            top_glyph = _CHART_BLOCKS[idx]
            # Only soften if this column's peak is above the baseline fill.
            if y_int > 0:
                lines[y_int][x] = top_glyph

    return ["".join(row) for row in lines]


def show_historical_chart(name: str, prices: HistoricalPrices) -> None:
    """Display a compact terminal historical price chart.

    Renders a Unicode block-style line chart of daily closing prices for
    the requested period, labeled with the company name, the period and
    the latest closing price. Prices come directly from yfinance and are
    never fabricated or interpolated. When no historical data is
    available a clean notice is shown instead of an empty chart.
    """
    closes = [p.close for p in prices.prices]
    if not closes:
        console.print(
            _responsive_panel(
                "[yellow]Historical price data is unavailable for this "
                "company.[/yellow]",
                title="Historical Charts",
                border_style="bright_yellow",
                padding=(1, 2),
            )
        )
        return

    cur = prices.currency or "INR"
    latest = closes[-1]
    first = prices.prices[0]
    hi = max(closes)
    lo = min(closes)
    period_label = prices.period

    chart_lines = _price_sparkline_chart(closes, CHART_WIDTH, CHART_HEIGHT)
    # Left axis: price scale labels (high / mid / low) aligned with the chart.
    label_w = 11
    rendered: list[str] = []
    for i, line in enumerate(chart_lines):
        if i == 0:
            label = format_currency(hi, cur)
        elif i == len(chart_lines) // 2:
            label = format_currency(lo + (hi - lo) / 2, cur)
        elif i == len(chart_lines) - 1:
            label = format_currency(lo, cur)
        else:
            label = ""
        rendered.append(f"{label:>{label_w}}  {line}")

    body = (
        f"[bold bright_white]{name}[/bold bright_white]"
        f"   [bright_black]Period:[/bright_black] {period_label}"
        f"   [bright_black]Latest:[/bright_black] [bright_green]{format_currency(latest, cur)}[/bright_green]"
        "\n"
        f"[bright_black]High:[/bright_black] {format_currency(hi, cur)}"
        f"   [bright_black]Low:[/bright_black] {format_currency(lo, cur)}"
        f"   [bright_black]From:[/bright_black] {first.date}"
        f"   [bright_black]To:[/bright_black] {prices.prices[-1].date}"
        "\n\n"
        + "\n".join(rendered)
    )

    console.print(
        _responsive_panel(
            body,
            title=f"Historical Price Chart ({cur})",
            border_style="bright_yellow",
            padding=(1, 2),
        )
    )


def show_news(articles: Iterable[NewsArticle]) -> None:
    """Display latest news articles."""
    article_list = list(articles)
    if not article_list:
        console.print(
            _responsive_panel(
                "No news articles found for this company.",
                border_style="yellow",
            )
        )
        return

    table = Table(
        title=f"Latest News ({len(article_list)})",
        title_style="bold bright_white",
        show_lines=True,
    )
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("When", no_wrap=True)
    table.add_column("Published", style="bright_black", no_wrap=True)
    table.add_column("Source", style="cyan", no_wrap=True)
    table.add_column("Headline", style="white")

    for index, article in enumerate(article_list, start=1):
        headline = article.headline
        if len(headline) > 90:
            headline = headline[:87] + "..."
        table.add_row(
            str(index),
            _style_relative_time(article.relative_time),
            article.published_time,
            article.source,
            headline,
        )

    console.print(_responsive_panel(table, border_style="magenta"))


def show_market_overview(indices: list[MarketIndex]) -> None:
    """Display the Market Overview dashboard."""
    if not indices:
        console.print(
            _responsive_panel(
                "[yellow]Market data unavailable.[/yellow]",
                title="Market Overview",
                border_style="bright_blue",
                padding=(1, 2),
            )
        )
        return

    rows: list[str] = []
    for index in indices:
        arrow = "UP" if index.change >= 0 else "DOWN"
        color = "green" if index.change >= 0 else "red"
        rows.append(
            f"{index.name:<14}"
            f"[{color}]{arrow} {index.value:>10,.2f}[/]   "
            f"[{color}]{index.change:+8.2f} ({index.change_percent:+6.2f}%)[/]"
        )

    panel = (
        "\n".join(rows)
        + "\n\n"
        + "[bright_black]Market data updates when the dashboard refreshes.[/bright_black]"
    )
    console.print(
        _responsive_panel(
            panel,
            title="Market Overview",
            border_style="bright_blue",
            padding=(1, 3),
        )
    )


def show_global_indices(indices: list[MarketIndex]) -> None:
    """Display the Global Indices dashboard."""
    if not indices:
        console.print(
            _responsive_panel(
                "[yellow]Global index data unavailable.[/yellow]",
                title="Global Indices",
                border_style="bright_magenta",
                padding=(1, 2),
            )
        )
        return

    rows: list[str] = []
    for index in indices:
        arrow = "UP" if index.change >= 0 else "DOWN"
        color = "green" if index.change >= 0 else "red"
        rows.append(
            f"{index.name:<14}"
            f"[{color}]{arrow} {index.value:>12,.2f}[/]   "
            f"[{color}]{index.change:+9.2f} ({index.change_percent:+6.2f}%)[/]"
        )

    panel = "\n".join(rows)
    console.print(
        _responsive_panel(
            panel,
            title="Global Indices",
            border_style="bright_magenta",
            padding=(1, 3),
        )
    )


def show_commodities(commodities: list[Commodity]) -> None:
    """Display the Commodities dashboard."""
    if not commodities:
        console.print(
            _responsive_panel(
                "[yellow]Commodity data unavailable.[/yellow]",
                title="Commodities",
                border_style="bright_yellow",
                padding=(1, 2),
            )
        )
        return

    rows: list[str] = []
    for commodity in commodities:
        arrow = "UP" if commodity.change_percent >= 0 else "DOWN"
        color = "green" if commodity.change_percent >= 0 else "red"
        rows.append(
            f"{commodity.name:<14}"
            f"[{color}]{arrow} {commodity.price:>12,.2f}[/]   "
            f"[{color}]{commodity.change_percent:+6.2f}%[/]"
        )

    panel = "\n".join(rows)
    console.print(
        _responsive_panel(
            panel,
            title="Commodities",
            border_style="bright_yellow",
            padding=(1, 3),
        )
    )


def show_currency_rates(rates: list[CurrencyRate]) -> None:
    """Display the Currency Rates dashboard."""
    if not rates:
        console.print(
            _responsive_panel(
                "[yellow]Currency rate data unavailable.[/yellow]",
                title="Currency Rates",
                border_style="bright_cyan",
                padding=(1, 2),
            )
        )
        return

    rows: list[str] = []
    for rate in rates:
        arrow = "UP" if rate.change_percent >= 0 else "DOWN"
        color = "green" if rate.change_percent >= 0 else "red"
        rows.append(
            f"{rate.pair:<14}"
            f"[{color}]{arrow} {rate.value:>12,.4f}[/]   "
            f"[{color}]{rate.change_percent:+6.2f}%[/]"
        )

    panel = "\n".join(rows)
    console.print(
        _responsive_panel(
            panel,
            title="Currency Rates",
            border_style="bright_cyan",
            padding=(1, 3),
        )
    )


def show_market_movers(
    gainers: list[MarketMover],
    losers: list[MarketMover],
) -> None:
    """Display top market gainers and losers side by side."""
    if not gainers and not losers:
        console.print(
            _responsive_panel(
                "[yellow]Market movers data unavailable.[/yellow]",
                title="Market Movers",
                border_style="bright_yellow",
                padding=(1, 2),
            )
        )
        return

    def _mover_rows(movers: list[MarketMover], color: str) -> list[str]:
        if not movers:
            label = "gainers" if color == "green" else "losers"
            return [f"[bright_black]No {label} available.[/bright_black]"]
        rows: list[str] = []
        for mover in movers:
            name = mover.company_name[:24]
            rows.append(
                f"{name}".ljust(26)
                + f"[{color}]{mover.price:>10,.2f}[/]   "
                + f"[{color}]{mover.change_percent:+6.2f}%[/]"
            )
        return rows

    gainer_rows = _mover_rows(gainers, "green")
    loser_rows = _mover_rows(losers, "red")

    # Build a two-column Rich Table so markup width is measured correctly.
    movers_table = Table(
        show_header=True,
        box=None,
        padding=(0, 1),
        expand=False,
    )
    movers_table.add_column(
        "Top Gainers",
        style="bold green",
        no_wrap=True,
    )
    movers_table.add_column(
        "Top Losers",
        style="bold red",
        no_wrap=True,
    )

    max_rows = max(len(gainer_rows), len(loser_rows))
    for i in range(max_rows):
        left = gainer_rows[i] if i < len(gainer_rows) else ""
        right = loser_rows[i] if i < len(loser_rows) else ""
        movers_table.add_row(left, right)

    console.print(
        _responsive_panel(
            movers_table,
            title="Market Movers",
            border_style="bright_yellow",
            padding=(1, 2),
        )
    )


def ask_article_to_open(article_count: int) -> int | None:
    """Ask which article should be opened in the browser."""
    if article_count <= 0:
        return None

    raw = Prompt.ask(
        "Enter article number to open, or press Enter to skip",
        default="",
        show_default=False,
    ).strip()
    if not raw:
        return None

    try:
        number = int(raw)
    except ValueError:
        show_warning("That was not a valid article number.")
        return None

    if number < 1 or number > article_count:
        show_warning("Article number is out of range.")
        return None
    return number


def show_about() -> None:
    """Display application information."""
    about_text = (
        "ABOUT STOCKSENSE\n\n"
        f"StockSense {APP_VERSION}\n"
        "Indian financial research and learning terminal.\n\n"
        "Developer\n"
        "Pranav Vishal Hakim\n\n"
        "Mission\n"
        "StockSense helps users research Indian listed companies faster. "
        "It focuses on research, education, analytics and financial tools, "
        "not stock recommendations or trading.\n\n"
        "Current Modules\n"
        "[OK] Stock Search\n"
        "[OK] Company Database\n"
        "[OK] Smart Search\n"
        "[OK] Market Dashboard\n"
        "[OK] Latest News\n"
        "[OK] Excel Reports\n\n"
        "Technology\n"
        "Python, yfinance, Rich, Requests, Pandas, OpenPyXL, PyInstaller\n\n"
        "Disclaimer\n"
        "StockSense is a research and educational tool. It does not provide "
        "financial advice, investment recommendations or buy/sell signals.\n"
        "Always do your own research before investing.\n\n"
        "Research | Learn | Decide | Repeat\n\n"
        "Made with curiosity by Pranav Vishal Hakim\n"
        "Copyright 2026 StockSense"
    )

    console.print(
        _responsive_panel(
            about_text,
            title="About",
            border_style="bright_cyan",
            padding=(1, 4),
        )
    )
    console.print("\n[bright_black]Press Enter to return...[/bright_black]")
    console.input()


def show_session_statistics(
    session_start: datetime,
    search_count: int,
    company_count: int,
    export_count: int,
    search_history: list[str],
) -> None:
    """Display session statistics."""
    runtime = str(datetime.now() - session_start).split(".")[0]

    stats = Table.grid(padding=(0, 2))
    stats.add_column(style="bold bright_cyan", justify="right", no_wrap=True)
    stats.add_column(style="bright_white")
    stats.add_row("Session Started", session_start.strftime("%d %b %Y %I:%M:%S %p"))
    stats.add_row("Running Time", runtime)
    stats.add_row("Searches", str(search_count))
    stats.add_row("Companies Viewed", str(company_count))
    stats.add_row("Excel Exports", str(export_count))

    history = Table.grid(padding=(0, 2))
    history.add_column(style="bold yellow", justify="right", no_wrap=True)
    history.add_column(style="bright_white")
    if search_history:
        for index, company in enumerate(search_history, start=1):
            history.add_row(str(index), company)
    else:
        history.add_row("", "No searches yet.")

    layout = Table.grid(padding=(1, 0))
    layout.add_row(stats)
    layout.add_row(Text("Search History", style="bold bright_magenta"))
    layout.add_row(history)
    layout.add_row(Text("Research | Learn | Decide | Repeat", style="bright_black"))

    console.print(
        _responsive_panel(
            layout,
            title="Session Statistics",
            border_style="bright_magenta",
            padding=(1, 4),
        )
    )
    console.print("\n[bright_black]Press Enter to return...[/bright_black]")
    console.input()


def show_success(message: str) -> None:
    """Display a success message."""
    console.print(f"[bold green]OK {message}[/bold green]")


def show_error(message: str) -> None:
    """Display an error message."""
    console.print(f"[bold red]ERROR {message}[/bold red]")


def show_no_results(query: str, suggestions: list[str]) -> None:
    """Display a friendly search failure panel."""
    text = (
        f"[red]No results found for:[/red] [bold]{query}[/bold]\n\n"
        "[yellow]Possible reasons:[/yellow]\n"
        "- Typing mistake\n"
        "- Wrong exchange selected\n"
        "- Company is not listed\n"
    )
    if suggestions:
        text += "\n[green]Did you mean?[/green]\n"
        for company in suggestions:
            text += f"- {company}\n"

    console.print(
        _responsive_panel(
            text,
            title="Search Failed",
            border_style="red",
            padding=(1, 2),
        )
    )


def show_warning(message: str) -> None:
    """Display a warning message."""
    console.print(f"[bold yellow]Note:[/bold yellow] {message}")


def show_footer() -> None:
    """Display the application footer."""
    rule_width = _terminal_width()
    rule = "-" * rule_width
    if rule_width >= 72:
        footer_text = f"StockSense {APP_VERSION} | Built with Python | Made by Pranav Hakim"
    elif rule_width >= 44:
        footer_text = f"StockSense {APP_VERSION} | Python | Pranav Hakim"
    else:
        footer_text = f"StockSense {APP_VERSION}"
    console.print(f"\n[bright_black]{rule}[/bright_black]")
    console.print(Align.center(f"[bright_black]{footer_text}[/bright_black]"))
    console.print(f"[bright_black]{rule}[/bright_black]")


def show_dashboard_tip() -> None:
    """Display a random dashboard tip."""
    tip = random.choice(LOADING_MESSAGES["Dashboard Tips"])
    console.print(Align.center(f"[bold bright_blue]{tip}[/bold bright_blue]"))


def show_exit_message() -> None:
    """Display the closing message."""
    console.print(
        "\n[bold green]Thank you for using StockSense.[/bold green]\n\n"
        "May your portfolio stay green.\n\n"
        "Made with care and questionable stock knowledge by Pranav Hakim."
    )


def _get_market_status(now: datetime) -> Text:
    """Return Indian market status for Monday-Friday, 9:15 AM to 3:30 PM IST."""
    market_open = time(hour=9, minute=15)
    market_close = time(hour=15, minute=30)
    is_weekday = now.weekday() < 5
    is_open = is_weekday and market_open <= now.time() <= market_close

    if is_open:
        return Text("NSE/BSE Market: OPEN", style="bold green")
    return Text("NSE/BSE Market: CLOSED", style="bold red")


def _terminal_width() -> int:
    """Return a safe width for full and compact terminals."""
    return max(20, console.width - 1)


def _responsive_panel(*args: object, **kwargs: object) -> Panel:
    """Create a panel that scales to the current terminal width."""
    return Panel(*args, width=_terminal_width(), **kwargs)


def _format_local_time(local_now: datetime) -> str:
    """Use shorter time text on compact terminals."""
    if _terminal_width() < 72:
        return local_now.strftime("%d %b, %I:%M %p")
    return local_now.strftime("%d %b %Y, %I:%M:%S %p %Z")


def _format_ist_now(ist_now: datetime) -> str:
    """Format the current IST day, date and time for the header."""
    if _terminal_width() < 72:
        return ist_now.strftime("%a %d %b, %I:%M %p")
    return ist_now.strftime("%a %d %b %Y, %I:%M:%S %p IST")


def _format_ratio_percent(value: float | None) -> str:
    """Format ratio fields that are represented as decimals."""
    return format_percent(value * 100 if value is not None else None)


def _style_relative_time(relative_time: str) -> str:
    """Style relative news time without changing content."""
    if "minute" in relative_time or "hour" in relative_time:
        return f"[bold green]{relative_time}[/bold green]"
    if relative_time == "Yesterday":
        return f"[bold yellow]{relative_time}[/bold yellow]"
    if "day" in relative_time:
        return f"[cyan]{relative_time}[/cyan]"
    if "week" in relative_time:
        return f"[magenta]{relative_time}[/magenta]"
    if "month" in relative_time:
        return f"[bright_blue]{relative_time}[/bright_blue]"
    return f"[bright_black]{relative_time}[/bright_black]"


def _format_decimal(value: Decimal | None, places: int = 2) -> str:
    """Format a Decimal with specified decimal places."""
    if value is None:
        return "N/A"
    return f"{value:.{places}f}"


def _format_pnl(value: Decimal | None) -> str:
    """Format P&L with color based on sign."""
    if value is None:
        return "N/A"
    if value >= 0:
        return f"[green]+{value:.2f}[/green]"
    return f"[red]{value:.2f}[/red]"


def _format_pnl_percent(value: Decimal | None) -> str:
    """Format P&L percentage with color."""
    if value is None:
        return "N/A"
    if value >= 0:
        return f"[green]+{value:.2f}%[/green]"
    return f"[red]{value:.2f}%[/red]"


def show_portfolio(portfolio: Portfolio, include_closed: bool = False) -> None:
    """Display portfolio overview with all holdings."""
    active_holdings = portfolio.active_holdings
    closed_holdings = portfolio.closed_holdings if include_closed else []

    # Summary panel
    summary = Table.grid(padding=(0, 2))
    summary.add_column(style="bold bright_cyan", justify="right", no_wrap=True)
    summary.add_column(style="bright_white")
    summary.add_row("Portfolio", portfolio.name)
    summary.add_row("Holdings", f"{len(active_holdings)} active" + (f", {len(closed_holdings)} closed" if closed_holdings else ""))
    summary.add_row("Total Invested", format_large_number(portfolio.total_invested))
    
    if portfolio.total_current_value is not None:
        summary.add_row("Current Value", format_large_number(portfolio.total_current_value))
        summary.add_row("Unrealized P&L", _format_pnl(portfolio.total_unrealized_pnl))
        summary.add_row("Total P&L", _format_pnl(portfolio.total_pnl))
        summary.add_row("Overall Return", _format_pnl_percent(portfolio.overall_pnl_percentage))
    else:
        summary.add_row("Current Value", "[yellow]No live prices[/yellow]")
    
    summary.add_row("Realized P&L", _format_pnl(portfolio.total_realized_pnl))
    summary.add_row("Currency", portfolio.currency)

    console.print(
        _responsive_panel(
            summary,
            title="Portfolio Overview",
            border_style="bright_cyan",
            padding=(1, 2),
        )
    )

    if not active_holdings:
        console.print(
            _responsive_panel(
                "[dim]No active holdings in this portfolio.[/dim]\n"
                "Add transactions from the portfolio menu to get started.",
                title="Holdings",
                border_style="green",
                padding=(1, 2),
            )
        )
        return

    # Holdings table
    table = Table(
        title="Active Holdings",
        title_style="bold bright_white",
        show_lines=True,
    )
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Company", style="white", no_wrap=True)
    table.add_column("Ticker", style="bright_cyan", no_wrap=True)
    table.add_column("Qty", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Avg Cost", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Invested", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Current", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Unrealized", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Realized", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Total P&L", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Status", style="bright_white", no_wrap=True)

    for index, holding in enumerate(active_holdings, start=1):
        qty_str = _format_decimal(holding.quantity)
        avg_cost_str = format_currency(holding.average_cost, portfolio.currency)
        invested_str = format_large_number(holding.total_invested)
        
        if holding.current_value is not None:
            current_str = format_large_number(holding.current_value)
            unrealized_str = _format_pnl(holding.unrealized_pnl)
            total_pnl_str = _format_pnl(holding.total_pnl)
        else:
            current_str = "[yellow]N/A[/yellow]"
            unrealized_str = "[yellow]N/A[/yellow]"
            total_pnl_str = _format_pnl(holding.realized_pnl)
        
        realized_str = _format_pnl(holding.realized_pnl)
        
        status_style = {
            HoldingStatus.ACTIVE: "green",
            HoldingStatus.PARTIAL: "yellow",
            HoldingStatus.CLOSED: "red",
        }.get(holding.status, "white")
        status_str = f"[{status_style}]{holding.status.value}[/{status_style}]"

        table.add_row(
            str(index),
            holding.company_name[:30],
            holding.ticker,
            qty_str,
            avg_cost_str,
            invested_str,
            current_str,
            unrealized_str,
            realized_str,
            total_pnl_str,
            status_str,
        )

    console.print(_responsive_panel(table, border_style="green", padding=(1, 2)))

    if include_closed and closed_holdings:
        _show_closed_holdings(closed_holdings, portfolio.currency)


def _show_closed_holdings(holdings: list[Holding], currency: str) -> None:
    """Display closed holdings table."""
    table = Table(
        title="Closed Holdings",
        title_style="bold bright_white",
        show_lines=True,
    )
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Company", style="white", no_wrap=True)
    table.add_column("Ticker", style="bright_cyan", no_wrap=True)
    table.add_column("Realized P&L", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Closed", style="bright_black", no_wrap=True)

    for index, holding in enumerate(holdings, start=1):
        table.add_row(
            str(index),
            holding.company_name[:30],
            holding.ticker,
            _format_pnl(holding.realized_pnl),
            holding.last_transaction_date.strftime("%d %b %Y"),
        )

    console.print(_responsive_panel(table, border_style="bright_black", padding=(1, 2)))


def show_portfolio_menu() -> None:
    """Display the portfolio management menu."""
    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column("Option", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Action", style="white")
    table.add_row("[bold bright_yellow][1][/bold bright_yellow]", "View Portfolio")
    table.add_row("[bold bright_yellow][2][/bold bright_yellow]", "Add Transaction")
    table.add_row("[bold bright_yellow][3][/bold bright_yellow]", "Update Prices")
    table.add_row("[bold bright_yellow][4][/bold bright_yellow]", "View Transactions")
    table.add_row("[bold bright_yellow][5][/bold bright_yellow]", "Export Portfolio")
    table.add_row("[bold bright_yellow][6][/bold bright_yellow]", "Portfolio Settings")
    table.add_row("[bold bright_yellow][7][/bold bright_yellow]", "Alerts Management")
    table.add_row("[bold bright_yellow][8][/bold bright_yellow]", "Risk Analytics")
    table.add_row("[bold bright_yellow][9][/bold bright_yellow]", "Back to Main Menu")
    console.print(
        _responsive_panel(
            Align.center(table),
            title="Portfolio Management",
            border_style="bright_magenta",
        )
    )


def ask_portfolio_menu_choice() -> int:
    """Ask the user for a portfolio menu choice."""
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select an option[/bold bright_cyan]",
        choices=["1", "2", "3", "4", "5", "6", "7", "8", "9"],
    )
    return choice


def ask_transaction_type() -> TransactionType:
    """Ask the user for transaction type."""
    console.print(
        _responsive_panel(
            "[1] BUY\n[2] SELL\n[3] DIVIDEND",
            title="Transaction Type",
            border_style="bright_blue",
        )
    )
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select type[/bold bright_cyan]",
        choices=["1", "2", "3"],
    )
    return {1: TransactionType.BUY, 2: TransactionType.SELL, 3: TransactionType.DIVIDEND}[choice]


def ask_transaction_details(transaction_type: TransactionType) -> dict:
    """Ask for transaction details based on type."""
    console.clear()
    console.rule(f"[bold cyan]Add {transaction_type.value} Transaction")
    
    ticker = Prompt.ask("Ticker symbol (e.g., RELIANCE)").strip().upper()
    exchange = Prompt.ask("Exchange", choices=["NSE", "BSE"], default="NSE").upper()
    company_name = Prompt.ask("Company name (optional)").strip() or ticker
    
    quantity_str = Prompt.ask("Quantity").strip()
    try:
        quantity = Decimal(quantity_str)
    except:
        show_error("Invalid quantity")
        return {}
    
    price_str = Prompt.ask("Price per share").strip()
    try:
        price_per_share = Decimal(price_str)
    except:
        show_error("Invalid price")
        return {}
    
    fees_str = Prompt.ask("Fees (brokerage, etc.)", default="0").strip()
    try:
        fees = Decimal(fees_str)
    except:
        fees = Decimal('0')
    
    taxes_str = Prompt.ask("Taxes (STT, stamp duty, etc.)", default="0").strip()
    try:
        taxes = Decimal(taxes_str)
    except:
        taxes = Decimal('0')
    
    date_str = Prompt.ask(
        "Date (YYYY-MM-DD) or press Enter for today",
        default=""
    ).strip()
    if date_str:
        try:
            date = datetime.fromisoformat(date_str).replace(tzinfo=timezone.utc)
        except:
            show_warning("Invalid date format, using today")
            date = datetime.now(timezone.utc)
    else:
        date = datetime.now(timezone.utc)
    
    notes = Prompt.ask("Notes (optional)").strip()
    
    return {
        "ticker": ticker,
        "exchange": exchange,
        "company_name": company_name,
        "quantity": quantity,
        "price_per_share": price_per_share,
        "fees": fees,
        "taxes": taxes,
        "date": date,
        "notes": notes,
        "transaction_type": transaction_type,
    }


def show_transaction_added(transaction: Transaction) -> None:
    """Show confirmation that transaction was added."""
    console.print(f"[green]Transaction added:[/green] {transaction.transaction_type.value} "
                  f"{transaction.quantity} {transaction.ticker} @ {transaction.price_per_share}")


def show_holding_transactions(holding: Holding) -> None:
    """Display all transactions for a holding."""
    if not holding.transactions:
        console.print(
            _responsive_panel(
                "[dim]No transactions recorded for this holding.[/dim]",
                title="Transaction History",
                border_style="yellow",
                padding=(1, 2),
            )
        )
        return

    table = Table(
        title=f"Transactions: {holding.company_name} ({holding.ticker})",
        title_style="bold bright_white",
        show_lines=True,
    )
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Date", style="bright_black", no_wrap=True)
    table.add_column("Type", style="bright_cyan", no_wrap=True)
    table.add_column("Qty", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Price", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Fees", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Taxes", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Total", style="bright_white", justify="right", no_wrap=True)
    table.add_column("Notes", style="bright_black")

    for index, txn in enumerate(holding.transactions, start=1):
        type_color = {
            TransactionType.BUY: "green",
            TransactionType.SELL: "red",
            TransactionType.DIVIDEND: "yellow",
        }.get(txn.transaction_type, "white")
        
        table.add_row(
            str(index),
            txn.date.strftime("%d %b %Y"),
            f"[{type_color}]{txn.transaction_type.value}[/{type_color}]",
            _format_decimal(txn.quantity),
            format_currency(txn.price_per_share, "INR"),
            format_currency(txn.fees, "INR"),
            format_currency(txn.taxes, "INR"),
            format_currency(txn.total_amount, "INR"),
            txn.notes[:30] if txn.notes else "",
        )

    console.print(_responsive_panel(table, border_style="cyan", padding=(1, 2)))


def show_portfolio_exported(path: str) -> None:
    """Show portfolio export confirmation."""
    console.print(f"[green]Portfolio exported to:[/green] {path}")


def show_enhanced_news(articles: list) -> None:
    """Display enhanced news articles with intelligence metadata."""
    if not articles:
        console.print(
            _responsive_panel(
                "No enhanced news articles found.",
                border_style="yellow",
            )
        )
        return

    table = Table(
        title=f"Enhanced News ({len(articles)})",
        title_style="bold bright_white",
        show_lines=True,
    )
    table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Sentiment", style="white", no_wrap=True)
    table.add_column("Category", style="bright_cyan", no_wrap=True)
    table.add_column("Relevance", style="green", justify="right", no_wrap=True)
    table.add_column("When", no_wrap=True)
    table.add_column("Source", style="cyan", no_wrap=True)
    table.add_column("Headline", style="white")

    from api.news_intelligence import NewsSentiment, NewsCategory
    sentiment_colors = {
        NewsSentiment.POSITIVE: "green",
        NewsSentiment.NEGATIVE: "red",
        NewsSentiment.NEUTRAL: "yellow",
    }

    for index, article in enumerate(articles, start=1):
        headline = article.headline
        if len(headline) > 70:
            headline = headline[:67] + "..."
        
        sent_color = sentiment_colors.get(article.sentiment, "white")
        sentiment_str = f"[{sent_color}]{article.sentiment.value.upper()}[/{sent_color}]"
        category_str = f"[{article.category.value}]"
        relevance_str = f"{article.relevance_score:.0%}"
        
        table.add_row(
            str(index),
            sentiment_str,
            category_str,
            relevance_str,
            article.relative_time,
            article.source,
            headline,
        )

    console.print(_responsive_panel(table, border_style="magenta"))


def show_news_summary_stats(stats: dict) -> None:
    """Display news intelligence summary statistics."""
    if not stats:
        return

    table = Table(title="News Intelligence Summary", title_style="bold bright_white", show_lines=False)
    table.add_column("Metric", style="bold bright_cyan", no_wrap=True)
    table.add_column("Value", style="bright_white")

    table.add_row("Total Articles", str(stats.get('total', 0)))
    table.add_row("Average Relevance", f"{stats.get('avg_relevance', 0):.0%}")

    # Categories
    categories = stats.get('categories', {})
    if categories:
        cat_str = ", ".join(f"{k}: {v}" for k, v in list(categories.items())[:5])
        table.add_row("Top Categories", cat_str)

    # Sentiments
    sentiments = stats.get('sentiments', {})
    if sentiments:
        sent_parts = []
        for sent in ['positive', 'negative', 'neutral']:
            if sent in sentiments:
                color = {'positive': 'green', 'negative': 'red', 'neutral': 'yellow'}[sent]
                sent_parts.append(f"[{color}]{sent}: {sentiments[sent]}[/{color}]")
        table.add_row("Sentiment Breakdown", "  ".join(sent_parts))

    # Top sectors
    sectors = stats.get('top_sectors', {})
    if sectors:
        sector_str = ", ".join(f"{k}: {v}" for k, v in list(sectors.items())[:5])
        table.add_row("Top Sectors", sector_str)

    # Top sources
    sources = stats.get('top_sources', {})
    if sources:
        source_str = ", ".join(f"{k}: {v}" for k, v in list(sources.items())[:5])
        table.add_row("Top Sources", source_str)

    console.print(_responsive_panel(table, border_style="bright_magenta", padding=(1, 2)))
    console.print("\n[bright_black]Press Enter to continue...[/bright_black]")
    console.input()


def _format_indicator_value(ind: IndicatorReading, currency: str = "INR") -> str:
    """Format an indicator value for display."""
    if ind.value is None:
        return "[dim]N/A[/dim]"
    if ind.unit == "₹" or ind.unit == "INR":
        return format_currency(ind.value, currency)
    if ind.unit == "%":
        return f"{ind.value:.2f}%"
    if ind.unit == "ratio":
        return f"{ind.value:.4f}"
    return f"{ind.value:.2f}"


def _get_trend_style(trend: TrendRegime | None) -> str:
    """Get Rich style for trend regime."""
    if trend is None:
        return "bright_black"
    if trend == TrendRegime.UPTREND:
        return "bold green"
    if trend == TrendRegime.DOWNTREND:
        return "bold red"
    return "bold yellow"


def _get_momentum_style(momentum: MomentumState | None) -> str:
    """Get Rich style for momentum state."""
    if momentum is None:
        return "bright_black"
    if momentum == MomentumState.STRENGTHENING:
        return "bold green"
    if momentum == MomentumState.WEAKENING:
        return "bold red"
    return "bold yellow"


def _render_timeframe_summary(summary: TimeframeSummary, currency: str = "INR") -> Panel:
    """Render a single timeframe summary as a panel."""
    trend_style = _get_trend_style(summary.trend_regime)
    momentum_style = _get_momentum_style(summary.momentum_state)
    
    trend_text = summary.trend_regime.value if summary.trend_regime else "N/A"
    momentum_text = summary.momentum_state.value if summary.momentum_state else "N/A"
    price_text = format_currency(summary.current_price, currency) if summary.current_price else "N/A"
    
    # Build indicator table
    ind_table = Table(show_header=True, box=None, padding=(0, 1))
    ind_table.add_column("Indicator", style="bold bright_cyan", no_wrap=True)
    ind_table.add_column("Value", style="bright_white", justify="right")
    ind_table.add_column("Explanation", style="bright_white")
    
    # Key indicators in order
    key_indicators = [
        "SMA 20", "SMA 50", "SMA 200",
        "EMA 12", "EMA 26",
        "RSI 14",
        "MACD",
        "Bollinger Bands",
        "ATR 14",
    ]
    
    for name in key_indicators:
        ind = next((i for i in summary.indicators if i.name == name), None)
        if ind:
            val = _format_indicator_value(ind, currency)
            # Truncate explanation for table
            expl = ind.explanation[:80] + "..." if len(ind.explanation) > 80 else ind.explanation
            ind_table.add_row(name, val, expl)
    
    # Support/Resistance
    sr_table = Table(show_header=True, box=None, padding=(0, 1))
    sr_table.add_column("Type", style="bold bright_cyan", no_wrap=True)
    sr_table.add_column("Price", style="bright_white", justify="right")
    sr_table.add_column("Strength", style="bright_white", justify="right")
    sr_table.add_column("Explanation", style="bright_white")
    
    for level in summary.support_levels[:3]:
        sr_table.add_row(
            "[green]Support[/green]",
            format_currency(level.price, currency),
            f"{level.strength:.0%}",
            level.explanation[:60] + "..." if len(level.explanation) > 60 else level.explanation
        )
    for level in summary.resistance_levels[:3]:
        sr_table.add_row(
            "[red]Resistance[/red]",
            format_currency(level.price, currency),
            f"{level.strength:.0%}",
            level.explanation[:60] + "..." if len(level.explanation) > 60 else level.explanation
        )
    
    content = Table.grid(padding=(0, 1))
    content.add_column()
    
    # Header row
    header = Table.grid(padding=(0, 2))
    header.add_column(style="bold bright_cyan", justify="right")
    header.add_column()
    header.add_row("Trend", f"[{trend_style}]{trend_text}[/{trend_style}]")
    header.add_row("Momentum", f"[{momentum_style}]{momentum_text}[/{momentum_style}]")
    header.add_row("Price", f"[bold bright_white]{price_text}[/bold bright_white]")
    
    content.add_row(header)
    content.add_row(Text(""))
    content.add_row(Text("Key Indicators", style="bold bright_magenta"))
    content.add_row(ind_table)
    content.add_row(Text(""))
    content.add_row(Text("Support & Resistance", style="bold bright_magenta"))
    content.add_row(sr_table)
    
    if summary.explanation:
        content.add_row(Text(""))
        content.add_row(Text(summary.explanation, style="bright_black"))
    
    return _responsive_panel(
        content,
        title=f"{summary.timeframe_label}",
        border_style="bright_blue",
        padding=(1, 2),
    )


def display_technical_analysis(report: TechnicalAnalysisReport) -> None:
    """Display complete technical analysis report using Rich panels and tables.
    
    Shows:
    - Trend Regime, Momentum State, and Multi-Timeframe Summary
    - Key Indicators table with educational explanations
    - Support & Resistance pivot levels
    """
    currency = "INR"  # Default, could be extracted from report if needed
    
    console.clear()
    
    # Overall header
    console.rule(f"[bold cyan]Technical Analysis: {report.ticker}", style="bright_cyan")
    console.print(f"[bright_black]Primary Timeframe: {report.timeframe_label}[/bright_black]")
    
    if report.overall_explanation:
        console.print(f"[bright_black]{report.overall_explanation}[/bright_black]")
    
    console.print()
    
    # Primary timeframe
    console.print(_render_timeframe_summary(report.primary, currency))
    
    # Multi-timeframe summaries
    if report.multi_timeframe:
        console.print()
        console.print(Text("Multi-Timeframe Alignment", style="bold bright_magenta"))
        console.print()
        
        # Create a grid of timeframe cards
        for label, summary in report.multi_timeframe.items():
            console.print(_render_timeframe_summary(summary, currency))
            console.print()
    
    console.print("\n[bright_black]Press Enter to continue...[/bright_black]")
    console.input()


# ============================================================
# Stock Screener Display
# ============================================================

def display_screener_results(results: list, criteria) -> None:
    """Display screener results in a formatted table.

    Args:
        results: List of ScreenerResult objects.
        criteria: ScreenerCriteria used for screening.
    """
    from api.screener import ScreenerResult, format_screener_result

    if not results:
        console.print("\n[yellow]No stocks matched the screening criteria.[/yellow]")
        console.print("[dim]Try relaxing filters or selecting a different preset.[/dim]")
        console.print("\n[bright_black]Press Enter to continue...[/bright_black]")
        console.input()
        return

    # Build results table
    table = Table(show_header=True, header_style="bold bright_cyan", box=None, padding=(0, 1))
    table.add_column("Symbol", style="bold bright_white", no_wrap=True)
    table.add_column("Name", style="bright_white", min_width=20)
    table.add_column("Exch", style="bright_blue", justify="center")
    table.add_column("Sector", style="bright_magenta", min_width=18)
    table.add_column("Price", style="bright_green", justify="right")
    table.add_column("Change %", style="bright_yellow", justify="right")
    table.add_column("P/E", style="bright_cyan", justify="right")
    table.add_column("ROE %", style="bright_magenta", justify="right")
    table.add_column("Mkt Cap (Cr)", style="bright_blue", justify="right")
    table.add_column("Grade", style="bold bright_white", justify="center")

    for result in results:
        # Format change with color
        change_str = f"{result.change_pct:+.2f}%"
        if result.change_pct >= 0:
            change_str = f"[green]{change_str}[/green]"
        else:
            change_str = f"[red]{change_str}[/red]"

        # Format price
        price_str = f"₹{result.price:,.2f}" if result.exchange != "US" else f"${result.price:,.2f}"
        pe_str = f"{result.pe_ratio:.1f}" if result.pe_ratio else "N/A"
        roe_str = f"{result.roe:.1f}%" if result.roe else "N/A"
        mcap_str = f"{result.market_cap:,.0f}" if result.market_cap else "N/A"
        grade = result.health_grade or "N/A"

        # Color grade
        if grade == "A":
            grade = f"[bold green]{grade}[/bold green]"
        elif grade == "B":
            grade = f"[bold bright_green]{grade}[/bold bright_green]"
        elif grade == "C":
            grade = f"[bold yellow]{grade}[/bold yellow]"
        elif grade == "D":
            grade = f"[bold orange3]{grade}[/bold orange3]"
        elif grade in ("E", "F"):
            grade = f"[bold red]{grade}[/bold red]"

        table.add_row(
            result.symbol,
            result.name[:25],
            result.exchange,
            result.sector[:18],
            price_str,
            change_str,
            pe_str,
            roe_str,
            mcap_str,
            grade,
        )

    # Criteria summary
    crit_parts = []
    if criteria.exchange != "ALL":
        crit_parts.append(f"Exchange: {criteria.exchange}")
    if criteria.sector:
        crit_parts.append(f"Sector: {criteria.sector}")
    if criteria.min_pe or criteria.max_pe:
        pe_range = f"P/E: {criteria.min_pe or 0}-{criteria.max_pe or '∞'}"
        crit_parts.append(pe_range)
    if criteria.min_roe:
        crit_parts.append(f"Min ROE: {criteria.min_roe}%")
    if criteria.min_market_cap or criteria.max_market_cap:
        mc_range = f"Mkt Cap: {criteria.min_market_cap or 0}-{criteria.max_market_cap or '∞'} Cr"
        crit_parts.append(mc_range)
    if criteria.min_rsi or criteria.max_rsi:
        rsi_range = f"RSI: {criteria.min_rsi or 0}-{criteria.max_rsi or 100}"
        crit_parts.append(rsi_range)
    if criteria.trend_regime:
        crit_parts.append(f"Trend: {criteria.trend_regime}")

    crit_text = " | ".join(crit_parts) if crit_parts else "(no filters)"

    console.print(f"\n[bold bright_cyan]Stock Screener Results[/bold bright_cyan] - {crit_text}")
    console.print(f"[dim]Preset: {criteria.name} | Found {len(results)} matches (limit: {criteria.limit})[/dim]\n")
    console.print(table)
    console.print("\n[bright_black]Press Enter to continue...[/bright_black]")
    console.input()


def display_multi_year_fundamentals(report) -> None:
    """Display multi-year financial statements, ratios, strengths, and red flags."""
    from rich.panel import Panel
    from rich.table import Table
    from rich import box

    def _fmt_num(val, suffix: str = "", scale: float = 1.0) -> str:
        if val is None:
            return "[dim]N/A[/dim]"
        v = val / scale
        return f"{v:,.2f}{suffix}"

    def _fmt_amt(val) -> str:
        if val is None:
            return "[dim]N/A[/dim]"
        abs_v = abs(val)
        sign = "-" if val < 0 else ""
        if abs_v >= 1e7:
            return f"{sign}{abs_v / 1e7:,.2f} Cr"
        if abs_v >= 1e5:
            return f"{sign}{abs_v / 1e5:,.2f} L"
        return f"{val:,.0f}"

    console.print(
        Panel(
            f"[bold cyan]Multi-Year Financial Statements & Ratios — {report.ticker}[/bold cyan]",
            box=box.ROUNDED,
        )
    )

    # 1. Annual Statements Table
    periods = getattr(report, "periods", []) or []
    if periods:
        stmt_table = Table(title="Annual Financial Trajectory", box=box.SIMPLE_HEAVY, show_lines=False)
        stmt_table.add_column("Metric", style="bold")
        for p in periods:
            stmt_table.add_column(str(getattr(p, "fiscal_year", "")), justify="right")

        rows = [
            ("Revenue", "revenue"),
            ("Operating Income", "operating_income"),
            ("Net Income", "net_income"),
            ("Operating Cash Flow", "operating_cash_flow"),
            ("Free Cash Flow", "free_cash_flow"),
            ("Total Debt", "total_debt"),
            ("Stockholders Equity", "stockholders_equity"),
        ]
        for label, attr in rows:
            stmt_table.add_row(label, *[_fmt_amt(getattr(p, attr, None)) for p in periods])
        stmt_table.add_row("EPS", *[_fmt_num(getattr(p, "eps", None)) for p in periods])
        console.print(stmt_table)

    # 2. Key Ratios & CAGR Table
    ratio_table = Table(title="Growth, Efficiency, Cash Flow & Solvency", box=box.SIMPLE_HEAVY)
    ratio_table.add_column("Pillar", style="cyan")
    ratio_table.add_column("Metric", style="bold")
    ratio_table.add_column("Value", justify="right")

    metrics = [
        ("Growth", "3Y Revenue CAGR", _fmt_num(getattr(report, "revenue_cagr_3y", None), "%")),
        ("Growth", "3Y Net Income CAGR", _fmt_num(getattr(report, "net_income_cagr_3y", None), "%")),
        ("Growth", "3Y Operating Profit CAGR", _fmt_num(getattr(report, "operating_profit_cagr_3y", None), "%")),
        ("Growth", "EPS YoY Growth", _fmt_num(getattr(report, "eps_yoy_growth", None), "%")),
        ("Profitability", "Gross Margin", _fmt_num(getattr(report, "gross_margin", None), "%")),
        ("Profitability", "Operating Margin", _fmt_num(getattr(report, "operating_margin", None), "%")),
        ("Profitability", "Net Margin", _fmt_num(getattr(report, "net_margin", None), "%")),
        ("Efficiency", "ROE", _fmt_num(getattr(report, "roe", None), "%")),
        ("Efficiency", "ROCE", _fmt_num(getattr(report, "roce", None), "%")),
        ("Cash Flow", "Latest Free Cash Flow", _fmt_amt(getattr(report, "latest_fcf", None))),
        ("Cash Flow", "FCF Margin", _fmt_num(getattr(report, "fcf_margin", None), "%")),
        ("Cash Flow", "Cash Conversion (OCF/NI)", _fmt_num(getattr(report, "cash_conversion_ratio", None), "x")),
        ("Solvency", "Debt / Equity", _fmt_num(getattr(report, "debt_to_equity", None), "x")),
        ("Solvency", "Interest Coverage", _fmt_num(getattr(report, "interest_coverage", None), "x")),
        ("Solvency", "Current Ratio", _fmt_num(getattr(report, "current_ratio", None), "x")),
        ("Solvency", "Net Debt / EBITDA", _fmt_num(getattr(report, "net_debt_to_ebitda", None), "x")),
        ("Dividends", "Dividend Payout Ratio", _fmt_num(getattr(report, "dividend_payout_ratio", None), "%")),
        ("Dividends", "Consecutive Dividend Years", str(getattr(report, "consecutive_dividend_years", 0))),
    ]
    for pillar, name, val in metrics:
        ratio_table.add_row(pillar, name, val)
    console.print(ratio_table)

    # 3. Strengths & Red Flags
    strengths = getattr(report, "strengths", []) or []
    red_flags = getattr(report, "red_flags", []) or []
    if strengths:
        console.print("[bold green]Strengths:[/bold green]")
        for s in strengths:
            console.print(f"  [green]•[/green] {s}")
    if red_flags:
        console.print("[bold red]Red Flags:[/bold red]")
        for rf in red_flags:
            console.print(f"  [red]•[/red] {rf}")


def display_backtest_result(result: BacktestResult) -> None:
    """Display backtest results with KPI table, benchmark comparison, and trades.

    Args:
        result: BacktestResult object from run_backtest.
    """
    console.clear()
    
    # Strategy name display
    strategy_names = {
        StrategyType.SMA_CROSSOVER: "SMA Crossover",
        StrategyType.RSI_MEAN_REVERSION: "RSI Mean Reversion",
        StrategyType.MACD_CROSSOVER: "MACD Crossover",
        StrategyType.BOLLINGER_BANDS: "Bollinger Bands",
    }
    strategy_display = strategy_names.get(result.strategy, result.strategy.value)
    
    console.rule(f"[bold cyan]Backtest Results: {result.ticker} — {strategy_display}")
    console.print(f"[bright_black]Period: {result.period} | Initial Capital: {format_currency(result.initial_capital, 'INR')}[/bright_black]")
    console.print(f"[bright_black]Parameters: {result.params}[/bright_black]")
    console.print()

    # KPI Summary Table
    kpi_table = Table(title="Key Performance Indicators", show_header=True, show_lines=True)
    kpi_table.add_column("Metric", style="bold bright_cyan", no_wrap=True)
    kpi_table.add_column("Strategy", justify="right", style="bright_white")
    kpi_table.add_column("Benchmark (Buy & Hold)", justify="right", style="bright_black")
    kpi_table.add_column("Alpha", justify="right", style="bold bright_yellow")

    # Format helper
    def fmt_pct(val: float) -> str:
        color = "green" if val >= 0 else "red"
        return f"[{color}]{val:+.2f}%[/{color}]"

    def fmt_val(val: float) -> str:
        return f"{val:.2f}"

    kpi_table.add_row("Total Return", fmt_pct(result.total_return_pct), fmt_pct(result.benchmark_return_pct), fmt_pct(result.alpha_pct))
    kpi_table.add_row("CAGR", fmt_pct(result.cagr_pct), "-", "-")
    kpi_table.add_row("Sharpe Ratio", fmt_val(result.sharpe_ratio), "-", "-")
    kpi_table.add_row("Max Drawdown", fmt_pct(-result.max_drawdown_pct), "-", "-")
    kpi_table.add_row("Final Equity", format_currency(result.final_equity, 'INR'), format_currency(result.initial_capital * (1 + result.benchmark_return_pct / 100), 'INR'), "-")

    console.print(kpi_table)
    console.print()

    # Trade Statistics Table
    stats_table = Table(title="Trade Statistics", show_header=True, show_lines=True)
    stats_table.add_column("Metric", style="bold bright_cyan", no_wrap=True)
    stats_table.add_column("Value", justify="right", style="bright_white")

    stats_table.add_row("Total Trades", str(result.total_trades))
    stats_table.add_row("Win Rate", fmt_pct(result.win_rate_pct))
    stats_table.add_row("Profit Factor", f"{result.profit_factor:.2f}" if result.profit_factor is not None else "N/A")
    stats_table.add_row("Avg Trade Return", fmt_pct(result.avg_trade_return_pct))

    console.print(stats_table)
    console.print()

    # Recent Trades Table
    if result.trades:
        trades_table = Table(title=f"Recent Trades (showing last 10 of {result.total_trades})", show_header=True, show_lines=True)
        trades_table.add_column("#", style="bold yellow", justify="right", no_wrap=True)
        trades_table.add_column("Entry Date", style="bright_white", no_wrap=True)
        trades_table.add_column("Exit Date", style="bright_white", no_wrap=True)
        trades_table.add_column("Entry Price", justify="right", style="bright_white")
        trades_table.add_column("Exit Price", justify="right", style="bright_white")
        trades_table.add_column("Shares", justify="right", style="bright_white")
        trades_table.add_column("P&L", justify="right", style="bright_white")
        trades_table.add_column("Return %", justify="right", style="bright_white")
        trades_table.add_column("Days Held", justify="right", style="bright_white")

        recent_trades = result.trades[-10:] if len(result.trades) > 10 else result.trades
        for idx, trade in enumerate(recent_trades, start=max(1, len(result.trades) - 9)):
            pnl_color = "green" if trade.pnl >= 0 else "red"
            trades_table.add_row(
                str(idx),
                trade.entry_date,
                trade.exit_date,
                format_currency(trade.entry_price, 'INR'),
                format_currency(trade.exit_price, 'INR'),
                f"{trade.shares:.4f}",
                f"[{pnl_color}]{format_currency(trade.pnl, 'INR')}[/{pnl_color}]",
                f"[{pnl_color}]{trade.return_pct:+.2f}%[/{pnl_color}]",
                str(trade.holding_days),
            )

        console.print(trades_table)
    else:
        console.print("[yellow]No trades executed during the backtest period.[/yellow]")

    console.print()
    console.print("[bright_black]Press Enter to continue...[/bright_black]")
    console.input()


def display_ticker_comparison(report) -> None:
    """Render a side-by-side multi-ticker comparison matrix with category leaders."""
    console.clear()
    show_header()
    if not report or not getattr(report, "rows", None):
        show_warning("No comparison data available.")
        console.input("\n[bright_black]Press Enter to continue...[/bright_black]")
        return

    table = Table(
        title=f"Multi-Ticker Comparison ({report.period.upper()})",
        border_style="bright_cyan",
        header_style="bold bright_white",
    )
    table.add_column("Metric", style="bold cyan", no_wrap=True)
    for row in report.rows:
        table.add_column(row.ticker, justify="right", style="bright_white")

    metrics = [
        ("Current Price", "current_price", lambda v: f"{v:,.2f}"),
        ("1M Return", "return_1m", lambda v: f"{v:+.2f}%"),
        ("3M Return", "return_3m", lambda v: f"{v:+.2f}%"),
        ("1Y Return", "return_1y", lambda v: f"{v:+.2f}%"),
        ("Volatility (Ann.)", "volatility", lambda v: f"{v:.2f}%"),
        ("Sharpe Ratio", "sharpe_ratio", lambda v: f"{v:.2f}"),
        ("Market Cap", "market_cap", lambda v: f"{v/1e9:,.2f}B" if v >= 1e9 else f"{v/1e6:,.2f}M"),
        ("P/E Ratio", "pe_ratio", lambda v: f"{v:.2f}"),
        ("P/B Ratio", "pb_ratio", lambda v: f"{v:.2f}"),
        ("ROE", "roe", lambda v: f"{v:.2f}%"),
        ("ROCE", "roce", lambda v: f"{v:.2f}%"),
        ("3Y Rev CAGR", "revenue_cagr_3y", lambda v: f"{v:+.2f}%"),
        ("FCF Margin", "fcf_margin", lambda v: f"{v:.2f}%"),
        ("Debt / Equity", "debt_to_equity", lambda v: f"{v:.2f}"),
        ("Dividend Yield", "dividend_yield", lambda v: f"{v:.2f}%"),
        ("Composite Score", "composite_score", lambda v: f"{v:.1f} / 100"),
    ]
    leaders = getattr(report, "category_leaders", {}) or {}
    for label, attr, fmt in metrics:
        cells = []
        for row in report.rows:
            val = getattr(row, attr, None)
            if val is None:
                cells.append("[bright_black]N/A[/bright_black]")
            else:
                formatted = fmt(val)
                if leaders.get(attr) == row.ticker:
                    formatted = f"[bold bright_green]★ {formatted}[/bold bright_green]"
                cells.append(formatted)
        table.add_row(label, *cells)

    console.print(table)
    console.print("\n[bright_black]★ = Category leader | Press Enter to continue...[/bright_black]")
    console.input()
