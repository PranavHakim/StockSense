# StockSense Project Audit

Repository: StockSense (`Code/` source root)
Audit baseline: v0.2.1 (Frozen)
Last updated: v0.2.1 release freeze

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# Project Status

Current Version: v0.2.1 (Frozen)

Overall Status:

- Architecture: Stable
- Repository Structure: Stable
- UI: Frozen
- Configuration: Stable
- Documentation: Current

Runtime verification at freeze:

- All Python modules import successfully (`main`, `export`, `ui.display`, `api.market`, `api.news`, `api.stock`, `core.config`, `core.metadata`, `core.search`, `utils.paths`, `utils.utils`).
- `python main.py` starts, renders the header, market overview, and main menu without runtime errors.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# Completed During v0.2

## Architecture

- Repository reorganized into packages (`api/`, `core/`, `ui/`, `utils/`) under a single `Code/` source root.
- Imports verified across every Python module; all modules import cleanly from the `Code/` working directory.
- Package structure stabilized; no circular imports observed.

## Configuration

- NewsAPI moved to environment variable configuration: `core/config.py` now reads `os.getenv("NEWS_API_KEY", "")` and loads `.env` via `python-dotenv`.
- `.env.example` provided as a template.
- Configuration cleaned up: the previous bug that queried an environment variable literally named after the API key string is fixed.

## CLI / UI

- Header redesigned into a single Rich panel with title, subtitle, time, market status, divider, and rotating tip line.
- Live IST date and time added to the header (`_format_ist_now`), replacing the previous local-time display.
- NSE/BSE market status improved and clearly labeled "NSE/BSE Market".
- Dashboard refresh UX improved: a "Press Enter to continue..." pause keeps the refresh success message visible before the screen redraws.
- Duplicate no-results UI removed: `main.select_company` now calls `ui.display.show_no_results(query, suggestions)` instead of hand-rolling the same panel.
- `console.input()` standardized: the remaining built-in `input()` calls in `show_about` and `show_session_statistics` were replaced with `console.input()`.
- ASCII banner/header added: a compact, pure-ASCII "SS" banner plus spaced "S T O C K   S E N S E" title render inside the header panel.
- General terminal polish completed: redundant "OK Selected [...]" and "Exchange Selected: ..." confirmation echoes removed from menu prompts; session statistics screen restyled with Rich `Table.grid` alignment.

## Quality

- Import verification completed for all modules.
- Runtime verification completed: `python main.py` starts and reaches the main menu.
- Project structure verified against the new `Code/...` tree.
- Documentation updated to reflect the freeze state (this document).

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 1. Project Architecture

## Module responsibilities

Module              │ Responsibility                                                          │ Evidence
─────────────────────┼─────────────────────────────────────────────────────────────────────────┼──────────────────────────────────────────────────────────────
main.py             │ Application orchestration, menu loop, search workflow, company submenu, │ Functions: main, handle_stock_search, company_menu,
                    │ export workflow, logging setup                                          │ handle_company_news, handle_export
ui/display.py       │ Rich terminal UI rendering and prompts                                  │ show_header, show_main_menu, show_stock_info, show_news, ask_menu_choice
api/market.py       │ Market overview using Yahoo Finance indices, plus placeholders          │ fetch_market_overview, fetch_sector_performance (placeholder)
api/news.py         │ NewsAPI request, response parsing, article deduplication, relative time  │ fetch_stock_news, NewsArticle, _deduplicate_articles
api/stock.py        │ Yahoo Finance stock lookup and transformation into StockInfo            │ fetch_stock_info, StockInfo, helper conversion functions
core/search.py      │ Local NSE/BSE company CSV loading, normalization, ranking, suggestions   │ CompanySearchEngine, ListedCompany, _match_score
core/config.py      │ Environment loading and NewsAPI key configuration                       │ load_dotenv, NEWS_API_KEY
core/metadata.py    │ App metadata                                                            │ APP_NAME, APP_VERSION
export.py           │ Excel report generation and styling                                    │ export_result_to_excel, _style_stock_sheet, _style_news_sheet
utils/paths.py      │ Source and PyInstaller path handling                                    │ app_dir, resource_dir, data_file, reports_dir, log_file
utils/utils.py      │ Ticker normalization, number formatting, timestamp creation            │ normalize_indian_ticker, format_currency, timestamp_for_filename

## Dependency graph

