# StockSense v0.3.0

StockSense is now a complete Indian stock research terminal.

Highlights

- Startup splash screen with SS ASCII logo and system initialization
- Market Movers, Global Indices, Commodities, and Currency Rates
- Company submenu: Business Summary, Shareholding Pattern, Quarterly Results,
  Dividend History, and a terminal Historical Price Chart
- Watchlist with local JSON persistence (add/remove/view saved companies)
- Search ranking improvements (ticker-prefix priority with deterministic
  tie-breaking)
- NewsAPI hardening (bounded retries, timeouts, exponential backoff)
- SessionState refactor fixing export-counter accuracy and news caching
- Unit test suite covering startup, search, news, market, export, watchlist,
  and stock features

Known Limitations

- CSV-based company database
- News requires a NewsAPI key
- Market data requires an internet connection (Yahoo Finance)
- No AI features yet (planned for v0.4+)

Next Version (v0.4+)

- AI summaries
- Portfolio tracking
- Better news intelligence
- Advanced analytics
- Offline graceful behavior and caching
