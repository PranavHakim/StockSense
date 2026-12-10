# StockSense v0.6.0

StockSense is a Python terminal application for researching Indian listed
companies. It searches a local NSE/BSE company database, fetches market data
from Yahoo Finance, fetches company news from NewsAPI, and exports research
reports to Excel.

StockSense is a research and learning tool. It does not provide financial
advice, investment recommendations, or buy/sell signals.

## Features

- NSE and BSE company search with exchange selection
- Partial company-name and ticker matching with ranking
- Search suggestions for misspelled queries
- Random company examples before every search
- Numbered company selection from multiple matches
- Live stock information with company profile and financial metrics
- Business summary, shareholding pattern, quarterly results, and dividend history
- Historical price chart (terminal-based)
- Market overview dashboard (NIFTY 50, SENSEX, BANK NIFTY, INDIA VIX)
- Market movers (NSE/BSE gainers and losers)
- Global indices, commodities, and currency rates
- Watchlist with local persistence (add/remove/view saved companies)
- Latest company news from NewsAPI with retry/backoff hardening
- Browser opening for selected articles
- Styled Excel report export
- Session statistics and search history
- Startup splash screen with SS ASCII logo and system initialization
- Rich terminal interface with IST header, market status, and ASCII banner
- Runtime error logging
- **Multi-Stock Screener with 7 built-in presets (Value & Quality, Oversold Rebound, Bullish Momentum, Large-Cap Compounders, Small-Cap Value, High ROE Leaders, Dividend Aristocrats)**
- **Custom filter builder with Exchange, Sector, P/E range, ROE, Market Cap, RSI, Trend Regime filters**
- **Saved custom presets with local JSON persistence**
- **GUI Screener View with sortable results table, double-click to Research View, Add to Watchlist**
- **Portfolio Management (holdings, transactions, price updates, risk analytics)**
- **Price Alerts (above/below target with persistence)**
- **Portfolio Risk Analytics (correlation matrix, sector exposure, holding risk, VaR)**
- **AI Summaries for stock research and news (optional, NVIDIA NIM)**

## Installation

Use Python 3.12 or newer.

```bash
python -m pip install -r requirements.txt
```

## NewsAPI Configuration

StockSense reads the NewsAPI key from an environment variable.

1. Create a `.env` file in the `Code/` directory (next to `main.py`).
2. Add your NewsAPI key:

```text
NEWS_API_KEY=your_newsapi_key_here
```

Get a key from <https://newsapi.org/>.

Do not paste API keys into `core/config.py`. Configuration is loaded via
`python-dotenv`, so `.env` is the only place a key should live.

## Running

From the `Code/` directory:

```bash
python main.py
```

On Windows (run.bat changes into its own directory automatically):

```bat
run.bat
```

## Building

On Windows, from inside `Code/`:

```bat
build.bat
```

`build.bat` installs dependencies, bundles `data/companies.csv` via
`--add-data "data;data"`, and writes the PyInstaller output into `dist/`
as a one-directory build.

`Install.bat` runs the same data-bundling build as a one-file executable.
Both build paths include `data/companies.csv`. Use `build.bat` for a
`dist/StockSense/` directory build, or `Install.bat` for a single
`dist/StockSense.exe`. Either script must be run from inside `Code/`.

## Folder Structure

Current repository layout:

```text
StockSense/
  Branding/
  Code/
    api/
      market.py
      news.py
      stock.py
      screener.py
      technicals.py
      analytics.py
      ai_summary.py
      news_intelligence.py
      nvidia_client.py
      rate_limiter.py
    core/
      config.py
      metadata.py
      search.py
      watchlist.py
      portfolio.py
      portfolio_storage.py
      alerts.py
      screener_storage.py
      app_service.py
      cache_manager.py
      cache_config.py
      settings.py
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
      charts.py
      logo.py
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
    RELEASE_NOTES.md
    StockSense.spec
    build.bat
    export.py
    main.py
    requirements.txt
    run.bat
  Git Hub.zip
  Jcode.exe
  desktop.ini
```

Source modules live under `Code/` in four packages: `api/`, `core/`, `ui/`,
and `utils/`. Run the app from inside `Code/` so the package imports resolve.

## Reports

Excel reports are written to:

```text
reports/
```

Each report contains:

- Stock Information
- News

## Logs

Runtime errors are written to:

```text
logs/stocksense.log
```

## Requirements

- Python 3.12+
- Dependencies listed in `requirements.txt`:
  - `rich` — terminal UI
  - `yfinance` — market data
  - `requests` — HTTP
  - `python-dotenv` — environment config
  - `pandas` — data processing
  - `openpyxl` — Excel export
  - `numpy` — numerical ops
  - `PySide6` — desktop GUI (optional, for `python main.py --gui`)
  - `pyinstaller` — building (optional)

## License

MIT License. See `LICENSE` for details.

## Disclaimer

StockSense is an educational tool. It does not provide financial advice,
investment recommendations, or buy/sell signals. All data is sourced from
public APIs and may be delayed or inaccurate. Verify independently before
making any financial decisions.


---

## v1.0.0 Release Notes

- **v0.7.0 — Historical Strategy Backtester:** SMA Crossover, RSI Mean Reversion, MACD Crossover, and Bollinger Bands strategies with CAGR, Sharpe, Max Drawdown, Win Rate, and equity-curve comparison.
- **v0.8.0 — Multi-Year Fundamentals & Quality Signals:** Multi-year Income, Balance Sheet, and Cash Flow extraction with 3Y CAGR, ROE, ROCE, FCF Margin, Debt/Equity, and red-flag detection.
- **v0.9.0 — Workspace, Comparison & SQLite:** Side-by-side 2–6 ticker comparison matrix with composite scoring, Windows desktop toast notifications, and SQLite persistence (`stocksense.db`) with TTL caching and automatic JSON migration.
- **v1.0.0 — Full PySide6 GUI & Production Packaging:** Dedicated PySide6 Backtester, Fundamentals, and Multi-Ticker Comparison views with interactive charts, animated loading indicator, unified company/ticker search resolver across CLI and GUI, GitHub Actions CI, and standalone `StockSense.exe` build configuration.