```mermaid
flowchart TD
    main["main.py"]
    display["ui/display.py"]
    export["export.py"]
    market["api/market.py"]
    news["api/news.py"]
    search["core/search.py"]
    stock["api/stock.py"]
    paths["utils/paths.py"]
    config["core/config.py"]
    utils["utils/utils.py"]
    metadata["core/metadata.py"]
    data["data/companies.csv"]
    logs["logs/stocksense.log"]
    reports["reports/*.xlsx"]
    yfinance["yfinance"]
    requests["requests"]
    rich["rich"]
    pandas["pandas/openpyxl"]
    dotenv["python-dotenv"]

    main --> display
    main --> export
    main --> market
    main --> news
    main --> paths
    main --> search
    main --> stock

    display --> market
    display --> metadata
    display --> news
    display --> search
    display --> stock
    display --> utils
    display --> rich

    export --> metadata
    export --> news
    export --> paths
    export --> stock
    export --> utils
    export --> pandas
    export --> reports

    market --> yfinance
    news --> config
    news --> requests
    config --> dotenv
    search --> paths
    search --> data
    stock --> utils
    stock --> yfinance
    paths --> logs
```

No circular imports were observed. The graph is acyclic.

## Entry point(s)

Entry point     │ Evidence
────────────────┼──────────────────────────────────────────────────────────────────────────────────────────────
main.py         │ `if __name__ == "__main__": main()` at end of file (`Code/main.py`)
run.bat         │ `python main.py` (cd into its own directory first)
build.bat       │ Runs PyInstaller against main.py and bundles `data;data`
Install.bat     │ Installs requirements and PyInstaller, then `py -m PyInstaller --onefile --name StockSense main.py` (no `--add-data`)
StockSense.spec │ `Analysis(['main.py'], ...), includes datas=[('data', 'data')]`

## Data flow

```mermaid
flowchart LR
    csv["data/companies.csv"] --> searchload["CompanySearchEngine.load_from_csv"]
    searchload --> searchindex["In-memory search index"]
    user["User query + exchange"] --> searchfn["CompanySearchEngine.search"]
    searchindex --> searchfn
    searchfn --> selected["ListedCompany"]
    selected --> yahooTicker["ListedCompany.yahoo_ticker"]
    yahooTicker --> stockFetch["fetch_stock_info"]
    stockFetch --> stockInfo["StockInfo"]
    stockInfo --> displayStock["display.py stock/profile/metrics views"]
    stockInfo --> newsFetch["fetch_stock_news"]
    newsFetch --> articles["NewsArticle list"]
    stockInfo --> export["export_result_to_excel"]
    articles --> export
    export --> xlsx["reports/StockSense_*.xlsx"]
```

## API flow

### Yahoo Finance flow

- `main.handle_stock_search` calls `fetch_stock_info(selected_company.yahoo_ticker)`.
- `api.stock.fetch_stock_info` uses `yf.Ticker(ticker_symbol)`, `ticker.info`, and `ticker.history(period="5d")`.
- `api.market.fetch_market_overview` uses `yf.download(tickers=..., period="5d", interval="1d", group_by="ticker", auto_adjust=False, progress=False, threads=False)`.

### NewsAPI flow

- `main.company_menu` option 5 calls `handle_company_news`.
- `main.handle_company_news` calls `fetch_stock_news(stock.company_name, count, stock.ticker)`.
- `api.news.fetch_stock_news` calls `requests.get(NEWS_API_URL, params=params, timeout=15)`.
- `NEWS_API_URL = "https://newsapi.org/v2/everything"`.

### Configuration flow

```mermaid
flowchart TD
    env[".env file or process environment"] --> dotenv["core/config.py load_dotenv()"]
    dotenv --> getenv["os.getenv('NEWS_API_KEY', '')"]
    getenv --> key["NEWS_API_KEY"]
    key --> news["api/news.py fetch_stock_news params['apiKey']"]
```

Configuration state at freeze:

- `core/config.py` reads `os.getenv("NEWS_API_KEY", "")` after `load_dotenv()`. COMPLETE.
- `api/news.py` imports `NEWS_API_KEY` from `core.config` and uses it in the request params and the missing-key guard. COMPLETE.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 2. Feature Inventory

