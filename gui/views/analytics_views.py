"""PySide6 GUI Views for Strategy Backtester, Multi-Year Fundamentals & Multi-Ticker Comparison."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QComboBox,
    QDoubleSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QFrame,
    QMessageBox,
)

from core.app_service import StockSenseService
from core.search_resolver import resolve_ticker_query, resolve_ticker_list
from gui.workers import ServiceWorker
from gui.widgets import AnimatedLoaderBar, InteractiveSeriesChart


def _make_kpi_card(title: str, value: str = "—", accent: str = "#00E5FF") -> tuple[QFrame, QLabel]:
    card = QFrame()
    card.setStyleSheet("""
        QFrame {
            background-color: #111C2E;
            border: 1px solid #1E2E48;
            border-radius: 8px;
            padding: 10px;
        }
    """)
    layout = QVBoxLayout(card)
    layout.setContentsMargins(10, 8, 10, 8)
    layout.setSpacing(4)
    lbl_title = QLabel(title)
    lbl_title.setStyleSheet("color: #94A3B8; font-size: 11px; border: none;")
    lbl_val = QLabel(value)
    lbl_val.setStyleSheet(f"color: {accent}; font-size: 16px; font-weight: 700; border: none;")
    layout.addWidget(lbl_title)
    layout.addWidget(lbl_val)
    return card, lbl_val


class BacktesterView(QWidget):
    """Interactive Strategy Backtester view with equity-curve chart."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        header = QLabel("Strategy Backtester")
        header.setStyleSheet("font-size: 20px; font-weight: 700; color: #F5F7FA;")
        layout.addWidget(header)

        controls = QHBoxLayout()
        self.ticker_input = QLineEdit()
        self.ticker_input.setPlaceholderText("Ticker or company (e.g. RELIANCE.NS, Reliance, AAPL)")
        self.ticker_input.setText("RELIANCE.NS")
        controls.addWidget(self.ticker_input, 2)

        self.strategy_combo = QComboBox()
        self.strategy_combo.addItems(["SMA_CROSSOVER", "RSI_MEAN_REVERSION", "MACD_CROSSOVER", "BOLLINGER_BANDS"])
        controls.addWidget(self.strategy_combo, 1)

        self.period_combo = QComboBox()
        self.period_combo.addItems(["1y", "2y", "5y"])
        controls.addWidget(self.period_combo)

        self.capital_spin = QDoubleSpinBox()
        self.capital_spin.setRange(1000.0, 100_000_000.0)
        self.capital_spin.setValue(100_000.0)
        self.capital_spin.setPrefix("Capital: ")
        controls.addWidget(self.capital_spin)

        self.run_btn = QPushButton("Run Backtest")
        self.run_btn.setStyleSheet("background-color: #FF8A00; color: #0B1320; font-weight: 700; padding: 8px 16px; border-radius: 6px;")
        self.run_btn.clicked.connect(self._on_run)
        controls.addWidget(self.run_btn)
        layout.addLayout(controls)

        self.loader = AnimatedLoaderBar(self)
        layout.addWidget(self.loader)

        kpi_row = QHBoxLayout()
        for attr, label, accent in [
            ("kpi_return", "Total Return", "#00BFAE"),
            ("kpi_cagr", "CAGR", "#00E5FF"),
            ("kpi_sharpe", "Sharpe Ratio", "#F5F7FA"),
            ("kpi_drawdown", "Max Drawdown", "#F43F5E"),
            ("kpi_winrate", "Win Rate", "#FF8A00"),
        ]:
            card, val_lbl = _make_kpi_card(label, "—", accent)
            setattr(self, attr, val_lbl)
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        self.chart = InteractiveSeriesChart("Equity Curve vs Buy & Hold", self)
        layout.addWidget(self.chart, 1)

    def _on_run(self) -> None:
        raw = self.ticker_input.text().strip()
        if not raw:
            return
        resolved = resolve_ticker_query(raw)
        strategy_name = self.strategy_combo.currentText()
        period = self.period_combo.currentText()
        capital = self.capital_spin.value()

        self.loader.start(f"Backtesting {resolved.yahoo_ticker} ({strategy_name})...")
        self.run_btn.setEnabled(False)

        def _task():
            from api.backtester import StrategyType
            return self.service.run_strategy_backtest(
                ticker=resolved.yahoo_ticker,
                strategy=StrategyType[strategy_name],
                period=period,
                initial_capital=capital,
            )

        worker = ServiceWorker(_task)
        worker.signals.result.connect(self._on_result)
        worker.signals.error.connect(self._on_error)
        worker.signals.finished.connect(lambda: (self.loader.stop(), self.run_btn.setEnabled(True)))
        self.thread_pool.start(worker)

    def _on_result(self, result) -> None:
        self.kpi_return.setText(f"{result.total_return_pct:+.2f}%")
        self.kpi_cagr.setText(f"{result.cagr_pct:+.2f}%")
        self.kpi_sharpe.setText(f"{result.sharpe_ratio:.2f}" if result.sharpe_ratio is not None else "N/A")
        self.kpi_drawdown.setText(f"{result.max_drawdown_pct:.2f}%")
        self.kpi_winrate.setText(f"{result.win_rate_pct:.1f}%")
        eq = [pt.equity for pt in getattr(result, "equity_curve", [])]
        bh = [pt.benchmark_equity for pt in getattr(result, "equity_curve", []) if getattr(pt, "benchmark_equity", None) is not None]
        self.chart.plot_series({"Strategy Equity": eq, "Buy & Hold": bh}, f"Equity Curve — {result.ticker}")

    def _on_error(self, err: str) -> None:
        QMessageBox.warning(self, "Backtest Error", str(err))


