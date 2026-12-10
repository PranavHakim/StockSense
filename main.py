"""StockSense terminal application."""

from __future__ import annotations

import argparse
import logging
import time
import webbrowser
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from requests import RequestException
from rich.prompt import Prompt

from ui.display import (
    ask_article_count,
    ask_article_to_open,
    ask_company_selection,
    ask_exchange,
    ask_menu_choice,
    ask_portfolio_menu_choice,
    ask_stock_name,
    ask_transaction_details,
    ask_transaction_type,
    ask_watchlist_selection,
    build_loading_message,
    console,
    show_about,
    show_business_summary,
    show_company_matches,
    show_company_profile,
    show_error,
    show_exit_message,
    show_financial_metrics,
    show_footer,
    show_header,
    show_main_menu,
    show_market_overview,
    show_market_movers,
    show_global_indices,
    show_commodities,
    show_currency_rates,
    show_news,
    show_no_results,
    show_portfolio,
    show_portfolio_menu,
    show_session_statistics,
    show_shareholding_pattern,
    show_quarterly_results,
    show_dividend_history,
    show_historical_chart,
    show_stock_info,
    show_success,
    show_transaction_added,
    show_watchlist,
    show_watchlist_empty,
    show_startup_splash,
    show_warning,
    show_holding_transactions,
    show_portfolio_exported,
    show_enhanced_news,
    show_news_summary_stats,
    display_technical_analysis,
    display_screener_results,
    display_multi_year_fundamentals,
    display_backtest_result,
)
from export import export_result_to_excel
from api.market import MarketIndex, fetch_commodities, fetch_currency_rates, fetch_global_indices, fetch_market_movers, fetch_market_overview
from api.news import NewsArticle, NewsError, fetch_stock_news
from api.news_intelligence import (
    EnhancedNewsArticle,
    NewsCategory,
    NewsSentiment,
    fetch_enhanced_stock_news,
    get_news_summary_stats,
)
from api.ai_summary import (
    AIError,
    StockSummary,
    NewsSummary,
    generate_stock_summary,
    generate_news_summary,
    is_ai_available,
)
from api.analytics import (
    FundamentalAnalysis,
    HealthGrade,
    SignalStrength,
    analyze_stock_fundamentals,
    compare_with_peers,
    format_fundamental_analysis,
    CorrelationMatrix,
    VaRResult,
    SectorExposure,
    HoldingRisk,
    PortfolioRisk,
    analyze_portfolio_risk,
    calculate_correlation_matrix,
)
from utils.paths import log_file
from core.search import CompanySearchEngine, CompanySearchError, ListedCompany
from core.watchlist import (
    WatchlistEntry,
    add_to_watchlist,
    is_in_watchlist,
    load_watchlist,
    remove_from_watchlist,
)
from core.alerts import (
    Alert,
    AlertType,
    AlertCondition,
    AlertStatus,
    load_alerts,
    save_alerts,
    add_alert,
    remove_alert,
    check_all_alerts,
)
from api.stock import StockDataError, StockInfo, fetch_dividend_history, fetch_historical_prices, fetch_quarterly_results, fetch_shareholding_pattern, fetch_stock_info
from core.cache_config import apply_cli_overrides
from core.settings import get_settings
from ui.charts import (
    PricePoint,
    create_ascii_chart,
    create_candlestick_chart,
    generate_braille_sparkline,
    generate_sparkline,
)


MAX_HISTORY = 10
LOG_FILE = log_file()