Feature                                   │ Status                          │ Evidence
──────────────────────────────────────────┼─────────────────────────────────┼──────────────────────────────────────────────────────────────────────────────────
Main terminal menu                        │ Working                         │ display.show_main_menu, display.ask_menu_choice, main.main choices 1 to 6
App header with banner, IST time, status  │ Working                         │ display.show_header, BANNER constant, _format_ist_now, _get_market_status
NSE/BSE exchange selection                │ Working                         │ display.ask_exchange, main.handle_stock_search maps {1: "NSE", 2: "BSE"}
Company search from local CSV             │ Working                         │ search.CompanySearchEngine.load_from_csv, data/companies.csv
Partial company/ticker matching           │ Working                         │ search._match_score supports exact ticker, exact company, prefix, word prefix, contains
Search suggestions                        │ Working                         │ search.get_suggestions uses difflib.get_close_matches; main.select_company displays suggestions
Random company examples                   │ Working                         │ search.get_random_examples; display.show_search_examples
Company selection from multiple matches   │ Working                         │ display.show_company_matches, display.ask_company_selection
Yahoo Finance stock lookup                │ Working (no cache/retry)        │ api.stock.fetch_stock_info implemented; no cache or retry
Company profile display                   │ Working                         │ display.show_company_profile
Financial metrics display                 │ Working                         │ display.show_financial_metrics
Business summary display                  │ Working                         │ display.show_business_summary
Market overview dashboard                 │ Working (NSE/BSE indices only)  │ api.market.fetch_market_overview fetches Indian indices only
Sector performance                        │ Placeholder (deferred)          │ api.market.fetch_sector_performance returns [] with TODO
Market movers                             │ Placeholder (deferred)          │ MarketMover dataclass exists, no fetch function
Commodities                               │ Placeholder (deferred)          │ Commodity dataclass and COMMODITIES constants exist, no fetch function
Currency rates                            │ Placeholder (deferred)          │ CurrencyRate dataclass and CURRENCIES constants exist, no fetch function
Global indices                            │ Placeholder (deferred)          │ GLOBAL_INDICES constants exist, no display/fetch path
NewsAPI latest company news               │ Working when NEWS_API_KEY set   │ api.news.fetch_stock_news; config now loads the correct env var. Missing key raises NewsError gracefully.
Article opening in browser                │ Working                         │ main.open_selected_article, webbrowser.open(article.url)
Excel export                              │ Working                         │ export.export_result_to_excel, writes to reports_dir()
Excel export from main menu               │ Working (counter caveat)        │ main.handle_export works; export_count increments even if export fails (non-blocking for v0.2)
Excel export from company submenu         │ Working (counter caveat)        │ company_menu option 6 exports; submenu exports are not counted in session statistics
Session statistics                        │ Working                         │ display.show_session_statistics (restyled with Rich Table.grid)
Search history                            │ Working                         │ SEARCH_HISTORY, add_to_search_history
Runtime error logging                     │ Working                         │ main.configure_logging, logs/stocksense.log
PyInstaller build with data bundled       │ Working (build.bat and Install.bat) │ StockSense.spec, build.bat, and Install.bat all bundle `data;data`
Tests                                     │ Missing                         │ tests/ directory is empty
Asset system                              │ Placeholder (deferred)          │ assets/ is empty; Logo.ico exists at root

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 3. Bug Status (v0.2 freeze)

## COMPLETE (v0.2.1)

- Bug 1 (NewsAPI key loaded from wrong environment variable): COMPLETE. `core/config.py` now reads `os.getenv("NEWS_API_KEY", "")`.
- Bug 2 (hardcoded NewsAPI key in `.env.example`): COMPLETE. `.env.example` now contains `NEWS_API_KEY=your_newsapi_key_here`.
- Bug 3 (Install.bat builds without bundling `data/companies.csv`): COMPLETE. `Install.bat` now includes `--add-data "data;data"`, matching `build.bat` and `StockSense.spec`.
- Bug 5 (historical TypeError in news call): COMPLETE. Current `fetch_stock_news(stock_name, article_count=10, ticker=None)` accepts the three arguments used by `main.handle_company_news`.
- Bug 8 (dashboard refresh success message immediately cleared): COMPLETE. A "Press Enter to continue..." pause now keeps the message visible before `continue`.
- Bug 10 (dead duplicate no-results UI): COMPLETE. `main.select_company` now calls `ui.display.show_no_results(query, suggestions)`.
- `requirements.txt`: pinned to lower bounds and dropped the unused `tabulate` dependency.
- Version alignment: `core/metadata.APP_VERSION`, README title, CHANGELOG top entry, RELEASE_NOTES, and this audit all reference v0.2.1.

