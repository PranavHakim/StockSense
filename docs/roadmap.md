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

## Upcoming

### v0.3 News & Intelligence
- AI summaries of stock research.
- Portfolio tracking.
- Watchlist with local persistence.
- Better news intelligence and deduplication.
- Advanced analytics (comparison tools, fundamental metric summaries, performance insights).
- Search ranking improvements for broad/ambiguous queries.
- NewsAPI client hardening (retry/backoff, clearer timeout handling).
- Session-state refactor to fix export counter accuracy.
- Unit tests covering startup, search, NewsAPI config, and export.
- Pinned dependencies.

### v0.4+ (future)
- Persistent local storage for portfolio/watch data.
- Offline graceful behavior and caching for stock/news/market calls.
- Terminal-friendly charts and price trend views.
- Market movers, sector performance, commodities, currency rates, and global indices wiring (currently placeholder dataclasses).
- Stable public release and packaged executable build.