# AI availability flag (checked at startup)
_AI_AVAILABLE = False


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    """Parse command-line arguments."""
    parser = argparse.ArgumentParser(
        description="StockSense — Terminal stock research tool",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument(
        "--gui",
        action="store_true",
        help="Launch the PySide6 desktop GUI instead of the terminal interface",
    )
    parser.add_argument(
        "--no-cache",
        action="store_true",
        help="Disable all caching; always fetch fresh data",
    )
    parser.add_argument(
        "--force-refresh",
        action="store_true",
        help="Bypass cache for this run; fetch fresh data but still cache results",
    )
    parser.add_argument(
        "--cache-ttl-stock",
        type=int,
        metavar="SECONDS",
        help="Override cache TTL for stock data (default: 300s)",
    )
    parser.add_argument(
        "--cache-ttl-news",
        type=int,
        metavar="SECONDS",
        help="Override cache TTL for news (default: 600s)",
    )
    parser.add_argument(
        "--cache-ttl-market",
        type=int,
        metavar="SECONDS",
        help="Override cache TTL for market data (default: 120s)",
    )
    return parser.parse_args(argv)


@dataclass(slots=True)
class SessionState:
    """Canonical runtime state shared across the main loop and submenus.

    Replaces the previously scattered module-level and local state
    (`previous_stock`, `previous_news`, `search_count`, `company_count`,
    `export_count`, `SEARCH_HISTORY`, `market_cache`) with a single object
    so every code path mutates the same canonical state.
    """

    session_start: datetime
    previous_stock: StockInfo | None = None
    previous_news: list[NewsArticle] = field(default_factory=list)
    search_count: int = 0
    company_count: int = 0
    export_count: int = 0
    search_history: list[str] = field(default_factory=list)
    market_cache: list[MarketIndex] = field(default_factory=list)

    def add_to_search_history(self, company: str) -> None:
        """Store the latest successful searches."""
        if company in self.search_history:
            self.search_history.remove(company)

        self.search_history.insert(0, company)
        del self.search_history[MAX_HISTORY:]

    def refresh_market_cache(self) -> None:
        """Refresh the market overview cache."""
        self.market_cache = fetch_market_overview()


def configure_logging() -> None:
    """Configure application logging for runtime errors."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.ERROR,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def _market_status_label(now: datetime) -> str:
    """Return OPEN/CLOSED for NSE/BSE based on IST weekday/time.

    Mirrors the dashboard status rule (Mon-Fri, 9:15-15:30 IST).
    """
    weekday = now.weekday()
    if weekday < 5 and 9 * 60 + 15 <= now.hour * 60 + now.minute <= 15 * 60 + 30:
        return "OPEN"
    return "CLOSED"


def _build_init_lines(search_engine: CompanySearchEngine, state: SessionState) -> list[str]:
    """Build system-initialization status lines from real startup results.

    Nothing is fabricated: company count comes from the loaded database,
    indices count from the market cache, and NSE/BSE status from IST time.
    """
    ist_now = datetime.now(timezone(timedelta(hours=5, minutes=30)))
    status = _market_status_label(ist_now)
    indices = len(getattr(state, "market_cache", []) or [])
    return [
        "> Initializing StockSense core............... OK",
        f"> Loading research database................. OK  ({len(search_engine)} companies)",
        f"> Connecting to market data.................. OK  ({indices} indices)",
        f"> Checking market status.................... {status}",
        f"> NSE ....................................... {status}",
        f"> BSE ....................................... {status}",
        "> Ready.",
    ]


def main(argv: list[str] | None = None) -> None:
    """Run the StockSense application."""
    global _AI_AVAILABLE
    args = parse_args(argv)
    apply_cli_overrides(
        no_cache=args.no_cache,
        force_refresh=args.force_refresh,
        cache_ttl_stock=args.cache_ttl_stock,
        cache_ttl_news=args.cache_ttl_news,
        cache_ttl_market=args.cache_ttl_market,
    )
    configure_logging()
    
    # If --gui flag is provided, launch the PySide6 GUI
    if args.gui:
        from gui import launch_gui
        from core.settings import get_settings
        settings = get_settings()
        return launch_gui(settings)
    
    # Check AI availability once at startup
    _AI_AVAILABLE = is_ai_available()
    
    state = SessionState(session_start=datetime.now())

    try:
        try:
            with console.status(
                build_loading_message("Searching company database..."),
                spinner="dots",
            ):
                search_engine = CompanySearchEngine.load_from_csv()
                state.refresh_market_cache()
        except CompanySearchError as exc:
            logging.exception("Company database failed to load.")
            show_error(str(exc))
            return

        show_startup_splash(_build_init_lines(search_engine, state))

        while True:
            console.clear()
            show_header()
            show_market_overview(state.market_cache)
            show_main_menu()
            show_footer()

            choice = ask_menu_choice()

            if choice == 1:
                if handle_stock_search(state, search_engine):
                    state.search_count += 1
                    state.company_count += 1

            elif choice == 2:
                handle_export(state)

            elif choice == 3:
                console.clear()
                show_about()

            elif choice == 4:
                state.refresh_market_cache()
                show_success("Market dashboard refreshed.")
                console.input("\nPress Enter to continue...")
                continue

            elif choice == 5:
                console.clear()
                show_session_statistics(
                    state.session_start,
                    state.search_count,
                    state.company_count,
                    state.export_count,
                    state.search_history,
                )

            elif choice == 6:
                handle_market_movers()

            elif choice == 7:
                handle_global_indices()

            elif choice == 8:
                handle_commodities()

            elif choice == 9:
                handle_currency_rates()

            elif choice == 10:
                handle_watchlist_view(state, search_engine)

            elif choice == 11:
                handle_portfolio_menu(state)

            elif choice == 12:
                handle_stock_screener(state)

            elif choice == 13:
                handle_strategy_backtester(state, search_engine)

            elif choice == 14:
                handle_ticker_comparison(state, search_engine)

            elif choice == 15:
                show_exit_message()
                time.sleep(1)
                break

            if choice not in (3, 4, 5, 12, 13, 14):
                show_footer()
                console.input("\nPress Enter to continue...")

    except KeyboardInterrupt:
        console.print()
        show_warning("StockSense closed safely.")

    except Exception as exc:
        logging.exception("Unexpected application error.")
        show_error(f"Something unexpected happened: {exc}")


def handle_market_movers() -> None:
    """Fetch and display the top market gainers and losers.

    Sources genuine market-wide Indian movers from the yfinance screener
    (NSE and BSE equities sorted by daily percent change).
    """
    try:
        with console.status(
            build_loading_message("Scanning market movers..."),
            spinner="dots",
        ):
            gainers, losers = fetch_market_movers()
    except Exception as exc:
        logging.exception("Market movers fetch failed.")
        show_error(f"Could not fetch market movers: {exc}")
        return

    if not gainers and not losers:
        show_warning("Market movers data is unavailable right now.")
        return

    console.clear()
    show_market_movers(gainers, losers)
    console.print("\n[bright_black]Press Enter to return...[/bright_black]")
    console.input()


def handle_global_indices() -> None:
    """Fetch and display major global market indices."""
    try:
        with console.status(
            build_loading_message("Fetching global indices..."),
            spinner="dots",
        ):
            indices = fetch_global_indices()
    except Exception as exc:
        logging.exception("Global indices fetch failed.")
        show_error(f"Could not fetch global indices: {exc}")
        return

    console.clear()
    show_global_indices(indices)
    if indices:
        console.print("\n[bright_black]Press Enter to return...[/bright_black]")
        console.input()


def handle_commodities() -> None:
    """Fetch and display commodity futures prices."""
    try:
        with console.status(
            build_loading_message("Fetching commodities..."),
            spinner="dots",
        ):
            commodities = fetch_commodities()
    except Exception as exc:
        logging.exception("Commodities fetch failed.")
        show_error(f"Could not fetch commodities: {exc}")
        return

    console.clear()
    show_commodities(commodities)
    if commodities:
        console.print("\n[bright_black]Press Enter to return...[/bright_black]")
        console.input()


def handle_currency_rates() -> None:
    """Fetch and display currency exchange rates against the Rupee."""
    try:
        with console.status(
            build_loading_message("Fetching currency rates..."),
            spinner="dots",
        ):
            rates = fetch_currency_rates()
    except Exception as exc:
        logging.exception("Currency rates fetch failed.")
        show_error(f"Could not fetch currency rates: {exc}")
        return

    console.clear()
    show_currency_rates(rates)
    if rates:
        console.print("\n[bright_black]Press Enter to return...[/bright_black]")
        console.input()


def handle_stock_search(
    state: SessionState,
    search_engine: CompanySearchEngine,
) -> bool:
    """Fetch and display stock data and news, updating canonical session state.

    Returns ``True`` when a company was successfully searched and shown,
    ``False`` when the search was cancelled or failed before a result.
    """
    selected_exchange = {1: "NSE", 2: "BSE"}[ask_exchange()]
    stock_query = ask_stock_name(search_engine.get_random_examples())

    if not stock_query:
        show_warning("Search cancelled because no stock was entered.")
        return False

    selected_company = select_company(
        search_engine,
        stock_query,
        selected_exchange,
    )
    if selected_company is None:
        return False

    try:
        with console.status(
            build_loading_message("Fetching stock data..."),
            spinner="dots",
        ):
            stock = fetch_stock_info(selected_company.yahoo_ticker)
    except StockDataError as exc:
        logging.exception("Stock data error.")
        show_error(f"Unable to retrieve market data. {exc}")
        return False
    except Exception as exc:
        logging.exception("Unexpected Yahoo Finance error.")
        show_error(f"Internet connection unavailable or Yahoo Finance error: {exc}")
        return False

    show_success("Stock found.")
    show_success("Data loaded successfully.")
    state.add_to_search_history(stock.company_name)

    # A new company search resets the previously cached news and becomes the
    # canonical "previous" result for later exports.
    state.previous_stock = stock
    state.previous_news = []

    try:
        company_menu(stock, state)
    except StopIteration:
        # "Back to Main Menu" from the company submenu.
        pass

    return True


def company_menu(stock: StockInfo, state: SessionState) -> None:
    """Display the selected company menu.

    Mutates the canonical session state for news caching and exports so the
    submenu no longer uses private copies that the main loop cannot see.
    """
    while True:
        console.clear()
        saved = _company_in_watchlist(stock)
        console.rule(
            f"[bold cyan]{stock.company_name}"
            + (" [bright_yellow]★ saved[/bright_yellow]" if saved else "")
        )
        toggle_label = "Remove from Watchlist" if saved else "Add to Watchlist"
        
        # Build menu dynamically based on AI availability
        menu_lines = [
            "[1] Overview",
            "[2] Company Profile",
            "[3] Financial Metrics",
            "[4] Advanced Analytics",
            "[5] Terminal Charts",
            "[6] Business Summary",
            "[7] Shareholding Pattern",
            "[8] Quarterly Results",
            "[9] Dividend History",
            "[10] Historical Chart",
            "[11] Latest News",
            "[12] Technical Analysis",
            "[13] Multi-Year Statements & Ratios",
        ]
        
        if _AI_AVAILABLE:
            menu_lines.append("[14] AI Research Summary")
            menu_lines.append("[15] AI News Summary")
            export_num = 16
            watchlist_num = 17
            back_num = 18
        else:
            menu_lines.append("[14] Enhanced News")
            export_num = 15
            watchlist_num = 16
            back_num = 17
            
        menu_lines.append(f"[{export_num}] Export Report")
        menu_lines.append(f"[{watchlist_num}] {toggle_label}")
        menu_lines.append(f"[{back_num}] Back to Main Menu")
        
        console.print("\n".join(menu_lines))

        # Build valid choices
        base_choices = ["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12", "13"]
        if _AI_AVAILABLE:
            choices = base_choices + ["14", "15", str(export_num), str(watchlist_num), str(back_num)]
        else:
            choices = base_choices + ["14", str(export_num), str(watchlist_num), str(back_num)]

        choice = Prompt.ask(
            "Select option",
            choices=choices,
        )

        if choice == "1":
            console.clear()
            show_stock_info(stock)
            console.input("\nPress Enter to return...")

        elif choice == "2":
            console.clear()
            show_company_profile(stock)
            console.input("\nPress Enter to return...")

        elif choice == "3":
            console.clear()
            show_financial_metrics(stock)
            console.input("\nPress Enter to return...")

        elif choice == "4":
            handle_advanced_analytics(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "5":
            handle_terminal_charts(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "6":
            console.clear()
            show_business_summary(stock)
            console.input("\nPress Enter to return...")

        elif choice == "7":
            handle_shareholding_pattern(stock)
            console.input("\nPress Enter to return...")

        elif choice == "8":
            handle_quarterly_results(stock)
            console.input("\nPress Enter to return...")

        elif choice == "9":
            handle_dividend_history(stock)
            console.input("\nPress Enter to return...")

        elif choice == "10":
            handle_historical_chart(stock)
            console.input("\nPress Enter to return...")

        elif choice == "11":
            handle_company_news(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "12":
            handle_technical_analysis(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "13":
            handle_multi_year_fundamentals(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "14" and not _AI_AVAILABLE:
            handle_enhanced_news(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "13" and _AI_AVAILABLE:
            handle_ai_research_summary(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "14" and _AI_AVAILABLE:
            handle_ai_news_summary(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == str(export_num):
            handle_export(state)
            console.input("\nPress Enter to return...")

        elif choice == str(watchlist_num):
            handle_watchlist_toggle(stock)

        elif choice == str(back_num):
            raise StopIteration


def _company_in_watchlist(stock: StockInfo) -> bool:
    """Return True if the current company is already in the watchlist."""
    entry = WatchlistEntry(
        name=stock.company_name,
        ticker=stock.ticker,
        exchange=stock.exchange,
    )
    return is_in_watchlist(entry)


def handle_watchlist_toggle(stock: StockInfo) -> None:
    """Add or remove the current company from the watchlist.

    This is invoked from the company submenu's ``[11] Add/Remove from
    Watchlist`` toggle. It mutates the persistent watchlist, not the live
    company data, so only ``company_name``/``ticker``/``exchange`` are
    persisted. Adding an existing company is a no-op; removing an absent
    one is safe.
    """
    entry = WatchlistEntry(
        name=stock.company_name,
        ticker=stock.ticker,
        exchange=stock.exchange,
    )
    if is_in_watchlist(entry):
        remove_from_watchlist(entry)
        show_success("Removed from watchlist.")
    else:
        add_to_watchlist(entry)
        show_success("Added to watchlist.")
    console.input("\nPress Enter to return...")


def handle_watchlist_view(
    state: SessionState,
    search_engine: CompanySearchEngine,
) -> None:
    """Display the watchlist and open a selected company via the usual flow.

    No network call is performed merely to load/display the watchlist.
    Network access only happens once a company is selected, exactly as it
    does for a normal search. Stale or invalid tickers fail gracefully via
    the same ``StockDataError`` path.
    """
    entries = load_watchlist()
    console.clear()
    show_watchlist(entries)

    selected = ask_watchlist_selection(entries)
    if selected is None:
        return

    # Reconstruct a ListedCompany to reuse the existing company-menu flow.
    # Stale tickers are surfaced through StockDataError, not a crash.
    listed = ListedCompany(
        company_name=selected.name,
        ticker=selected.ticker,
        exchange=selected.exchange,
    )

    try:
        with console.status(
            build_loading_message("Fetching stock data..."),
            spinner="dots",
        ):
            stock = fetch_stock_info(listed.yahoo_ticker)
    except StockDataError as exc:
        logging.exception("Watchlist stock data error.")
        show_error(f"Unable to retrieve market data. {exc}")
        return
    except Exception as exc:
        logging.exception("Unexpected Yahoo Finance error from watchlist.")
        show_error(f"Internet connection unavailable or Yahoo Finance error: {exc}")
        return

    show_success("Stock found.")
    show_success("Data loaded successfully.")
    state.add_to_search_history(stock.company_name)
    state.previous_stock = stock
    state.previous_news = []

    try:
        company_menu(stock, state)
    except StopIteration:
        # "Back to Main Menu" from the company submenu returns here.
        pass


def handle_advanced_analytics(stock: StockInfo, state: SessionState) -> None:
    """Perform and display advanced fundamental analysis for a stock."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Performing fundamental analysis..."),
            spinner="dots",
        ):
            analysis = analyze_stock_fundamentals(stock, include_peers=False)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return
    except Exception as exc:
        logging.exception("Unexpected error in advanced analytics.")
        show_error(f"Analysis failed: {exc}")
        return

    # Display the formatted analysis
    formatted = format_fundamental_analysis(analysis)
    console.print(formatted)
    
    # Print the tables
    from rich.table import Table
    
    # Score breakdown table
    score = analysis.score
    comp_table = Table(title="Score Breakdown", show_header=True, show_lines=True)
    comp_table.add_column("Component", style="bold bright_cyan")
    comp_table.add_column("Score", justify="right", style="bright_white")
    comp_table.add_column("Weight", justify="right", style="bright_black")
    comp_table.add_column("Rationale", style="bright_white")
    
    for comp in score.components:
        comp_table.add_row(
            comp.name,
            f"{comp.score:.0f}/100",
            f"{comp.weight:.0%}",
            comp.rationale[:80] + "..." if len(comp.rationale) > 80 else comp.rationale,
        )
    
    console.print(comp_table)
    console.print()
    
    # Key ratios table
    ratios = analysis.ratios
    ratio_table = Table(title="Key Financial Ratios", show_header=True, show_lines=True)
    ratio_table.add_column("Metric", style="bold bright_cyan")
    ratio_table.add_column("Value", justify="right", style="bright_white")
    ratio_table.add_column("Sector Avg", justify="right", style="bright_black")
    ratio_table.add_column("Assessment", style="white")
    
    from api.analytics import _get_sector, SECTOR_BENCHMARKS
    sector = _get_sector(stock)
    benchmarks = SECTOR_BENCHMARKS.get(sector, SECTOR_BENCHMARKS["default"])
    
    ratio_rows = [
        ("P/E Ratio", ratios.pe_ratio, benchmarks.get("pe_ratio"), "lower is better"),
        ("Forward P/E", ratios.forward_pe, None, "lower is better"),
        ("P/B Ratio", ratios.pb_ratio, benchmarks.get("pb_ratio"), "lower is better"),
        ("ROE (%)", ratios.roe, benchmarks.get("roe"), "higher is better"),
        ("ROA (%)", ratios.roa, None, "higher is better"),
        ("Net Margin (%)", ratios.net_margin, benchmarks.get("net_margin"), "higher is better"),
        ("Gross Margin (%)", ratios.gross_margin, None, "higher is better"),
        ("Op Margin (%)", ratios.operating_margin, None, "higher is better"),
        ("D/E Ratio", ratios.debt_to_equity, benchmarks.get("debt_to_equity"), "lower is better"),
        ("Current Ratio", ratios.current_ratio, None, ">1.5 preferred"),
        ("Revenue Growth (%)", ratios.revenue_growth, None, "higher is better"),
        ("Dividend Yield (%)", stock.dividend_yield, None, "income"),
    ]
    
    for label, value, bench, note in ratio_rows:
        if value is not None:
            val_str = f"{value:.1f}" if isinstance(value, float) else str(value)
            bench_str = f"{bench:.1f}" if bench else "N/A"
            
            # Quick assessment
            if "lower is better" in note and bench:
                assess = "[green]✓ Good[/green]" if value <= bench * 1.1 else "[yellow]⚠ High[/yellow]"
            elif "higher is better" in note and bench:
                assess = "[green]✓ Good[/green]" if value >= bench * 0.9 else "[yellow]⚠ Low[/yellow]"
            elif "higher is better" in note:
                assess = "[green]✓ Positive[/green]" if value > 0 else "[yellow]⚠ Negative[/yellow]"
            else:
                assess = note
            
            ratio_table.add_row(label, val_str, bench_str, assess)
    
    console.print(ratio_table)
    console.print()
    
    # Strengths, Concerns, Red Flags
    if analysis.key_strengths:
        console.print("[green]Key Strengths:[/green]")
        for s in analysis.key_strengths:
            console.print(f"  ✓ {s}")
        console.print()
    
    if analysis.key_concerns:
        console.print("[yellow]Concerns:[/yellow]")
        for c in analysis.key_concerns:
            console.print(f"  ⚠ {c}")
        console.print()
    
    if analysis.red_flags:
        console.print("[red]Red Flags:[/red]")
        for r in analysis.red_flags:
            console.print(f"  ⛔ {r}")
        console.print()