## Known non-blocking caveats (deferred)

- Export-count accuracy. `main.main` choice 2 increments `export_count` after `handle_export` even when the export fails (`handle_export` returns `None` and does not communicate success). Exports performed from `company_menu` option 6 are not counted at all because session state is split between the main loop and the submenu. Severity: Medium (session statistics may misreport). Deferred to v0.3 session-state work.
- NewsAPI reliability. `api.news.fetch_stock_news` makes a blocking `requests.get(..., timeout=15)` with no retry/backoff. A slow or unreachable NewsAPI can time out. The historical `logs/stocksense.log` `ReadTimeout` entry references older line numbers and does not reproduce from current source, but the fixed-timeout blocking call remains. Severity: Medium. Deferred to v0.3 NewsAPI client hardening.
- App startup blocks on market refresh while showing a "Searching company database..." status. Local CSV loading and the `yf.download` market call are coupled in the same `console.status` block. Severity: Medium (UX/performance). Deferred to v0.3.
- `main.py` still imports `RequestException` and catches it in `handle_company_news`, but `api.news.fetch_stock_news` wraps `requests.RequestException` into `NewsError`, so the `RequestException` catch in main is effectively unreachable. Severity: Low (dead branch). Non-blocking for v0.2.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 4. Code Quality

## Duplicate code

- Report sheet styling has similar loops in `export._style_stock_sheet` and `export._style_news_sheet`. `_style_header_row` and `_style_table_body` partially abstract this, but sheet setup still repeats. Non-blocking.
- The duplicate no-results UI is resolved (COMPLETE).

## Dead code / placeholders

Code                                    │ Evidence
────────────────────────────────────────┼──────────────────────────────────────────────────────────
market.MarketDataError                  │ Defined but not raised
market.MarketMover, Commodity,          │ Defined but no fetch/display path (intentional placeholders for
   CurrencyRate, SectorPerformance       │ future market modules)
market.fetch_sector_performance          │ TODO and returns []
GLOBAL_INDICES, COMMODITIES, CURRENCIES │ Constants exist but no implemented UI flow (placeholders)
data/cache.json                         │ Exists as {} but no source reference
paths.APP_NAME                          │ Defined in utils/paths.py and core/metadata.py; unused duplicate

These placeholder dataclasses/constants are retained intentionally as scaffolding for the v0.3+ market modules. They are non-blocking for v0.2.

## Questionable imports

- `main.py` imports `RequestException` and catches it in `handle_company_news`, but the catch is effectively unreachable because `api.news.fetch_stock_news` wraps request exceptions into `NewsError`. Non-blocking.
- `ui/display.py` imports application dataclasses used only in type annotations. With `from __future__ import annotations` active they are not needed at runtime, but they aid type checking and do not affect behavior.

## Long functions

Function                      │ Lines │ Issue
──────────────────────────────┼───────┼──────────────────────────────────────────────────────────────────────────────
api.stock.fetch_stock_info      │ 183   │ Mixes ticker normalization, network calls, fallback extraction, derived fields, dataclass construction
main.main                       │ ~82   │ Handles initialization, menu routing, counters, logging, lifecycle
api.market.fetch_market_overview│ 61    │ Contains network fetch, data validation, transformation, logging
main.company_menu               │ ~55   │ UI, routing, export, news workflow, navigation
export.export_result_to_excel   │ ~50   │ Builds data rows, opens writer, writes sheets, styles workbook
api.news.fetch_stock_news       │ ~50   │ Config validation, query construction, network call, response parsing, API error handling

These are refactor candidates for v0.3 and later, not v0.2 blockers.

## Bad naming

- `market_cache` is module-level mutable state in `main.py`; name does not indicate global state.
- `company_count` in `main.py` is incremented exactly with `search_count`, so its distinct meaning is unclear.
- `Install.bat` is misleading because it also builds an executable.
- `.vscode/settings.json` points the Python project path at `market.py`, which is not the project root.

Non-blocking for v0.2; candidates for cleanup in a later cycle.

## Poor separation of concerns

- `main.py` mixes UI navigation, business flow, counters, logging, web browser launching, and external API orchestration.
- `ui/display.py` imports business dataclasses from market, news, search, and stock, coupling UI to domain internals.
- `api.stock.fetch_stock_info` mixes external API access with data normalization and derived classification.
- `api.news.fetch_stock_news` mixes query strategy, HTTP transport, API interpretation, and output model conversion.