class FundamentalsView(QWidget):
    """Multi-Year Fundamentals & Quality Signals view."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        header = QLabel("Multi-Year Fundamentals & Quality Signals")
        header.setStyleSheet("font-size: 20px; font-weight: 700; color: #F5F7FA;")
        layout.addWidget(header)

        controls = QHBoxLayout()
        self.ticker_input = QLineEdit()
        self.ticker_input.setPlaceholderText("Ticker or company (e.g. TCS.NS, Infosys, MSFT)")
        self.ticker_input.setText("TCS.NS")
        controls.addWidget(self.ticker_input, 2)

        self.load_btn = QPushButton("Analyze Fundamentals")
        self.load_btn.setStyleSheet("background-color: #00E5FF; color: #0B1320; font-weight: 700; padding: 8px 16px; border-radius: 6px;")
        self.load_btn.clicked.connect(self._on_load)
        controls.addWidget(self.load_btn)
        layout.addLayout(controls)

        self.loader = AnimatedLoaderBar(self)
        layout.addWidget(self.loader)

        kpi_row = QHBoxLayout()
        for attr, label, accent in [
            ("kpi_rev_cagr", "3Y Rev CAGR", "#00BFAE"),
            ("kpi_roe", "ROE", "#00E5FF"),
            ("kpi_roce", "ROCE", "#FF8A00"),
            ("kpi_fcf_margin", "FCF Margin", "#F5F7FA"),
            ("kpi_de", "Debt / Equity", "#EAB308"),
        ]:
            card, val_lbl = _make_kpi_card(label, "—", accent)
            setattr(self, attr, val_lbl)
            kpi_row.addWidget(card)
        layout.addLayout(kpi_row)

        self.table = QTableWidget(0, 6)
        self.table.setHorizontalHeaderLabels(["Fiscal Year", "Revenue", "Operating Income", "Net Income", "Free Cash Flow", "Total Debt"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

    def _on_load(self) -> None:
        raw = self.ticker_input.text().strip()
        if not raw:
            return
        resolved = resolve_ticker_query(raw)
        self.loader.start(f"Loading multi-year statements for {resolved.yahoo_ticker}...")
        self.load_btn.setEnabled(False)

        worker = ServiceWorker(lambda: self.service.get_multi_year_fundamentals(resolved.yahoo_ticker))
        worker.signals.result.connect(self._on_result)
        worker.signals.error.connect(lambda err: QMessageBox.warning(self, "Fundamentals Error", str(err)))
        worker.signals.finished.connect(lambda: (self.loader.stop(), self.load_btn.setEnabled(True)))
        self.thread_pool.start(worker)

    def _on_result(self, report) -> None:
        self.kpi_rev_cagr.setText(f"{report.revenue_cagr_3y:+.2f}%" if report.revenue_cagr_3y is not None else "N/A")
        self.kpi_roe.setText(f"{report.roe:.2f}%" if report.roe is not None else "N/A")
        self.kpi_roce.setText(f"{report.roce:.2f}%" if report.roce is not None else "N/A")
        self.kpi_fcf_margin.setText(f"{report.fcf_margin:.2f}%" if report.fcf_margin is not None else "N/A")
        self.kpi_de.setText(f"{report.debt_to_equity:.2f}" if report.debt_to_equity is not None else "N/A")

        periods = getattr(report, "periods", []) or []
        self.table.setRowCount(len(periods))
        for r_idx, p in enumerate(periods):
            vals = [p.fiscal_year, p.revenue, p.operating_income, p.net_income, p.free_cash_flow, p.total_debt]
            for c_idx, val in enumerate(vals):
                txt = str(val) if c_idx == 0 else (f"{val:,.0f}" if val is not None else "N/A")
                self.table.setItem(r_idx, c_idx, QTableWidgetItem(txt))


class ComparatorView(QWidget):
    """Side-by-side Multi-Ticker Comparison view (2-6 stocks)."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(14)

        header = QLabel("Multi-Ticker Comparison (2 to 6 Stocks)")
        header.setStyleSheet("font-size: 20px; font-weight: 700; color: #F5F7FA;")
        layout.addWidget(header)

        controls = QHBoxLayout()
        self.tickers_input = QLineEdit()
        self.tickers_input.setPlaceholderText("Comma-separated tickers or names (e.g. RELIANCE.NS, TCS.NS, INFY.NS)")
        self.tickers_input.setText("RELIANCE.NS, TCS.NS, INFY.NS")
        controls.addWidget(self.tickers_input, 3)

        self.period_combo = QComboBox()
        self.period_combo.addItems(["1y", "3mo", "1mo", "max"])
        controls.addWidget(self.period_combo)

        self.compare_btn = QPushButton("Compare Tickers")
        self.compare_btn.setStyleSheet("background-color: #00BFAE; color: #0B1320; font-weight: 700; padding: 8px 16px; border-radius: 6px;")
        self.compare_btn.clicked.connect(self._on_compare)
        controls.addWidget(self.compare_btn)
        layout.addLayout(controls)

        self.loader = AnimatedLoaderBar(self)
        layout.addWidget(self.loader)

        self.table = QTableWidget(0, 1)
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.table, 1)

    def _on_compare(self) -> None:
        resolved = resolve_ticker_list(self.tickers_input.text())
        if not 2 <= len(resolved) <= 6:
            QMessageBox.warning(self, "Invalid Selection", "Please enter between 2 and 6 tickers or company names.")
            return
        tickers = [r.yahoo_ticker for r in resolved]
        period = self.period_combo.currentText()

        self.loader.start(f"Comparing {', '.join(tickers)}...")
        self.compare_btn.setEnabled(False)

        worker = ServiceWorker(lambda: self.service.compare_tickers(tickers=tickers, period=period))
        worker.signals.result.connect(self._on_result)
        worker.signals.error.connect(lambda err: QMessageBox.warning(self, "Comparison Error", str(err)))
        worker.signals.finished.connect(lambda: (self.loader.stop(), self.compare_btn.setEnabled(True)))
        self.thread_pool.start(worker)

    def _on_result(self, report) -> None:
        rows = getattr(report, "rows", []) or []
        leaders = getattr(report, "category_leaders", {}) or {}
        self.table.setColumnCount(len(rows) + 1)
        self.table.setHorizontalHeaderLabels(["Metric"] + [r.ticker for r in rows])

        metrics = [
            ("Current Price", "current_price", lambda v: f"{v:,.2f}"),
            ("1M Return", "return_1m", lambda v: f"{v:+.2f}%"),
            ("3M Return", "return_3m", lambda v: f"{v:+.2f}%"),
            ("1Y Return", "return_1y", lambda v: f"{v:+.2f}%"),
            ("Volatility", "volatility", lambda v: f"{v:.2f}%"),
            ("Sharpe Ratio", "sharpe_ratio", lambda v: f"{v:.2f}"),
            ("P/E Ratio", "pe_ratio", lambda v: f"{v:.2f}"),
            ("ROE", "roe", lambda v: f"{v:.2f}%"),
            ("ROCE", "roce", lambda v: f"{v:.2f}%"),
            ("3Y Rev CAGR", "revenue_cagr_3y", lambda v: f"{v:+.2f}%"),
            ("FCF Margin", "fcf_margin", lambda v: f"{v:.2f}%"),
            ("Debt / Equity", "debt_to_equity", lambda v: f"{v:.2f}"),
            ("Dividend Yield", "dividend_yield", lambda v: f"{v:.2f}%"),
            ("Composite Score", "composite_score", lambda v: f"{v:.1f} / 100"),
        ]
        self.table.setRowCount(len(metrics))
        for r_idx, (label, attr, fmt) in enumerate(metrics):
            self.table.setItem(r_idx, 0, QTableWidgetItem(label))
            for c_idx, row in enumerate(rows, start=1):
                val = getattr(row, attr, None)
                if val is None:
                    txt = "N/A"
                else:
                    txt = fmt(val)
                    if leaders.get(attr) == row.ticker:
                        txt = f"★ {txt}"
                self.table.setItem(r_idx, c_idx, QTableWidgetItem(txt))