def handle_terminal_charts(stock: StockInfo, state: SessionState) -> None:
    """Display terminal charts for the selected stock."""
    console.clear()
    
    # Chart type selection
    chart_type = Prompt.ask(
        "Chart type",
        choices=["1", "2", "3", "4"],
        default="1",
        show_choices=False,
    )
    
    period = Prompt.ask(
        "Chart period",
        choices=["1mo", "3mo", "6mo", "1y", "2y", "5y"],
        default="1y",
    )
    
    try:
        with console.status(
            build_loading_message("Fetching historical prices..."),
            spinner="dots",
        ):
            prices = fetch_historical_prices(stock.ticker, period)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return
    
    if not prices:
        show_error("No price data available for this period.")
        return
    
    # Convert to PricePoint objects
    points = []
    for p in prices:
        points.append(PricePoint(
            timestamp=p.date,
            price=float(p.close),
            volume=int(p.volume) if p.volume else None,
            high=float(p.high) if p.high else None,
            low=float(p.low) if p.low else None,
            open=float(p.open) if p.open else None,
        ))
    
    console.clear()
    
    if chart_type == "1":
        # ASCII line chart with volume
        chart = create_ascii_chart(points, width=100, height=25, show_volume=True, title=f"{stock.company_name} ({stock.ticker}) - {period}")
        console.print(chart)
    elif chart_type == "2":
        # Candlestick chart
        chart = create_candlestick_chart(points, width=100, height=25, title=f"{stock.company_name} ({stock.ticker}) - {period}")
        console.print(chart)
    elif chart_type == "3":
        # Braille sparkline
        price_values = [p.price for p in points]
        spark = generate_braille_sparkline(price_values, width=50)
        console.print(f"[bold]{stock.company_name} ({stock.ticker}) - {period}[/bold]")
        console.print(spark)
        console.print(f"Current: {points[-1].price:.2f}" if points else "")
        console.print(f"Change: {points[-1].price - points[0].price:+.2f} ({((points[-1].price - points[0].price) / points[0].price) * 100:+.2f}%)" if len(points) > 1 else "")
    elif chart_type == "4":
        # Standard sparkline
        price_values = [p.price for p in points]
        spark = generate_sparkline(price_values, width=80)
        console.print(f"[bold]{stock.company_name} ({stock.ticker}) - {period}[/bold]")
        console.print(spark)
        console.print(f"Current: {points[-1].price:.2f}" if points else "")
        console.print(f"Change: {points[-1].price - points[0].price:+.2f} ({((points[-1].price - points[0].price) / points[0].price) * 100:+.2f}%)" if len(points) > 1 else "")


def handle_historical_chart(stock: StockInfo) -> None:
    """Fetch and render a historical price chart from the company menu.

    Offers a small period selection (1m/3m/6m/1y/2y/5y) defaulting to
    one year, then fetches daily closing prices via yfinance and renders
    a compact terminal chart. On failure or empty data a clean
    unavailable message is shown and control returns to the submenu.
    """
    console.clear()
    period = Prompt.ask(
        "Chart period",
        choices=["1mo", "3mo", "6mo", "1y", "2y", "5y"],
        default="1y",
    )

    try:
        with console.status(
            build_loading_message("Fetching historical prices..."),
            spinner="dots",
        ):
            prices = fetch_historical_prices(stock.ticker, period)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return

    show_historical_chart(stock.company_name, prices)


def handle_dividend_history(stock: StockInfo) -> None:
    """Fetch and display dividend history from the company menu."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Fetching dividend history..."),
            spinner="dots",
        ):
            history = fetch_dividend_history(stock.ticker)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return

    show_dividend_history(history)


def handle_quarterly_results(stock: StockInfo) -> None:
    """Fetch and display quarterly results from the company menu."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Fetching quarterly results..."),
            spinner="dots",
        ):
            results = fetch_quarterly_results(stock.ticker)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return

    show_quarterly_results(results)


def handle_shareholding_pattern(stock: StockInfo) -> None:
    """Fetch and display the shareholding pattern from the company menu."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Fetching shareholding pattern..."),
            spinner="dots",
        ):
            pattern = fetch_shareholding_pattern(stock.ticker)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return

    show_shareholding_pattern(pattern)


def handle_multi_year_fundamentals(stock: StockInfo, state: SessionState) -> None:
    """Fetch and display multi-year fundamental statements & ratios."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Fetching multi-year fundamentals..."),
            spinner="dots",
        ):
            from core.app_service import get_service
            service = get_service()
            report = service.get_fundamental_report(stock.ticker)
    except Exception as exc:
        logging.exception("Multi-year fundamentals failed.")
        show_error(f"Could not fetch multi-year fundamentals: {exc}")
        return

    if not report or not report.periods:
        show_warning("No fundamental data available for this company.")
        return

    display_multi_year_fundamentals(report)