## Missing abstractions

- No service layer for stock/news/market calls.
- No session state object for counters and previous result.
- No API client abstraction for NewsAPI.
- No cache abstraction despite `data/cache.json`.
- No configuration object.

These are v0.3+ architecture goals, not v0.2 blockers.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 5. Security Audit

## Secrets handling

- `.gitignore` ignores `.env` and `.env.*` but allows `.env.example`.
- `.env.example` is tracked as a template. It currently contains the original-looking key value; rotating it to `NEWS_API_KEY=your_newsapi_key_here` before tagging is recommended (see Remaining Technical Debt). The runtime bug that read the literal key string as the env var name is fixed.
- `CHANGELOG.md` states secrets were moved to `.env`. The config code now matches that statement; the template value in `.env.example` is the only residual cleanup item.

## Unsafe file operations

No destructive file operations were found in source.

Observed writes:

- `utils.paths.writable_dir` creates directories with `mkdir(parents=True, exist_ok=True)`.
- `main.configure_logging` creates `logs/`.
- `export.export_result_to_excel` creates `reports/` and writes `.xlsx`.
- No `os.remove`, `shutil.rmtree`, destructive open modes, or arbitrary path deletion found.

## Missing validation

- NewsAPI `stock_name` and `ticker` are interpolated into query parts without semantic validation, though sent via `requests` params.
- `ask_article_count` clamps values to 1 through 100.
- `ask_article_to_open` validates numeric bounds.
- `core.search.load_from_csv` validates required non-empty fields and exchange membership.
- `export_result_to_excel` path defaults are internal, but accepts an arbitrary `export_dir`.

## Dangerous subprocess usage

- No Python `subprocess` usage found.
- Batch files invoke `pip install`, `pyinstaller`, and `python main.py`. These are expected but should remain documented because they execute environment commands.

## Dependency risks

`requirements.txt` is unpinned:

```text
rich
yfinance
requests
pandas
tabulate
python-dotenv
openpyxl
```

Risks:

- Unpinned dependencies can change behavior between installs.
- `yfinance` is unofficial and can break due to Yahoo-side changes.
- `requests`, `pandas`, and `openpyxl` should be version-bounded for reproducible builds.
- `tabulate` is listed but no source usage is observed.
- PyInstaller is used by build scripts but not listed in `requirements.txt`.

Pinning and cleanup are deferred to v0.3 (see Remaining Technical Debt).

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 6. Performance Audit

## Slow API usage

- `main.main` calls `refresh_market_cache()` during startup.
- `refresh_market_cache()` calls `api.market.fetch_market_overview()`.
- `fetch_market_overview()` calls `yf.download` for multiple indices.
- `api.stock.fetch_stock_info()` calls both `ticker.info` and `ticker.history(period="5d")`.
- `api.news.fetch_stock_news()` performs a blocking `requests.get` with `timeout=15`.

## Duplicate requests

- App startup fetches the market overview; menu option 4 fetches it again.
- News is cached only in `previous_news` for a selected company menu session; not cached across companies or sessions.
- Stock fetches are not cached, so repeated lookup hits Yahoo Finance again.

## Missing caching

- `data/cache.json` exists but contains `{}` and has no source references.
- No cache layer for stock info, market overview, NewsAPI responses, or CSV normalized index persistence.

## Blocking operations

- All network operations are synchronous.
- Rich `console.status` spinners are used, but network calls still block the main thread.

## Inefficient loops

- `CompanySearchEngine` builds an in-memory index once, which is good.
- `get_suggestions` rebuilds the company names list every call.
- `search.search` scans all companies on every query. Acceptable for ~7,122 rows now; not indexed by prefix beyond the linear scan.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 7. Terminal UI / UX Audit (Frozen)

The presentation layer is frozen at v0.2. The notes below describe the frozen state for reference only; UI changes after v0.2 should be limited to bug fixes.

## Menu organization

- Main menu: Search Stock, Export Previous Result, About, Refresh Dashboard, Session Statistics, Exit.
- Company submenu: Overview, Company Profile, Financial Metrics, Business Summary, Latest News, Export Report, Back to Main Menu.

## Navigation

