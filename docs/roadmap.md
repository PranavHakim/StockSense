# StockSense Roadmap

## Completed

### v0.2 Search & UI Update
- Repository reorganized into packages (`api/`, `core/`, `ui/`, `utils/`).
- NSE/BSE company database search.
- Partial company and ticker search with ranking.
- Numbered company selection from multiple matches.
- Search suggestions for misspelled queries.
- Random company examples before every search.
- Live stock lookup with company profile and financial metrics.
- Market overview dashboard (Indian indices).
- Latest company news from NewsAPI.
- Excel report export.
- Session statistics and search history.
- Rich terminal interface with IST header, ASCII banner, and rotating tip line.
- NewsAPI moved to environment variable configuration.
- Runtime and import verification completed.

### v0.3 Research Terminal
- Startup/login-style full-screen splash with SS ASCII logo and system
  initialization status, requiring ENTER to continue into the dashboard.
- Market Movers (genuine NSE/BSE gainers and losers via the yfinance screener).
- Global Indices (major world indices).
- Commodities (commodity futures prices).
- Currency Rates (exchange rates against the Rupee).
- Company Search ranking improvements: ticker-prefix outranks company-name
  prefix, with deterministic tie-breaking and dedicated tests.
- Company Profile, Financial Metrics, and Business Summary views.
- Shareholding Pattern, Quarterly Results, Dividend History, and a
  Historical Price Chart in the company submenu.
- NewsAPI client hardening: bounded retries with exponential backoff,
  connect/read timeouts, transient (429/5xx) retry, permanent 4xx fast-fail,
  and a clean missing-API-key fast-fail.
- Watchlist with local JSON persistence (add/remove/view, deduplication by
  `(ticker, exchange)`, graceful corrupt-file recovery, no network on load).
- SessionState refactor: canonical shared state fixing export counter accuracy
  and news caching across the submenu.
- Unit test suite (startup, search ranking, news config, news retry, market,
  stock features, export, historical chart, imports, watchlist).
- Pinned dependencies (no new runtime dependencies added for v0.3).

## Upcoming

### v0.4+ (future)
- AI summaries of stock research.
- Portfolio tracking.
- Better news intelligence and deduplication.
- Advanced analytics (comparison tools, fundamental metric summaries,
  performance insights).
- Offline graceful behavior and caching for stock/news/market calls.
- Terminal-friendly charts and price trend views.
- Stable public release and packaged executable build.