def handle_enhanced_news(stock: StockInfo, state: SessionState) -> None:
    """Fetch and display enhanced news with intelligence metadata."""
    console.clear()
    count = ask_article_count(default=15)
    try:
        with console.status(
            build_loading_message("Fetching enhanced news..."),
            spinner="dots",
        ):
            enhanced_articles = fetch_enhanced_stock_news(
                stock.company_name,
                count,
                stock.ticker,
                min_relevance=0.1,
            )
    except NewsError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return
    except Exception as exc:
        logging.exception("Enhanced news fetch failed.")
        show_error(f"Could not fetch enhanced news: {exc}")
        return

    if not enhanced_articles:
        show_warning("No enhanced news articles found.")
        return

    # Show enhanced news table
    show_enhanced_news(enhanced_articles)
    
    # Show summary stats
    stats = get_news_summary_stats(enhanced_articles)
    show_news_summary_stats(stats)
    
    # Allow opening articles
    open_selected_article(enhanced_articles)


def handle_company_news(stock: StockInfo, state: SessionState) -> None:
    """Fetch and display company news from the company menu.

    Updates the canonical session state's ``previous_news`` cache.
    """
    console.clear()
    if not state.previous_news:
        count = ask_article_count(default=10)
        try:
            with console.status("Fetching latest news...", spinner="dots"):
                state.previous_news = fetch_stock_news(
                    stock.company_name,
                    count,
                    stock.ticker,
                )
        except NewsError as exc:
            show_error(str(exc))
            return
        except RequestException:
            show_error("No internet connection.")
            return

    show_news(state.previous_news)
    open_selected_article(state.previous_news)


def handle_technical_analysis(stock: StockInfo, state: SessionState) -> None:
    """Fetch and display technical analysis for the stock."""
    console.clear()
    try:
        with console.status(
            build_loading_message("Performing technical analysis..."),
            spinner="dots",
        ):
            # Use the service to get technical analysis
            from core.app_service import StockSenseService
            from core.settings import get_settings
            settings = get_settings()
            service = StockSenseService(settings=settings)
            report = service.get_technical_analysis(stock.ticker, period="1y", include_multi_timeframe=True)
    except StockDataError as exc:
        show_error(str(exc))
        return
    except RequestException:
        show_error("No internet connection.")
        return
    except Exception as exc:
        logging.exception("Technical analysis failed.")
        show_error(f"Could not perform technical analysis: {exc}")
        return

    display_technical_analysis(report)


def handle_ai_research_summary(stock: StockInfo, state: SessionState) -> None:
    """Generate and display AI research summary for the stock."""
    console.clear()
    
    try:
        with console.status(
            build_loading_message("Generating AI research summary..."),
            spinner="dots",
        ):
            summary: StockSummary = generate_stock_summary(stock, state.previous_news)
    except AIError as exc:
        if exc.status_code == 400:
            show_error("AI is not configured. Enable it in settings with STOCKSENSE_AI_ENABLED=true and provide an API key.")
        elif exc.status_code == 503:
            show_error("AI service temporarily unavailable. Please try again later.")
        else:
            show_error(f"AI summary failed: {exc.message}")
        return
    except RequestException:
        show_error("No internet connection.")
        return
    except Exception as exc:
        logging.exception("AI research summary failed.")
        show_error(f"Could not generate AI summary: {exc}")
        return

    # Display the summary
    console.print(summary.to_text())
    console.print()


def handle_ai_news_summary(stock: StockInfo, state: SessionState) -> None:
    """Generate and display AI news summary for the stock."""
    console.clear()
    
    if not state.previous_news:
        count = ask_article_count(default=10)
        try:
            with console.status("Fetching latest news...", spinner="dots"):
                state.previous_news = fetch_stock_news(
                    stock.company_name,
                    count,
                    stock.ticker,
                )
        except NewsError as exc:
            show_error(str(exc))
            return
        except RequestException:
            show_error("No internet connection.")
            return

    if not state.previous_news:
        show_warning("No news articles available to summarize.")
        return

    try:
        with console.status(
            build_loading_message("Generating AI news summary..."),
            spinner="dots",
        ):
            summary: NewsSummary = generate_news_summary(state.previous_news, stock.company_name)
    except AIError as exc:
        if exc.status_code == 400:
            show_error("AI is not configured. Enable it in settings with STOCKSENSE_AI_ENABLED=true and provide an API key.")
        elif exc.status_code == 503:
            show_error("AI service temporarily unavailable. Please try again later.")
        else:
            show_error(f"AI summary failed: {exc.message}")
        return
    except RequestException:
        show_error("No internet connection.")
        return
    except Exception as exc:
        logging.exception("AI news summary failed.")
        show_error(f"Could not generate AI news summary: {exc}")
        return

    # Display the summary
    console.print(summary.to_text())
    console.print()


def select_company(
    search_engine: CompanySearchEngine,
    query: str,
    exchange: str,
) -> ListedCompany | None:
    """Search the local database and resolve the user's selected company."""
    matches = search_engine.search(query, exchange)

    if not matches:
        suggestions = search_engine.get_suggestions(query)
        show_no_results(query, suggestions)

        console.print()
        console.print("[cyan]Try:[/cyan]")
        console.print("- Use a shorter keyword")
        console.print("- Search by ticker")
        console.print("- Check the spelling")
        return None

    if len(matches) == 1:
        selected = matches[0]
        show_success(f"Stock found. Selected {selected.company_name}")
        return selected

    show_success("Stock found.")
    show_company_matches(matches)
    return ask_company_selection(matches)


def open_selected_article(articles: list[NewsArticle]) -> None:
    """Open a selected news article in the default browser."""
    selected = ask_article_to_open(len(articles))
    if selected is None:
        return

    article = articles[selected - 1]
    if not article.url:
        show_warning("This article does not have a URL.")
        return

    try:
        webbrowser.open(article.url)
        show_success("Article opened in your default browser.")
    except Exception as exc:
        logging.exception("Browser open failed.")
        show_error(f"Could not open browser: {exc}")


def handle_export(state: SessionState) -> bool:
    """Export the latest search result.

    Updates the canonical ``export_count`` only on a successful export and
    returns ``True`` when an export actually happened, ``False`` otherwise.
    """
    if state.previous_stock is None:
        show_warning("No previous stock result is available to export.")
        return False

    try:
        path = export_result_to_excel(state.previous_stock, state.previous_news)
    except Exception as exc:
        logging.exception("Excel export failed.")
        show_error(f"Could not export Excel report: {exc}")
        return False

    show_success(f"Exported Excel report to {path}")
    state.export_count += 1
    return True


def handle_portfolio_menu(state: SessionState) -> None:
    """Main portfolio management menu loop."""
    while True:
        console.clear()
        show_portfolio_menu()
        choice = ask_portfolio_menu_choice()

        if choice == 1:
            handle_view_portfolio()
            console.input("\nPress Enter to return...")

        elif choice == 2:
            handle_add_transaction()

        elif choice == 3:
            handle_update_prices(state)
            console.input("\nPress Enter to return...")

        elif choice == 4:
            handle_view_transactions()
            console.input("\nPress Enter to return...")

        elif choice == 5:
            handle_export_portfolio()
            console.input("\nPress Enter to return...")

        elif choice == 6:
            handle_portfolio_settings()
            console.input("\nPress Enter to return...")

        elif choice == 7:
            handle_alerts_menu(state)

        elif choice == 8:
            handle_portfolio_risk_menu(state)

        elif choice == 9:
            break


def handle_view_portfolio() -> None:
    """View the default portfolio."""
    try:
        portfolio = load_portfolio()
        console.clear()
        show_portfolio(portfolio, include_closed=True)
    except FileNotFoundError:
        console.clear()
        console.print(
            "[yellow]No portfolio found.[/yellow]\n"
            "Create one by adding a transaction from the portfolio menu."
        )
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")


def handle_add_transaction() -> None:
    """Add a new transaction to the portfolio."""
    txn_type = ask_transaction_type()
    details = ask_transaction_details(txn_type)
    if not details:
        return

    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        portfolio = Portfolio(name="Default")
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    transaction = Transaction(
        ticker=details["ticker"],
        exchange=details["exchange"],
        company_name=details["company_name"],
        quantity=details["quantity"],
        price_per_share=details["price_per_share"],
        fees=details["fees"],
        taxes=details["taxes"],
        date=details["date"],
        notes=details["notes"],
        transaction_type=details["transaction_type"],
    )

    try:
        portfolio.add_transaction(transaction)
        save_portfolio(portfolio)
        show_transaction_added(transaction)
    except ValueError as exc:
        show_error(str(exc))
    except Exception as exc:
        logging.exception("Failed to add transaction.")
        show_error(f"Could not add transaction: {exc}")
    console.input("\nPress Enter to return...")


def handle_update_prices(state: SessionState) -> None:
    """Update current prices for all active holdings."""
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    active_holdings = portfolio.active_holdings
    if not active_holdings:
        show_warning("No active holdings to update.")
        return

    console.clear()
    console.print(f"[bold]Updating prices for {len(active_holdings)} holdings...[/bold]\n")

    updated = 0
    failed = 0
    for holding in active_holdings:
        console.print(f"Fetching {holding.ticker}...")
        try:
            stock = fetch_stock_info(holding.ticker)
            holding.update_price(stock.current_price)
            updated += 1
            console.print(f"  [green]OK[/green] {holding.ticker} @ {stock.current_price}")
        except Exception as exc:
            failed += 1
            console.print(f"  [red]FAILED[/red] {holding.ticker}: {exc}")

    if updated:
        save_portfolio(portfolio)
        show_success(f"Updated {updated} holding(s)." + (f" {failed} failed." if failed else ""))
    else:
        show_warning("No prices could be updated.")