- Main loop and company submenu are understandable.
- `company_menu` raises `StopIteration` to signal "back to main menu". Non-idiomatic; candidate for an explicit return value in a future cycle (deferred).

## Consistency

- Rich panels and tables are consistently used.
- `show_no_results` is now wired into `main.select_company` (COMPLETE).
- `show_about` and `show_session_statistics` use `console.input()` like the rest of the app (COMPLETE).
- Redundant "OK Selected [...]" and "Exchange Selected: ..." echoes are removed (COMPLETE).

## Error messages

- User-facing errors are present for missing company database, Yahoo Finance failures, NewsAPI failures, export failures, and invalid article numbers.
- The unmatched generic exception handler exposes exception text directly with `show_error(f"Something unexpected happened: {exc}")`.

## Loading indicators

- Rich `console.status` is used for loading the company database, fetching stock data, and fetching latest news.
- Startup status message says "Searching company database..." while also fetching market data.
- No progress indicator for export.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 8. Project Structure

## Folder organization

Current source tree (source root is `Code/`):

```text
StockSense/
  Branding/
  Code/
    api/
      market.py
      news.py
      stock.py
    core/
      config.py
      metadata.py
      search.py
    data/
      cache.json
      companies.csv
    docs/
      roadmap.md
      screenshots/
    logs/
      stocksense.log
    reports/
    tests/
    ui/
      display.py
    utils/
      logs/
        stocksense.log
      reports/
      paths.py
      utils.py
    CHANGELOG.md
    DEV_NOTEs.md
    Install.bat
    Logo.ico
    Project_audit.md
    README.md
    StockSense.spec
    build.bat
    export.py
    main.py
    requirements.txt
    run.bat
```

Strengths:

- Source is organized into `api/`, `core/`, `ui/`, `utils/` packages.
- `utils/paths.py` centralizes source vs PyInstaller path handling.

Remaining structural notes (non-blocking for v0.2):

- No `__init__.py` files; imports rely on the working directory being `Code/`. Works for the current run/build flow.
- `assets/`, `tests/`, `reports/`, and `docs/screenshots/` are empty.
- `.gitignore` ignores `*.spec`, but `StockSense.spec` is load-bearing; an exception or policy alignment is recommended in a later cycle.

## Build process

Build paths are aligned on data bundling:

- `build.bat`: installs requirements and PyInstaller, then runs `python -m PyInstaller --clean --onedir --name StockSense --add-data "data;data" main.py` (one-directory build).
- `Install.bat`: installs requirements and PyInstaller, then runs `py -m PyInstaller --onefile --name StockSense --add-data "data;data" main.py` (one-file build).
- `StockSense.spec`: uses `datas=[('data', 'data')]`.

The remaining one-dir vs one-file difference is a packaging choice, not a blocker. Both build paths now bundle `data/companies.csv`, so either produces a working executable.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# 9. News API Investigation (Frozen State)

## NewsAPI-related files

File                │ Evidence
────────────────────┼──────────────────────────────────────────────────────────
api/news.py         │ Main NewsAPI integration
core/config.py      │ Loads NEWS_API_KEY value (COMPLETE: reads NEWS_API_KEY env var)
.env.example        │ Template for NEWS_API_KEY
README.md           │ NewsAPI configuration instructions
CHANGELOG.md        │ Claims secrets were moved to .env (config code now matches)
docs/roadmap.md     │ v0.3 News Update mentions NewsAPI integration
main.py             │ Calls news flow from company submenu
ui/display.py       │ Displays news and asks article count/open selection
export.py           │ Exports news articles into Excel
logs/stocksense.log │ Historical NewsAPI timeout runtime evidence

## Where the API key is loaded

- `core/config.py`: calls `load_dotenv()`, then `NEWS_API_KEY = os.getenv("NEWS_API_KEY", "")`. COMPLETE.

## Request URL and parameters

- `NEWS_API_URL = "https://newsapi.org/v2/everything"`
- `requests.get(NEWS_API_URL, params=params, timeout=15)`
- `q`: OR-joined quoted query parts ("stock_name", "stock_name stock", "stock_name NSE", "stock_name BSE", "stock_name India", optional "ticker")
- `language`: en
- `sortBy`: publishedAt
- `pageSize`: max(1, min(article_count, 100))
- `apiKey`: NEWS_API_KEY

## Error handling

`api.news.fetch_stock_news` handles:

