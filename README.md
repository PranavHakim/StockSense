# StockSense v0.2.1

StockSense is a Python terminal application for researching Indian listed
companies. It searches a local NSE/BSE company database, fetches market data
from Yahoo Finance, fetches company news from NewsAPI, and exports research
reports to Excel.

StockSense is a research and learning tool. It does not provide financial
advice, investment recommendations, or buy/sell signals.

## Features

- NSE and BSE company search
- Exchange selection
- Partial company-name and ticker matching
- Search suggestions for misspelled queries
- Live stock information with company profile and financial metrics
- Market overview dashboard
- Latest company news
- Browser opening for selected articles
- Styled Excel report export
- Session statistics and search history
- Rich terminal interface
- Runtime error logging

## Installation

Use Python 3.12 or newer.

```bash
python -m pip install -r requirements.txt
```

## NewsAPI Configuration

Create a `.env` file in the `StockSense` folder:

```text
NEWS_API_KEY=your_newsapi_key_here
```

Do not paste API keys into `config.py`.

## Running

```bash
python main.py
```

On Windows:

```bat
run.bat
```

## Building

On Windows:

```bat
build.bat
```

The build script installs dependencies, bundles `data/companies.csv`, and writes
the PyInstaller output into `dist/`.

## Folder Structure

```text
StockSense/
  assets/
  data/
    companies.csv
    cache.json
  docs/
    roadmap.md
    screenshots/
  logs/
    stocksense.log
  reports/
  tests/
  config.py
  display.py
  export.py
  main.py
  market.py
  metadata.py
  news.py
  paths.py
  search.py
  stock.py
  utils.py
  requirements.txt
  README.md
  CHANGELOG.md
  build.bat
  run.bat
```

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

## Roadmap

See:

```text
docs/roadmap.md
```

## Author

Pranav Hakim