def handle_view_transactions() -> None:
    """View transactions for a specific holding."""
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    active_holdings = portfolio.active_holdings
    if not active_holdings:
        show_warning("No active holdings.")
        return

    console.clear()
    console.print("[bold]Select a holding to view transactions:[/bold]\n")
    for i, holding in enumerate(active_holdings, 1):
        console.print(f"  [{i}] {holding.company_name} ({holding.ticker})")

    choice = Prompt.ask(
        "Select holding number",
        choices=[str(i) for i in range(1, len(active_holdings) + 1)],
    )
    holding = active_holdings[int(choice) - 1]
    console.clear()
    show_holding_transactions(holding)


def handle_export_portfolio() -> None:
    """Export portfolio to JSON."""
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    from datetime import datetime
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    from utils.paths import exports_dir
    path = exports_dir() / f"portfolio_{timestamp}.json"

    try:
        portfolio.save_to_json(path)
        show_portfolio_exported(str(path))
    except Exception as exc:
        logging.exception("Portfolio export failed.")
        show_error(f"Could not export portfolio: {exc}")


def handle_portfolio_settings() -> None:
    """Portfolio settings submenu."""
    console.clear()
    console.print("[bold]Portfolio Settings[/bold]\n")
    console.print("[1] Rename Portfolio")
    console.print("[2] Change Currency")
    console.print("[3] Backup Portfolio")
    console.print("[4] Restore Portfolio")
    console.print("[5] Delete Portfolio")
    console.print("[6] Back")

    choice = Prompt.ask(
        "Select option",
        choices=["1", "2", "3", "4", "5", "6"],
    )

    if choice == "1":
        handle_rename_portfolio()
    elif choice == "2":
        handle_change_currency()
    elif choice == "3":
        handle_backup_portfolio()
    elif choice == "4":
        handle_restore_portfolio()
    elif choice == "5":
        handle_delete_portfolio()


def handle_rename_portfolio() -> None:
    """Rename the portfolio."""
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    new_name = Prompt.ask("New portfolio name", default=portfolio.name).strip()
    if new_name:
        portfolio.name = new_name
        save_portfolio(portfolio)
        show_success(f"Portfolio renamed to '{new_name}'.")
    else:
        show_warning("Name cannot be empty.")
    console.input("\nPress Enter to return...")


def handle_change_currency() -> None:
    """Change portfolio currency."""
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return

    console.print("[1] INR\n[2] USD")
    choice = Prompt.ask("Select currency", choices=["1", "2"])
    currency = "INR" if choice == "1" else "USD"
    portfolio.currency = currency
    save_portfolio(portfolio)
    show_success(f"Currency changed to {currency}.")
    console.input("\nPress Enter to return...")


def handle_backup_portfolio() -> None:
    """Create a backup of the portfolio."""
    try:
        backup_path = backup_portfolio()
        show_success(f"Portfolio backed up to {backup_path}")
    except FileNotFoundError:
        show_warning("No portfolio found to backup.")
    except Exception as exc:
        logging.exception("Backup failed.")
        show_error(f"Backup failed: {exc}")
    console.input("\nPress Enter to return...")


def handle_restore_portfolio() -> None:
    """Restore portfolio from a backup."""
    try:
        backups = list_portfolios()
    except Exception as exc:
        logging.exception("Failed to list backups.")
        show_error(f"Could not list backups: {exc}")
        return

    if not backups:
        show_warning("No backups found.")
        console.input("\nPress Enter to return...")
        return

    console.clear()
    console.print("[bold]Available backups:[/bold]\n")
    for i, backup in enumerate(backups, 1):
        console.print(f"  [{i}] {backup.name} ({backup.stat().st_size} bytes)")

    choice = Prompt.ask(
        "Select backup to restore",
        choices=[str(i) for i in range(1, len(backups) + 1)],
    )
    backup_path = backups[int(choice) - 1]

    try:
        restore_portfolio(backup_path)
        show_success(f"Portfolio restored from {backup_path.name}.")
    except Exception as exc:
        logging.exception("Restore failed.")
        show_error(f"Restore failed: {exc}")
    console.input("\nPress Enter to return...")


def handle_delete_portfolio() -> None:
    """Delete the current portfolio."""
    confirm = Prompt.ask(
        "Are you sure you want to delete the portfolio? This cannot be undone. (yes/no)",
        choices=["yes", "no"],
        default="no",
    )
    if confirm != "yes":
        show_warning("Deletion cancelled.")
        return

    try:
        delete_portfolio()
        show_success("Portfolio deleted.")
    except FileNotFoundError:
        show_warning("No portfolio found.")
    except Exception as exc:
        logging.exception("Delete failed.")
        show_error(f"Delete failed: {exc}")
    console.input("\nPress Enter to return...")


# ============================================================
# Alerts Management
# ============================================================
def handle_alerts_menu(state: SessionState) -> None:
    """Alerts management submenu."""
    while True:
        console.clear()
        show_alerts_menu()
        choice = ask_alerts_menu_choice()

        if choice == 1:
            handle_list_alerts()
            console.input("\nPress Enter to return...")

        elif choice == 2:
            handle_add_alert(state)

        elif choice == 3:
            handle_remove_alert()
            console.input("\nPress Enter to return...")

        elif choice == 4:
            handle_check_alerts()
            console.input("\nPress Enter to return...")

        elif choice == 5:
            break


def show_alerts_menu() -> None:
    """Display the alerts management menu."""
    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column("Option", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Action", style="white")
    table.add_row("[bold bright_yellow][1][/bold bright_yellow]", "List All Alerts")
    table.add_row("[bold bright_yellow][2][/bold bright_yellow]", "Add Price Alert")
    table.add_row("[bold bright_yellow][3][/bold bright_yellow]", "Remove Alert")
    table.add_row("[bold bright_yellow][4][/bold bright_yellow]", "Check Alerts Now")
    table.add_row("[bold bright_yellow][5][/bold bright_yellow]", "Back to Portfolio Menu")
    console.print(
        _responsive_panel(
            Align.center(table),
            title="Alerts Management",
            border_style="bright_cyan",
        )
    )


def ask_alerts_menu_choice() -> int:
    """Ask the user for an alerts menu choice."""
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select an option[/bold bright_cyan]",
        choices=["1", "2", "3", "4", "5"],
    )
    return choice


def handle_list_alerts() -> None:
    """List all alerts."""
    console.clear()
    alerts = load_alerts()
    if not alerts:
        console.print("[yellow]No alerts configured.[/yellow]")
        return
    
    from rich.table import Table
    table = Table(title="Alerts", show_header=True, show_lines=True)
    table.add_column("ID", style="dim")
    table.add_column("Ticker", style="bold")
    table.add_column("Type", style="cyan")
    table.add_column("Condition", style="yellow")
    table.add_column("Target", style="green")
    table.add_column("Status", style="magenta")
    table.add_column("Created", style="dim")
    
    for alert in alerts:
        target = f"₹{alert.target_price}" if alert.target_price else f"{alert.threshold_pct}% ({alert.period})"
        status_color = {
            "active": "green",
            "triggered": "red",
            "acknowledged": "yellow",
            "disabled": "dim",
        }.get(alert.status.value, "white")
        table.add_row(
            alert.id[:8],
            alert.ticker,
            alert.alert_type.value,
            alert.condition.value,
            target,
            f"[{status_color}]{alert.status.value}[/{status_color}]",
            alert.created_at.strftime("%Y-%m-%d %H:%M"),
        )
    console.print(table)


def handle_add_alert(state: SessionState) -> None:
    """Add a new price alert."""
    console.clear()
    console.print("[bold]Add Price Alert[/bold]\n")
    
    # Get stock from user
    company = ask_company_selection()
    if not company:
        return
    
    try:
        stock = fetch_stock_info(company.ticker)
    except Exception as exc:
        show_error(f"Could not fetch stock info: {exc}")
        return
    
    console.print(f"Current price: [bold]₹{stock.current_price:.2f}[/bold]")
    
    # Get target price
    target_price = Prompt.ask("Target price (₹)")
    try:
        target_price = float(target_price)
    except ValueError:
        show_error("Invalid price.")
        return
    
    # Get condition
    console.print("\n[1] Above target\n[2] Below target")
    condition_choice = Prompt.ask("Select condition", choices=["1", "2"])
    condition = AlertCondition.ABOVE if condition_choice == "1" else AlertCondition.BELOW
    
    # Create alert
    alert = Alert.create_price_alert(
        ticker=stock.ticker,
        exchange=stock.exchange,
        company_name=stock.company_name,
        target_price=target_price,
        condition=condition,
    )
    add_alert(alert)
    show_success(f"Alert created: {stock.ticker} {condition.value} ₹{target_price:.2f}")
    console.input("\nPress Enter to return...")


