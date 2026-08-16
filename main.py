"""StockSense terminal application."""

from __future__ import annotations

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
    ask_stock_name,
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
    show_session_statistics,
    show_shareholding_pattern,
    show_quarterly_results,
    show_dividend_history,
    show_historical_chart,
    show_stock_info,
    show_success,
    show_watchlist,
    show_watchlist_empty,
    show_startup_splash,
    show_warning,
)
from export import export_result_to_excel
from api.market import MarketIndex, fetch_commodities, fetch_currency_rates, fetch_global_indices, fetch_market_movers, fetch_market_overview
from api.news import NewsArticle, NewsError, fetch_stock_news
from utils.paths import log_file
from core.search import CompanySearchEngine, CompanySearchError, ListedCompany
from core.watchlist import (
    WatchlistEntry,
    add_to_watchlist,
    is_in_watchlist,
    load_watchlist,
    remove_from_watchlist,
)
from api.stock import StockDataError, StockInfo, fetch_dividend_history, fetch_historical_prices, fetch_quarterly_results, fetch_shareholding_pattern, fetch_stock_info


MAX_HISTORY = 10
LOG_FILE = log_file()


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


def main() -> None:
    """Run the StockSense application."""
    configure_logging()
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
                show_exit_message()
                time.sleep(1)
                break

            if choice not in (3, 4, 5, 11):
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
        console.print(
            "[1] Overview\n"
            "[2] Company Profile\n"
            "[3] Financial Metrics\n"
            "[4] Business Summary\n"
            "[5] Shareholding Pattern\n"
            "[6] Quarterly Results\n"
            "[7] Dividend History\n"
            "[8] Historical Chart\n"
            "[9] Latest News\n"
            "[10] Export Report\n"
            f"[11] {toggle_label}\n"
            "[12] Back to Main Menu\n"
        )

        choice = Prompt.ask(
            "Select option",
            choices=["1", "2", "3", "4", "5", "6", "7", "8", "9", "10", "11", "12"],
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
            console.clear()
            show_business_summary(stock)
            console.input("\nPress Enter to return...")

        elif choice == "5":
            handle_shareholding_pattern(stock)
            console.input("\nPress Enter to return...")

        elif choice == "6":
            handle_quarterly_results(stock)
            console.input("\nPress Enter to return...")

        elif choice == "7":
            handle_dividend_history(stock)
            console.input("\nPress Enter to return...")

        elif choice == "8":
            handle_historical_chart(stock)
            console.input("\nPress Enter to return...")

        elif choice == "9":
            handle_company_news(stock, state)
            console.input("\nPress Enter to return...")

        elif choice == "10":
            handle_export(state)
            console.input("\nPress Enter to return...")

        elif choice == "11":
            handle_watchlist_toggle(stock)

        elif choice == "12":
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


if __name__ == "__main__":
    main()
