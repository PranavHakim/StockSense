"""Tests for StockSense v1.0.0: unified search resolver, animated loader & PySide6 v1.0.0 views."""

from __future__ import annotations

import os
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication
from PySide6.QtCore import QThreadPool

from core.search import CompanySearchEngine, ListedCompany
from core.search_resolver import resolve_ticker_query, resolve_ticker_list
from gui.widgets import AnimatedLoaderBar, InteractiveSeriesChart
from gui.views.analytics_views import BacktesterView, FundamentalsView, ComparatorView
from core.app_service import StockSenseService
from core.settings import Settings


@pytest.fixture
def sample_engine() -> CompanySearchEngine:
    return CompanySearchEngine([
        ListedCompany("Reliance Industries Limited", "RELIANCE", "NSE"),
        ListedCompany("Reliance Industries Limited", "RELIANCE", "BSE"),
        ListedCompany("Tata Consultancy Services Limited", "TCS", "NSE"),
        ListedCompany("Infosys Limited", "INFY", "NSE"),
    ])


@pytest.fixture(scope="module")
def qapp():
    app = QApplication.instance()
    if app is None:
        app = QApplication([])
    return app


class TestSearchResolver:
    def test_resolve_explicit_yahoo_suffix(self, sample_engine):
        res = resolve_ticker_query("reliance.ns", engine=sample_engine)
        assert res.yahoo_ticker == "RELIANCE.NS"
        assert res.exchange == "NSE"

    def test_resolve_company_name_prefers_nse(self, sample_engine):
        res = resolve_ticker_query("Reliance Industries", engine=sample_engine)
        assert res.yahoo_ticker == "RELIANCE.NS"
        assert res.exchange == "NSE"

    def test_resolve_bare_nse_ticker(self, sample_engine):
        res = resolve_ticker_query("TCS", engine=sample_engine)
        assert res.yahoo_ticker == "TCS.NS"

    def test_resolve_us_ticker_fallback(self, sample_engine):
        res = resolve_ticker_query("AAPL", engine=sample_engine)
        assert res.yahoo_ticker == "AAPL"
        assert res.exchange == "GLOBAL"

    def test_resolve_ticker_list_deduplicates(self, sample_engine):
        items = resolve_ticker_list("Reliance, RELIANCE.NS, TCS, AAPL", engine=sample_engine)
        assert [i.yahoo_ticker for i in items] == ["RELIANCE.NS", "TCS.NS", "AAPL"]

    def test_resolve_empty_raises(self, sample_engine):
        with pytest.raises(ValueError):
            resolve_ticker_query("   ", engine=sample_engine)


class TestGuiV100Components:
    def test_animated_loader_lifecycle(self, qapp):
        loader = AnimatedLoaderBar()
        assert loader.is_loading is False
        loader.start("Fetching data...")
        assert loader.is_loading is True
        loader._tick()
        loader.stop()
        assert loader.is_loading is False

    def test_interactive_series_chart_plots(self, qapp):
        chart = InteractiveSeriesChart("Test Chart")
        chart.plot_series({"Equity": [100.0, 105.0, 112.0], "Benchmark": [100.0, 102.0, 104.0]})

    def test_analytics_views_instantiate(self, qapp):
        service = StockSenseService(Settings())
        pool = QThreadPool.globalInstance()
        bt = BacktesterView(service, pool)
        fd = FundamentalsView(service, pool)
        cp = ComparatorView(service, pool)
        assert bt.strategy_combo.count() == 4
        assert fd.table.columnCount() == 6
        assert cp.period_combo.count() == 4
        bt.close()
        fd.close()
        cp.close()