def handle_remove_alert() -> None:
    """Remove an alert."""
    console.clear()
    alerts = load_alerts()
    if not alerts:
        console.print("[yellow]No alerts to remove.[/yellow]")
        return
    
    from rich.table import Table
    table = Table(title="Select Alert to Remove", show_header=True, show_lines=True)
    table.add_column("#", style="dim")
    table.add_column("Ticker", style="bold")
    table.add_column("Type", style="cyan")
    table.add_column("Condition", style="yellow")
    table.add_column("Target", style="green")
    table.add_column("Status", style="magenta")
    
    for i, alert in enumerate(alerts, 1):
        target = f"₹{alert.target_price}" if alert.target_price else f"{alert.threshold_pct}% ({alert.period})"
        table.add_row(
            str(i),
            alert.ticker,
            alert.alert_type.value,
            alert.condition.value,
            target,
            alert.status.value,
        )
    console.print(table)
    
    choice = Prompt.ask("Select alert number to remove (or 'cancel')", choices=[str(i) for i in range(1, len(alerts) + 1)] + ["cancel"])
    if choice == "cancel":
        return
    
    alert = alerts[int(choice) - 1]
    remove_alert(alert)
    show_success(f"Alert removed: {alert.ticker}")
    console.input("\nPress Enter to return...")


def handle_check_alerts() -> None:
    """Check all alerts against current market data."""
    console.clear()
    console.print("[bold]Checking alerts...[/bold]\n")
    
    triggered = check_all_alerts()
    
    if triggered:
        console.print(f"[bold red]{len(triggered)} alert(s) triggered:[/bold red]\n")
        from rich.table import Table
        table = Table(title="Triggered Alerts", show_header=True, show_lines=True)
        table.add_column("Ticker", style="bold")
        table.add_column("Type", style="cyan")
        table.add_column("Condition", style="yellow")
        table.add_column("Target", style="green")
        table.add_column("Current", style="bright_white")
        table.add_column("Triggered At", style="dim")
        
        for alert in triggered:
            target = f"₹{alert.target_price}" if alert.target_price else f"{alert.threshold_pct}%"
            # We'd need to fetch current price - simplified for now
            table.add_row(
                alert.ticker,
                alert.alert_type.value,
                alert.condition.value,
                target,
                "N/A",
                alert.triggered_at.strftime("%Y-%m-%d %H:%M") if alert.triggered_at else "N/A",
            )
        console.print(table)
    else:
        console.print("[green]No alerts triggered.[/green]")


# ============================================================
# Portfolio Risk Analytics
# ============================================================
def handle_portfolio_risk_menu(state: SessionState) -> None:
    """Portfolio risk analytics submenu."""
    while True:
        console.clear()
        show_portfolio_risk_menu()
        choice = ask_portfolio_risk_menu_choice()

        if choice == 1:
            handle_view_portfolio_risk()
            console.input("\nPress Enter to return...")

        elif choice == 2:
            handle_view_correlation_matrix()
            console.input("\nPress Enter to return...")

        elif choice == 3:
            handle_view_sector_exposure()
            console.input("\nPress Enter to return...")

        elif choice == 4:
            handle_view_holding_risk()
            console.input("\nPress Enter to return...")

        elif choice == 5:
            break


def show_portfolio_risk_menu() -> None:
    """Display the portfolio risk analytics menu."""
    table = Table(show_header=False, box=None, padding=(0, 3))
    table.add_column("Option", style="bold yellow", justify="right", no_wrap=True)
    table.add_column("Action", style="white")
    table.add_row("[bold bright_yellow][1][/bold bright_yellow]", "Full Risk Report")
    table.add_row("[bold bright_yellow][2][/bold bright_yellow]", "Correlation Matrix")
    table.add_row("[bold bright_yellow][3][/bold bright_yellow]", "Sector Exposure")
    table.add_row("[bold bright_yellow][4][/bold bright_yellow]", "Holding Risk Breakdown")
    table.add_row("[bold bright_yellow][5][/bold bright_yellow]", "Back to Portfolio Menu")
    console.print(
        _responsive_panel(
            Align.center(table),
            title="Portfolio Risk Analytics",
            border_style="bright_red",
        )
    )


def ask_portfolio_risk_menu_choice() -> int:
    """Ask the user for a portfolio risk menu choice."""
    choice = IntPrompt.ask(
        "[bold bright_cyan]Select an option[/bold bright_cyan]",
        choices=["1", "2", "3", "4", "5"],
    )
    return choice


def handle_view_portfolio_risk() -> None:
    """Show full portfolio risk report."""
    console.clear()
    console.print("[bold]Calculating portfolio risk...[/bold]\n")
    
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return
    
    risk = analyze_portfolio_risk(portfolio)
    
    # Portfolio summary
    console.print(f"[bold]Portfolio Value:[/bold] ₹{risk.portfolio_value:,.2f}")
    console.print(f"[bold]VaR (95%):[/bold] {risk.var_result.var_percentage:.2f}% (₹{risk.var_result.var_absolute:,.2f})")
    console.print(f"[bold]Portfolio Volatility:[/bold] {risk.portfolio_volatility:.2f}%")
    if risk.portfolio_beta:
        console.print(f"[bold]Portfolio Beta:[/bold] {risk.portfolio_beta:.2f}")
    if risk.sharpe_ratio:
        console.print(f"[bold]Sharpe Ratio:[/bold] {risk.sharpe_ratio:.2f}")
    if risk.sortino_ratio:
        console.print(f"[bold]Sortino Ratio:[/bold] {risk.sortino_ratio:.2f}")
    if risk.max_drawdown:
        console.print(f"[bold]Max Drawdown:[/bold] {risk.max_drawdown:.2f}%")
    console.print()
    
    # Sector exposure
    console.print(f"[bold]Top Sector:[/bold] {risk.sector_exposure.top_sector} ({risk.sector_exposure.top_sector_pct:.1f}%)")
    console.print(f"[bold]Concentration Risk (HHI):[/bold] {risk.sector_exposure.concentration_risk:.3f}")
    console.print()
    
    # Top risks
    if risk.holdings_risk:
        console.print("[bold]Top Risk Holdings:[/bold]")
        from rich.table import Table
        table = Table(show_header=True, show_lines=True)
        table.add_column("Ticker", style="bold")
        table.add_column("Weight", justify="right")
        table.add_column("Beta", justify="right")
        table.add_column("Volatility", justify="right")
        table.add_column("Corr to Port", justify="right")
        table.add_column("VaR Contrib", justify="right")
        table.add_column("Max DD", justify="right")
        
        for hrisk in risk.get_top_risks(5):
            table.add_row(
                hrisk.ticker,
                f"{hrisk.weight:.1%}",
                f"{hrisk.beta:.2f}" if hrisk.beta else "N/A",
                f"{hrisk.volatility:.1f}%",
                f"{hrisk.correlation_to_portfolio:.2f}",
                f"{hrisk.var_contribution:.2f}%",
                f"{hrisk.max_drawdown:.1f}%" if hrisk.max_drawdown else "N/A",
            )
        console.print(table)
    
    # Highly correlated pairs
    corr_pairs = risk.correlation_matrix.get_highly_correlated_pairs(0.7)
    if corr_pairs:
        console.print()
        console.print("[bold yellow]Highly Correlated Pairs (>0.7):[/bold yellow]")
        for t1, t2, corr in corr_pairs:
            console.print(f"  {t1} - {t2}: {corr:.2f}")


def handle_view_correlation_matrix() -> None:
    """Show correlation matrix."""
    console.clear()
    console.print("[bold]Calculating correlation matrix...[/bold]\n")
    
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return
    
    from core.portfolio import HoldingStatus
    active_holdings = [h for h in portfolio.holdings if h.status != HoldingStatus.CLOSED and h.current_value and h.current_value > 0]
    
    if len(active_holdings) < 2:
        console.print("[yellow]Need at least 2 holdings for correlation matrix.[/yellow]")
        return
    
    corr = calculate_correlation_matrix(active_holdings)
    
    from rich.table import Table
    table = Table(title="Correlation Matrix", show_header=True, show_lines=True)
    table.add_column("", style="bold")
    for ticker in corr.tickers:
        table.add_column(ticker, justify="right")
    
    for i, ticker in enumerate(corr.tickers):
        row = [ticker]
        for j in range(len(corr.tickers)):
            val = corr.matrix[i][j]
            color = "green" if val > 0.5 else ("red" if val < -0.5 else "white")
            row.append(f"[{color}]{val:.2f}[/{color}]")
        table.add_row(*row)
    console.print(table)


def handle_view_sector_exposure() -> None:
    """Show sector exposure."""
    console.clear()
    console.print("[bold]Calculating sector exposure...[/bold]\n")
    
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return
    
    from core.portfolio import HoldingStatus
    active_holdings = [h for h in portfolio.holdings if h.status != HoldingStatus.CLOSED and h.current_value and h.current_value > 0]
    
    if not active_holdings:
        console.print("[yellow]No active holdings.[/yellow]")
        return
    
    from api.analytics import calculate_sector_exposure
    sector_exp = calculate_sector_exposure(active_holdings)
    
    console.print(f"[bold]Total Portfolio Value:[/bold] ₹{sector_exp.total_value:,.2f}")
    console.print(f"[bold]Concentration Risk (HHI):[/bold] {sector_exp.concentration_risk:.3f}")
    console.print(f"[bold]Top Sector:[/bold] {sector_exp.top_sector} ({sector_exp.top_sector_pct:.1f}%)")
    console.print()
    
    from rich.table import Table
    table = Table(title="Sector Allocation", show_header=True, show_lines=True)
    table.add_column("Sector", style="bold")
    table.add_column("Allocation", justify="right")
    table.add_column("Value", justify="right")
    
    for sector, pct in sorted(sector_exp.sector_allocations.items(), key=lambda x: -x[1]):
        value = sector_exp.sector_values[sector]
        table.add_row(sector, f"{pct:.1f}%", f"₹{value:,.2f}")
    console.print(table)


