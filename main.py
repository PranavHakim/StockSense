"""StockSense v0.2.0 terminal application."""

from __future__ import annotations

import logging
import sys
import time
import webbrowser
from pathlib import Path
from datetime import datetime
from market import fetch_market_overview
from rich.prompt import Prompt
from display import show_market_overview

from requests import RequestException

from display import (
    ask_article_count,
    ask_article_to_open,
    ask_menu_choice,
    ask_exchange,
    ask_stock_name,
    build_loading_message,
    console,
    show_about,
    show_dashboard_tip,
    show_error,
    show_header,
    show_main_menu,
    show_news,
    show_stock_info,
    show_success,
    show_warning,
    ask_company_selection,
    show_exit_message,
    show_footer,
    show_company_matches,
    show_session_statistics,
    show_company_profile,
    show_business_summary,
    show_financial_metrics,
)
from export import export_result_to_excel
from news import NewsArticle, NewsError, fetch_stock_news
from search import CompanySearchEngine, CompanySearchError, ListedCompany
from stock import StockDataError, StockInfo, fetch_stock_info

SEARCH_HISTORY: list[str] = []
MAX_HISTORY = 10
market_cache = []

def add_to_search_history(company: str) -> None:
    """Store the latest successful searches."""

    global SEARCH_HISTORY

    if company in SEARCH_HISTORY:
        SEARCH_HISTORY.remove(company)

    SEARCH_HISTORY.insert(0, company)

    del SEARCH_HISTORY[MAX_HISTORY:]


APP_DIR = (
    Path(sys.executable).resolve().parent
    if getattr(sys, "frozen", False)
    else Path(__file__).resolve().parent
)
LOG_FILE = APP_DIR / "logs" / "stocksense.log"


def configure_logging() -> None:
    """Configure application logging for runtime errors."""
    LOG_FILE.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        filename=LOG_FILE,
        level=logging.ERROR,
        format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    )


def main() -> None:
    """Run the StockSense application."""
    configure_logging()

    previous_stock: StockInfo | None = None
    previous_news: list[NewsArticle] = []

    # Session Statistics
    session_start = datetime.now()
    search_count = 0
    company_count = 0
    export_count = 0

    try:
        try:
            with console.status(
                build_loading_message("Searching company database..."),
                spinner="dots",
            ):
                search_engine = CompanySearchEngine.load_from_csv()
                global market_cache
                market_cache = fetch_market_overview()
        except CompanySearchError as exc:
            logging.exception("Company database failed to load.")
            show_error(str(exc))
            return

        while True:
            console.clear()
            
            show_header()

            show_market_overview(market_cache)

            show_main_menu()
            show_dashboard_tip()
            show_footer()

            choice = ask_menu_choice()

            if choice == 1:
                previous_stock, previous_news = handle_stock_search(search_engine)

                if previous_stock is not None:
                    search_count += 1
                    company_count += 1

            elif choice == 2:
                handle_export(previous_stock, previous_news)

                if previous_stock is not None:
                    export_count += 1

            elif choice == 3:
                console.clear()
                show_about()

            elif choice == 4:
                market_cache = fetch_market_overview()
                show_success("Market dashboard refreshed.")
                continue

            elif choice == 5:
                console.clear()
                show_session_statistics(
                    session_start,
                    search_count,
                    company_count,
                    export_count,
                    SEARCH_HISTORY,
                )

            elif choice == 6:
                show_exit_message()
                time.sleep(1)
                break

            # Don't ask for another Enter after About,
            # Refresh Dashboard, Session Statistics or Exit.
            if choice not in (3, 4, 5, 6):
                show_footer()
                console.input("\nPress Enter to continue...")

    except KeyboardInterrupt:
        console.print()
        show_warning("StockSense closed safely.")

    except Exception as exc:
        logging.exception("Unexpected application error.")
        show_error(f"Something unexpected happened: {exc}")