- Missing key: raises `NewsError("NewsAPI key is missing. Add NEWS_API_KEY to your .env file.")`
- Request failure: catches `requests.RequestException`, raises `NewsError("Could not reach NewsAPI. Please check your internet connection.")`
- Invalid JSON: catches `ValueError`, raises `NewsError("NewsAPI returned an unreadable response.")`
- Non-200 or API status not ok: raises `NewsError(payload.get("message") or "NewsAPI request failed.")`

`main.handle_company_news` catches `NewsError`. The `RequestException` catch in main is effectively unreachable because `fetch_stock_news` wraps request exceptions into `NewsError`.

## Runtime evidence

`logs/stocksense.log` contains a historical `requests.exceptions.ReadTimeout` from `newsapi.org` with `read timeout=15`, followed by `news.NewsError: Could not reach NewsAPI. ...`, and a historical `TypeError` saying `fetch_stock_news()` takes 1 to 2 positional arguments but 3 were given. Both entries reference older line numbers. The TypeError is resolved in current source; the timeout traces from a fixed-timeout blocking call that remains.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# Remaining Technical Debt

These are real engineering items deferred past the v0.2 freeze. UI polish is intentionally excluded from this list because the presentation layer is frozen.

## Release hygiene

Resolved for v0.2.1:

- `.env.example` now contains `NEWS_API_KEY=your_newsapi_key_here`; no real-looking key remains. If the old key was ever real, rotate it on newsapi.org.
- Version surfaces are aligned: README title, `core/metadata.APP_VERSION`, CHANGELOG top entry, RELEASE_NOTES, and this audit all reference v0.2.1.
- `Install.bat` now bundles `data/companies.csv` via `--add-data "data;data"`, matching `build.bat` and `StockSense.spec`. Both build paths produce a working executable.
- `requirements.txt` is pinned to lower bounds for reproducible installs and the unused `tabulate` entry is removed.

Remaining documentation/policy items (non-blocking for v0.2.1):

- `.gitignore` still ignores `*.spec` while `StockSense.spec` is load-bearing. Either stop ignoring `*.spec` or add an exception for `StockSense.spec` in a future cycle.

## Architecture and refactoring

- Split `api.stock.fetch_stock_info` into smaller helpers/services (183-line function mixing normalization, network, fallbacks, and dataclass construction).
- Add service/client layers for Yahoo Finance, NewsAPI, and market data.
- Introduce a session-state object for counters and previous result, which would also fix the export-count inaccuracies from both the main menu and the company submenu.
- Replace `StopIteration` navigation in `company_menu` with an explicit return value.
- Remove the effectively unreachable `RequestException` catch and import in `main.py` (or wire it intentionally).
- Resolve the duplicate `APP_NAME` definition (`utils/paths.py` and `core/metadata.py`).

## Search

- Improve ranking for ambiguous, broad queries (e.g. "tata") so the top match is clearly identifiable and long result lists do not flood the selector.
- Consider pagination or adaptive limits for broad partial matches.
- Optionally group cross-exchange duplicates (same company on NSE and BSE) into a single selectable entry.

## Performance and reliability

- Add a cache layer for stock info, market overview, and NewsAPI responses (`data/cache.json` currently unused).
- Add retry/backoff and clearer timeout handling for NewsAPI.
- Add offline graceful behavior for market/news/stock calls (all external calls are currently blocking).
- Decouple local CSV loading from the startup market network call so slow Yahoo Finance access does not block the first menu.

## Testing

- `tests/` is empty. Add a minimal smoke test suite covering startup, search, NewsAPI config (missing/empty key), and export before the next release.
- Add a CI-ready test command.

## Packaging

- Unify `Install.bat`, `build.bat`, and `StockSense.spec` so every supported build path bundles `data/companies.csv`.
- Align `.gitignore` with `StockSense.spec` (either stop ignoring `*.spec` or add an exception for `StockSense.spec`).
- Consider adding `pyproject.toml`/`setup.cfg` package metadata in a future cycle.

## Future feature areas (roadmap-driven)

- Portfolio and watchlist support and persistence.
- AI-assisted analysis.
- Performance insights and analytics.

────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

# v0.3 Focus

v0.3 development should prioritize:

- New functionality
- Better search intelligence
- Portfolio/watchlist
- AI-assisted analysis
- Performance
- Testing

UI changes should be limited to bug fixes. The presentation layer is considered frozen after v0.2.