def handle_view_holding_risk() -> None:
    """Show detailed holding risk breakdown."""
    console.clear()
    console.print("[bold]Calculating holding risk...[/bold]\n")
    
    try:
        portfolio = load_portfolio()
    except FileNotFoundError:
        show_warning("No portfolio found.")
        return
    except Exception as exc:
        logging.exception("Failed to load portfolio.")
        show_error(f"Could not load portfolio: {exc}")
        return
    
    risk = analyze_portfolio_risk(portfolio)
    
    if not risk.holdings_risk:
        console.print("[yellow]No holdings with risk data.[/yellow]")
        return
    
    from rich.table import Table
    table = Table(title="Holding Risk Breakdown", show_header=True, show_lines=True)
    table.add_column("Ticker", style="bold")
    table.add_column("Company", style="white")
    table.add_column("Weight", justify="right")
    table.add_column("Beta", justify="right")
    table.add_column("Volatility", justify="right")
    table.add_column("Corr to Port", justify="right")
    table.add_column("VaR Contrib", justify="right")
    table.add_column("Max DD", justify="right")
    
    for hrisk in sorted(risk.holdings_risk, key=lambda h: h.var_contribution, reverse=True):
        table.add_row(
            hrisk.ticker,
            hrisk.company_name[:30],
            f"{hrisk.weight:.1%}",
            f"{hrisk.beta:.2f}" if hrisk.beta else "N/A",
            f"{hrisk.volatility:.1f}%",
            f"{hrisk.correlation_to_portfolio:.2f}",
            f"{hrisk.var_contribution:.2f}%",
            f"{hrisk.max_drawdown:.1f}%" if hrisk.max_drawdown else "N/A",
        )
    console.print(table)

    # Concentrated holdings
    concentrated = risk.get_concentrated_holdings(0.15)
    if concentrated:
        console.print()
        console.print("[bold yellow]Concentrated Holdings (>15%):[/bold yellow]")
        for h in concentrated:
            console.print(f"  {h.ticker}: {h.weight:.1%}")


# ============================================================
# Stock Screener
# ============================================================
def handle_stock_screener(state: SessionState) -> None:
    """Handle the stock screener menu."""
    from core.app_service import get_service
    from api.screener import ScreenerCriteria, get_builtin_presets
    from core.screener_storage import load_screener_presets, add_screener_preset, get_screener_preset

    service = get_service()
    
    while True:
        console.clear()
        console.print("[bold]Stock Screener[/bold]\n")
        
        # Get all presets (built-in + custom)
        builtin_presets = get_builtin_presets()
        custom_presets = load_screener_presets()
        all_presets = builtin_presets + custom_presets
        
        # Display menu
        console.print("[1] Run Screener with Preset")
        console.print("[2] Create Custom Filter")
        console.print("[3] View Saved Presets")
        console.print("[4] Save Current Filter as Preset")
        console.print("[5] Delete Custom Preset")
        console.print("[6] Back to Main Menu\n")
        
        choice = Prompt.ask(
            "[bold bright_cyan]Select an option[/bold bright_cyan]",
            choices=["1", "2", "3", "4", "5", "6"],
            default="1",
        )
        
        if choice == "1":
            # Run screener with preset
            if not all_presets:
                console.print("[yellow]No presets available.[/yellow]")
                console.input("\nPress Enter to continue...")
                continue
            
            console.clear()
            console.print("[bold]Select a Preset:[/bold]\n")
            for i, preset in enumerate(all_presets, 1):
                preset_type = "[bright_cyan](built-in)[/bright_cyan]" if preset in builtin_presets else "[green](custom)[/green]"
                console.print(f"  [{i}] {preset.name} {preset_type}")
            
            preset_choices = [str(i) for i in range(1, len(all_presets) + 1)] + ["cancel"]
            preset_choice = Prompt.ask(
                "Select preset number (or 'cancel')",
                choices=preset_choices,
                default="cancel",
            )
            
            if preset_choice == "cancel":
                continue
            
            criteria = all_presets[int(preset_choice) - 1]
            console.clear()
            console.print(f"[bold]Running screener: {criteria.name}[/bold]\n")
            
            try:
                with console.status(
                    build_loading_message("Screening stocks..."),
                    spinner="dots",
                ):
                    results = service.run_screener(criteria)
                
                display_screener_results(results, criteria)
            
            except Exception as exc:
                logging.exception("Screener failed.")
                show_error(f"Screener failed: {exc}")
                console.input("\nPress Enter to continue...")
        
        elif choice == "2":
            # Create custom filter
            console.clear()
            console.print("[bold]Create Custom Filter[/bold]\n")
            console.print("Press Enter to skip any filter.\n")
            
            # Exchange
            console.print("[1] ALL (all exchanges)")
            console.print("[2] NSE (India NSE)")
            console.print("[3] BSE (India BSE)")
            console.print("[4] US (US markets)")
            exchange_choice = Prompt.ask(
                "Select exchange",
                choices=["1", "2", "3", "4", ""],
                default="1",
            )
            exchange_map = {"1": "ALL", "2": "NSE", "3": "BSE", "4": "US"}
            exchange = exchange_map.get(exchange_choice, "ALL")
            
            # Sector
            sector = Prompt.ask("Sector (optional)", default="")
            sector = sector if sector else None
            
            # P/E range
            min_pe_str = Prompt.ask("Min P/E (optional)", default="")
            max_pe_str = Prompt.ask("Max P/E (optional)", default="")
            min_pe = float(min_pe_str) if min_pe_str else None
            max_pe = float(max_pe_str) if max_pe_str else None
            
            # Min ROE
            min_roe_str = Prompt.ask("Min ROE % (optional)", default="")
            min_roe = float(min_roe_str) if min_roe_str else None
            
            # Market Cap range (in Crores)
            min_mcap_str = Prompt.ask("Min Market Cap Cr (optional)", default="")
            max_mcap_str = Prompt.ask("Max Market Cap Cr (optional)", default="")
            min_market_cap = float(min_mcap_str) if min_mcap_str else None
            max_market_cap = float(max_mcap_str) if max_mcap_str else None
            
            # RSI range
            min_rsi_str = Prompt.ask("Min RSI (optional)", default="")
            max_rsi_str = Prompt.ask("Max RSI (optional)", default="")
            min_rsi = float(min_rsi_str) if min_rsi_str else None
            max_rsi = float(max_rsi_str) if max_rsi_str else None
            
            # Trend Regime
            console.print("[1] BULLISH")
            console.print("[2] BEARISH")
            console.print("[3] SIDEWAYS")
            console.print("[4] Any (no filter)")
            trend_choice = Prompt.ask(
                "Trend Regime",
                choices=["1", "2", "3", "4", ""],
                default="4",
            )
            trend_map = {"1": "BULLISH", "2": "BEARISH", "3": "SIDEWAYS"}
            trend_regime = trend_map.get(trend_choice)
            
            # Limit
            limit_str = Prompt.ask("Max results", default="25")
            try:
                limit = int(limit_str)
            except ValueError:
                limit = 25
            
            # Create criteria
            criteria = ScreenerCriteria(
                name="Custom",
                exchange=exchange,
                sector=sector,
                min_pe=min_pe,
                max_pe=max_pe,
                min_roe=min_roe,
                min_market_cap=min_market_cap,
                max_market_cap=max_market_cap,
                min_rsi=min_rsi,
                max_rsi=max_rsi,
                trend_regime=trend_regime,
                limit=limit,
            )
            
            # Run screener
            console.clear()
            console.print(f"[bold]Running custom screener...[/bold]\n")
            
            try:
                with console.status(
                    build_loading_message("Screening stocks..."),
                    spinner="dots",
                ):
                    results = service.run_screener(criteria)
                
                display_screener_results(results, criteria)
            
            except Exception as exc:
                logging.exception("Screener failed.")
                show_error(f"Screener failed: {exc}")
                console.input("\nPress Enter to continue...")
        
        elif choice == "3":
            # View saved presets
            console.clear()
            console.print("[bold]Saved Presets:[/bold]\n")
            
            if not all_presets:
                console.print("[yellow]No presets saved.[/yellow]")
            else:
                for i, preset in enumerate(all_presets, 1):
                    preset_type = "[bright_cyan](built-in)[/bright_cyan]" if preset in builtin_presets else "[green](custom)[/green]"
                    console.print(f"  [{i}] {preset.name} {preset_type}")
                    # Show criteria summary
                    parts = []
                    if preset.exchange != "ALL":
                        parts.append(f"Exchange: {preset.exchange}")
                    if preset.sector:
                        parts.append(f"Sector: {preset.sector}")
                    if preset.min_pe or preset.max_pe:
                        parts.append(f"P/E: {preset.min_pe or 0}-{preset.max_pe or '∞'}")
                    if preset.min_roe:
                        parts.append(f"Min ROE: {preset.min_roe}%")
                    if preset.min_market_cap or preset.max_market_cap:
                        parts.append(f"Mkt Cap: {preset.min_market_cap or 0}-{preset.max_market_cap or '∞'} Cr")
                    if preset.min_rsi or preset.max_rsi:
                        parts.append(f"RSI: {preset.min_rsi or 0}-{preset.max_rsi or 100}")
                    if preset.trend_regime:
                        parts.append(f"Trend: {preset.trend_regime}")
                    if parts:
                        console.print(f"      Filters: {' | '.join(parts)}")
                    console.print(f"      Limit: {preset.limit}")
                    console.print()
            
            console.input("\nPress Enter to continue...")
        
        elif choice == "4":
            # Save current filter as preset
            console.clear()
            console.print("[bold]Save Custom Filter as Preset[/bold]\n")
            
            # We need to have run a custom filter first - for now just let them create one
            # and offer to save it. Let's reuse the custom filter creation flow.
            console.print("Create a filter first, then you'll be prompted to save it.\n")
            console.input("Press Enter to create a filter...")
            
            # Reuse the custom filter creation logic
            console.clear()
            console.print("[bold]Create Custom Filter to Save[/bold]\n")
            console.print("Press Enter to skip any filter.\n")
            
            # Exchange
            console.print("[1] ALL (all exchanges)")
            console.print("[2] NSE (India NSE)")
            console.print("[3] BSE (India BSE)")
            console.print("[4] US (US markets)")
            exchange_choice = Prompt.ask(
                "Select exchange",
                choices=["1", "2", "3", "4", ""],
                default="1",
            )
            exchange_map = {"1": "ALL", "2": "NSE", "3": "BSE", "4": "US"}
            exchange = exchange_map.get(exchange_choice, "ALL")
            
            # Sector
            sector = Prompt.ask("Sector (optional)", default="")
            sector = sector if sector else None
            
            # P/E range
            min_pe_str = Prompt.ask("Min P/E (optional)", default="")
            max_pe_str = Prompt.ask("Max P/E (optional)", default="")
            min_pe = float(min_pe_str) if min_pe_str else None
            max_pe = float(max_pe_str) if max_pe_str else None
            
            # Min ROE
            min_roe_str = Prompt.ask("Min ROE % (optional)", default="")
            min_roe = float(min_roe_str) if min_roe_str else None
            
            # Market Cap range (in Crores)
            min_mcap_str = Prompt.ask("Min Market Cap Cr (optional)", default="")
            max_mcap_str = Prompt.ask("Max Market Cap Cr (optional)", default="")
            min_market_cap = float(min_mcap_str) if min_mcap_str else None
            max_market_cap = float(max_mcap_str) if max_mcap_str else None
            
            # RSI range
            min_rsi_str = Prompt.ask("Min RSI (optional)", default="")
            max_rsi_str = Prompt.ask("Max RSI (optional)", default="")
            min_rsi = float(min_rsi_str) if min_rsi_str else None
            max_rsi = float(max_rsi_str) if max_rsi_str else None
            
            # Trend Regime
            console.print("[1] BULLISH")
            console.print("[2] BEARISH")
            console.print("[3] SIDEWAYS")
            console.print("[4] Any (no filter)")
            trend_choice = Prompt.ask(
                "Trend Regime",
                choices=["1", "2", "3", "4", ""],
                default="4",
            )
            trend_map = {"1": "BULLISH", "2": "BEARISH", "3": "SIDEWAYS"}
            trend_regime = trend_map.get(trend_choice)
            
            # Limit
            limit_str = Prompt.ask("Max results", default="25")
            try:
                limit = int(limit_str)
            except ValueError:
                limit = 25
            
            # Preset name
            name = Prompt.ask("Preset name", default="My Custom Filter")
            
            criteria = ScreenerCriteria(
                name=name,
                exchange=exchange,
                sector=sector,
                min_pe=min_pe,
                max_pe=max_pe,
                min_roe=min_roe,
                min_market_cap=min_market_cap,
                max_market_cap=max_market_cap,
                min_rsi=min_rsi,
                max_rsi=max_rsi,
                trend_regime=trend_regime,
                limit=limit,
            )
            
            if add_screener_preset(criteria):
                show_success(f"Preset '{name}' saved successfully.")
            else:
                show_error("Failed to save preset.")
            
            console.input("\nPress Enter to continue...")
        
        elif choice == "5":
            # Delete custom preset
            console.clear()
            console.print("[bold]Delete Custom Preset[/bold]\n")
            
            if not custom_presets:
                console.print("[yellow]No custom presets to delete.[/yellow]")
                console.input("\nPress Enter to continue...")
                continue
            
            console.print("Custom presets:\n")
            for i, preset in enumerate(custom_presets, 1):
                console.print(f"  [{i}] {preset.name}")
            
            choices = [str(i) for i in range(1, len(custom_presets) + 1)] + ["cancel"]
            delete_choice = Prompt.ask(
                "Select preset to delete (or 'cancel')",
                choices=choices,
                default="cancel",
            )
            
            if delete_choice == "cancel":
                continue
            
            preset_to_delete = custom_presets[int(delete_choice) - 1]
            confirm = Prompt.ask(
                f"Delete '{preset_to_delete.name}'? (yes/no)",
                choices=["yes", "no"],
                default="no",
            )
            
            if confirm == "yes":
                from core.screener_storage import remove_screener_preset
                if remove_screener_preset(preset_to_delete.name):
                    show_success(f"Preset '{preset_to_delete.name}' deleted.")
                else:
                    show_error("Failed to delete preset.")
            else:
                console.print("Deletion cancelled.")
            
            console.input("\nPress Enter to continue...")
        
        elif choice == "6":
            break