def handle_stock_search(
    search_engine: CompanySearchEngine,
) -> tuple[StockInfo | None, list[NewsArticle]]:
    """Fetch and display stock data and news."""
    exchange_choice = ask_exchange()

    exchange_map = {
          1: "NSE",
          2: "BSE",
    }
    selected_exchange = exchange_map[exchange_choice]

    examples = search_engine.get_random_examples()
    
    stock_query = ask_stock_name(examples)

    if not stock_query:
        show_warning("Search cancelled because no stock was entered.")
        return None, []

    selected_company = select_company(
        search_engine,
        stock_query,
        selected_exchange,
    )

    if selected_company is None:
        return None, []
    try:
        with console.status(
            build_loading_message("Fetching stock data..."),
            spinner="dots",
        ):
            stock = fetch_stock_info(selected_company.yahoo_ticker)
    except StockDataError as exc:
        logging.exception("Stock data error.")
        show_error(f"Unable to retrieve market data. {exc}")
        return None, []
    except Exception as exc:
        logging.exception("Unexpected Yahoo Finance error.")
        show_error(f"Internet connection unavailable or Yahoo Finance error: {exc}")
        return None, []

    show_success("Stock found.")
    show_success("Data loaded successfully.")

    add_to_search_history(stock.company_name)

    try:
        return company_menu(stock, [])
    except StopIteration:
        return stock, []

def company_menu(
    stock: StockInfo,
    previous_news: list[NewsArticle],
) -> tuple[StockInfo, list[NewsArticle]]:

    while True:

        console.clear()

        console.rule(f"[bold cyan]{stock.company_name}")

        console.print(
            "[1] Overview\n"
            "[2] Company Profile\n"
            "[3] Financial Metrics\n"
            "[4] Business Summary\n"
            "[5] Latest News\n"
            "[6] Export Report\n"
            "[7] Back to Main Menu\n"
        )

        choice = Prompt.ask(
            "Select option",
            choices=["1","2","3","4","5","6","7"],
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

            console.clear()

            if not previous_news:

                count = ask_article_count(default=10)

                try:
                    with console.status(
                        "Fetching latest news...",
                        spinner="dots",
                    ):

                        previous_news = fetch_stock_news(
                            stock.company_name,
                            count,
                            stock.ticker,
                        )

                except NewsError as exc:
                    show_error(str(exc))
                    console.input("\nPress Enter to return...")
                    continue

                except RequestException:
                    show_error("No internet connection.")
                    console.input("\nPress Enter to return...")
                    continue

            show_news(previous_news)

            open_selected_article(previous_news)

            console.input("\nPress Enter to return...")

        elif choice == "6":

            handle_export(
                stock,
                previous_news,
            )

            console.input("\nPress Enter to return...")

        elif choice == "7":

            raise StopIteration


def select_company(
    search_engine: CompanySearchEngine,
    query: str,
    exchange: str,
) -> ListedCompany | None:
    """Search the local database and resolve the user's selected company."""
    matches = search_engine.search(
        query,
        exchange,
    )

    if not matches:
        
        suggestions = search_engine.get_suggestions(query)
        
        console.print()
        show_error(f'No results found for "{query}"')

        console.print("[bold yellow]Possible reasons:[/bold yellow]")
        console.print(" • Typing mistake")
        console.print(" • Wrong exchange selected")
        console.print(" • Company isn't listed")
        
        if suggestions:
            console.print()
            console.print("[bold green]Did you mean?[/bold green]")
            
            for company in suggestions:
                console.print(f" • {company}")

        console.print()
        console.print("[cyan]Try:[/cyan]")
        console.print(" • Use a shorter keyword")
        console.print(" • Search by ticker")
        console.print(" • Check the spelling")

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


def handle_export(
    previous_stock: StockInfo | None,
    previous_news: list[NewsArticle],
) -> None:
    """Export the latest search result."""
    if previous_stock is None:
        show_warning("No previous stock result is available to export.")
        return

    try:
        path = export_result_to_excel(previous_stock, previous_news)
    except Exception as exc:
        logging.exception("Excel export failed.")
        show_error(f"Could not export Excel report: {exc}")
        return

    show_success(f"Exported Excel report to {path}")


if __name__ == "__main__":
    main()
