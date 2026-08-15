"""Rich terminal display helpers for StockSense."""

from __future__ import annotations

import random
from collections.abc import Iterable
from datetime import datetime, time, timedelta, timezone

from rich.align import Align
from rich.console import Console
from rich.panel import Panel
from rich.prompt import IntPrompt, Prompt
from rich.table import Table
from rich.text import Text

from api.market import MarketIndex
from core.metadata import APP_VERSION
from api.news import NewsArticle
from core.search import ListedCompany
from api.stock import StockInfo
from utils.utils import (
    format_currency,
    format_large_number,
    format_percent,
    format_plain_number,
)


console = Console()
IST = timezone(timedelta(hours=5, minutes=30))
_last_loading_message: str | None = None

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
                    Text(BANNER, style="bold bright_cyan"),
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
    table.add_row("[bold bright_yellow][6][/bold bright_yellow]", "Exit")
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
        choices=["1", "2", "3", "4", "5", "6"],
    )
    labels = {
        1: "Search Stock",
        2: "Export Previous Result",
        3: "About",
        4: "Refresh Dashboard",
        5: "Session Statistics",
        6: "Exit",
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
