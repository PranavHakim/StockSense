# Changelog

All notable changes to StockSense are documented in this file.

---

# v0.3.0 Research Terminal
## Added
- Startup/login-style full-screen splash with an SS ASCII logo, a system-initialization status block using real startup results, and a "Press ENTER to continue" gate before the dashboard.
- Market Movers: genuine NSE/BSE gainers and losers via the yfinance screener.
- Global Indices, Commodities, and Currency Rates market screens.
- Company submenu: Business Summary, Shareholding Pattern, Quarterly Results, Dividend History, and a terminal Historical Price Chart.
- Watchlist with local JSON persistence: add/remove/view, deduplication by `(ticker, exchange)`, graceful corrupt-file recovery, atomic writes, and no network calls on load.
- Company submenu shows a "★ saved" indicator and a dynamic Add/Remove from Watchlist toggle.
- NewsAPI client hardening: bounded retries with exponential backoff, connect/read timeouts, transient (429/5xx) retry, permanent 4xx fast-fail, and a clean missing-API-key fast-fail.
- Search ranking improvements: ticker-prefix outranks company-name prefix, with deterministic tie-breaking.
- Unit test suite covering startup, search ranking, news config, news retry, market, stock features, export, historical chart, imports, and watchlist.

## Improved
- SessionState refactor: a single canonical runtime state object fixing export-counter accuracy and news caching across the company submenu.
- Main menu and company submenu renumbered to accommodate the new v0.3 features and the Watchlist option.
- Pinned dependencies (no new runtime dependencies added for v0.3).

## Fixed
- Export counter now increments only on a successful export.
- NewsAPI no longer hangs indefinitely on a stalled endpoint (bounded timeouts and retries).

---

# v0.2.1 Frozen Release
## Added
- Repository restructure into packages (`api/`, `core/`, `ui/`, `utils/`) under a single `Code/` source root.
- Package organization stabilized with a clear import graph and no circular imports.
- Import verification across every Python module (`main`, `export`, `ui.display`, `api.market`, `api.news`, `api.stock`, `core.config`, `core.metadata`, `core.search`, `utils.paths`, `utils.utils`).
- NewsAPI environment configuration: `core/config.py` reads `NEWS_API_KEY` from the environment via `python-dotenv` with an empty fallback.
- `.env.example` template for NewsAPI configuration (placeholder only; no real key).
- IST header improvements: live IST date and time in the header via `_format_ist_now`.
- Header redesign: compact ASCII banner, spaced `S T O C K   S E N S E` title, subtitle, IST time, NSE/BSE market status, divider, and rotating tip line inside a single Rich panel.
- CLI polish: redundant `OK Selected [...]` and `Exchange Selected: ...` confirmation echoes removed from menu prompts.
- Input consistency improvements: `show_about` and `show_session_statistics` now use `console.input()` instead of the built-in `input()`.
- Session statistics screen restyled with Rich `Table.grid` for clean key/value alignment.
- Search UI improvements: numbered company selection from multiple matches, search suggestions, and random company examples.

## Improved
- No-results helper reuse: `main.select_company` now calls `ui.display.show_no_results(query, suggestions)` instead of hand-rolling a duplicate panel.
- Dashboard refresh improvements: a "Press Enter to continue..." pause keeps the refresh success message visible before the screen redraws.
- Cleaner search workflow and terminal presentation.
- Build paths unified: `Install.bat` now bundles `data/companies.csv` via `--add-data "data;data"`, matching `build.bat` and `StockSense.spec`. Both one-file and one-dir builds include the company database.
- Documentation updated (README, CHANGELOG, DEV_NOTEs, roadmap, Project_audit, RELEASE_NOTES) to the v0.2.1 freeze state.

## Fixed
- Broken imports after package restructuring (all modules import cleanly from `Code/`).
- NewsAPI configuration bug that read the literal API key string as the environment variable name (`os.getenv("bccafb4b764642a8b40e0d61c5b67981", "")` is now `os.getenv("NEWS_API_KEY", "")`).
- Removed the real-looking NewsAPI key from `.env.example`; replaced with `NEWS_API_KEY=your_newsapi_key_here`.
- Dead duplicate no-results UI in `main.select_company` is now wired to `show_no_results`.
- Dashboard refresh success message no longer vanishes before the user can read it.
- Built-in `input()` calls are standardized to `console.input()` across the UI.

## Changed
- `requirements.txt` pinned to lower bounds and dropped the unused `tabulate` dependency.

---

# v0.1.0 Stable

## Initial Release

### Features
- Company search using local database
- Yahoo Finance integration
- Live stock information
- Latest company news
- Excel export
- Session statistics
- Rich terminal interface
- Logging system
- About page
- Dashboard
- Market status
