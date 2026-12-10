# StockSense v1.0.0

[![Release](https://img.shields.io/github/v/release/PranavHakim/StockSense?color=FF8A00&style=flat-square)](https://github.com/PranavHakim/StockSense/releases/tag/v1.0.0)
[![CI](https://img.shields.io/github/actions/workflow/status/PranavHakim/StockSense/ci.yml?label=CI&color=00BFAE&style=flat-square)](https://github.com/PranavHakim/StockSense/actions)
[![Python](https://img.shields.io/badge/Python-3.12-00E5FF?style=flat-square)](https://www.python.org/)
[![Tests](https://img.shields.io/badge/Tests-487%20Passing-00BFAE?style=flat-square)](#testing)

**Research. Analyze. Invest Wisely.**  
A hybrid **PySide6 Desktop & Rich Terminal** financial intelligence suite for Indian (NSE/BSE) and global equities—featuring multi-stock screening, strategy backtesting, multi-year fundamental analysis, side-by-side ticker comparison, portfolio risk analytics, SQLite persistence, and Windows desktop alerts.

---

## Download & Quickstart

### Option 1: Standalone Windows Release (No Python Required)
1. Download **`StockSense-v1.0.0-win64.zip`** from the [v1.0.0 Release Page](https://github.com/PranavHakim/StockSense/releases/tag/v1.0.0).
2. Extract the archive and launch **`StockSense.exe`**.

### Option 2: Run from Source
```bash
git clone [https://github.com/PranavHakim/StockSense.git](https://github.com/PranavHakim/StockSense.git)
cd StockSense
pip install -r requirements.txt

# Launch PySide6 Desktop GUI
python -m gui.app

# Or launch Rich Terminal CLI
python main.py