# ============================================================
# Strategy Backtester
# ============================================================
def handle_strategy_backtester(state: SessionState, search_engine: CompanySearchEngine) -> None:
    """Handle the strategy backtester menu."""
    from core.app_service import get_service
    from api.backtester import StrategyType, run_backtest

    service = get_service()
    
    while True:
        console.clear()
        console.print("[bold]Strategy Backtester[/bold]\n")
        
        console.print("[1] Run Backtest")
        console.print("[2] Back to Main Menu\n")
        
        choice = Prompt.ask(
            "[bold bright_cyan]Select an option[/bold bright_cyan]",
            choices=["1", "2"],
            default="1",
        )
        
        if choice == "1":
            # Select ticker
            selected_exchange = {1: "NSE", 2: "BSE"}[ask_exchange()]
            stock_query = ask_stock_name(search_engine.get_random_examples())

            if not stock_query:
                show_warning("Search cancelled because no stock was entered.")
                continue

            selected_company = select_company(
                search_engine,
                stock_query,
                selected_exchange,
            )
            if selected_company is None:
                continue

            # Select strategy
            console.clear()
            console.print("[bold]Select Strategy:[/bold]\n")
            strategy_options = [
                ("1", StrategyType.SMA_CROSSOVER, "SMA Crossover (fast=20, slow=50)"),
                ("2", StrategyType.RSI_MEAN_REVERSION, "RSI Mean Reversion (period=14, oversold=30, overbought=70)"),
                ("3", StrategyType.MACD_CROSSOVER, "MACD Crossover (fast=12, slow=26, signal=9)"),
                ("4", StrategyType.BOLLINGER_BANDS, "Bollinger Bands (period=20, std_dev=2.0)"),
            ]
            for key, _, desc in strategy_options:
                console.print(f"[{key}] {desc}")
            console.print()
            
            strat_choice = Prompt.ask(
                "[bold bright_cyan]Select strategy[/bold bright_cyan]",
                choices=[opt[0] for opt in strategy_options],
                default="1",
            )
            strategy = next(opt[1] for opt in strategy_options if opt[0] == strat_choice)
            
            # Optional parameters
            period = Prompt.ask(
                "Period",
                choices=["1mo", "3mo", "6mo", "1y", "2y", "5y"],
                default="2y",
            )
            
            initial_capital_str = Prompt.ask("Initial Capital (INR)", default="100000")
            try:
                initial_capital = float(initial_capital_str)
            except ValueError:
                initial_capital = 100000.0
            
            commission_str = Prompt.ask("Commission % (e.g., 0.001 for 0.1%)", default="0.001")
            try:
                commission_pct = float(commission_str)
            except ValueError:
                commission_pct = 0.001
            
            # Run backtest
            console.clear()
            try:
                with console.status(
                    build_loading_message("Running backtest..."),
                    spinner="dots",
                ):
                    result = service.run_strategy_backtest(
                        ticker=selected_company.yahoo_ticker,
                        strategy=strategy,
                        period=period,
                        initial_capital=initial_capital,
                        commission_pct=commission_pct,
                    )
            except Exception as exc:
                logging.exception("Backtest failed.")
                show_error(f"Backtest failed: {exc}")
                console.input("\nPress Enter to continue...")
                continue
            
            # Display results
            display_backtest_result(result)
        
        elif choice == "2":
            break


if __name__ == "__main__":
    main()


def handle_ticker_comparison(state: SessionState, search_engine: CompanySearchEngine) -> None:
    """Interactive CLI workflow for comparing 2-6 stocks side-by-side."""
    from api.comparator import compare_tickers
    from ui.display import display_ticker_comparison

    console.clear()
    show_header()
    console.print("[bold bright_cyan]Multi-Ticker Comparison (2 to 6 stocks)[/bold bright_cyan]\n")
    raw = console.input("[bold]Enter 2-6 tickers comma-separated (e.g. RELIANCE.NS, TCS.NS, INFY.NS or AAPL, MSFT): [/bold]").strip()
    if not raw:
        return
    from core.search_resolver import resolve_ticker_list
    resolved_items = resolve_ticker_list(raw, engine=search_engine)
    tickers = [item.yahoo_ticker for item in resolved_items]
    if not 2 <= len(tickers) <= 6:
        show_error("Please enter between 2 and 6 tickers.")
        console.input("\nPress Enter to continue...")
        return
    period = console.input("[bold]Return period [1mo / 3mo / 1y / max] (default 1y): [/bold]").strip().lower() or "1y"
    try:
        with console.status("[bold cyan]Fetching prices & fundamentals for comparison...[/bold cyan]"):
            report = compare_tickers(tickers=tickers, period=period)
        display_ticker_comparison(report)
    except Exception as exc:
        logging.exception("Ticker comparison failed.")
        show_error(f"Ticker comparison failed: {exc}")
        console.input("\nPress Enter to continue...")
