"""Stock Research & Analytics View - Search, overview, deep dive."""

from __future__ import annotations

from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QGroupBox,
    QTabWidget,
    QSplitter,
    QAbstractItemView,
    QMessageBox,
    QFrame,
    QScrollArea,
    QSizePolicy,
)

from core.app_service import StockSenseService
from gui.workers import ServiceWorker

try:
    import pyqtgraph as pg
    PYQTGRAPH_AVAILABLE = True
except ImportError:
    PYQTGRAPH_AVAILABLE = False


class ResearchView(QWidget):
    """Stock research and analytics view."""

    # Signal to notify when watchlist changes
    watchlist_changed = Signal()

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._current_stock = None
        self._search_results = []
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Search header
        search_layout = QHBoxLayout()
        title = QLabel("Stock Research & Analytics")
        title.setProperty("heading", True)
        search_layout.addWidget(title)
        search_layout.addStretch()

        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search company or ticker (e.g., RELIANCE, TCS)...")
        self.search_input.setMinimumWidth(300)
        self.search_input.returnPressed.connect(self._perform_search)
        search_layout.addWidget(self.search_input)

        self.search_btn = QPushButton("Search")
        self.search_btn.setProperty("primary", True)
        self.search_btn.clicked.connect(self._perform_search)
        search_layout.addWidget(self.search_btn)

        layout.addLayout(search_layout)

        # Search results (initially hidden)
        self.results_group = QGroupBox("Search Results")
        self.results_group.hide()
        results_layout = QVBoxLayout(self.results_group)
        self.results_table = self._create_table(["Symbol", "Name", "Exchange", "Action"])
        self.results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        results_layout.addWidget(self.results_table)
        layout.addWidget(self.results_group)

        # Main content splitter
        splitter = QSplitter(Qt.Orientation.Horizontal)
        layout.addWidget(splitter, 1)

        # Left panel - Quote Summary & Key Metrics
        left_panel = self._create_left_panel()
        splitter.addWidget(left_panel)

        # Right panel - Tabs for deep dive
        right_panel = self._create_right_panel()
        splitter.addWidget(right_panel)

        splitter.setStretchFactor(0, 1)
        splitter.setStretchFactor(1, 2)

    def _create_left_panel(self) -> QWidget:
        """Create left panel with quote summary and key metrics."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # Quote Summary Card
        self.quote_group = QGroupBox("Quote Summary")
        self.quote_group.hide()
        quote_layout = QVBoxLayout(self.quote_group)

        # Company name and ticker
        self.company_name_label = QLabel()
        self.company_name_label.setProperty("heading", True)
        quote_layout.addWidget(self.company_name_label)

        self.ticker_label = QLabel()
        self.ticker_label.setProperty("muted", True)
        quote_layout.addWidget(self.ticker_label)

        # Price row
        price_layout = QHBoxLayout()
        self.price_label = QLabel()
        self.price_label.setStyleSheet("font-size: 28px; font-weight: 700; color: #F5F7FA;")
        price_layout.addWidget(self.price_label)

        self.change_label = QLabel()
        self.change_label.setStyleSheet("font-size: 16px; font-weight: 500;")
        price_layout.addWidget(self.change_label)
        price_layout.addStretch()
        quote_layout.addLayout(price_layout)

        # Key metrics grid
        metrics_layout = QHBoxLayout()
        self.metrics_labels = {}
        for key, label_text in [
            ("prev_close", "Prev Close"),
            ("open", "Open"),
            ("high", "Day High"),
            ("low", "Day Low"),
            ("volume", "Volume"),
            ("market_cap", "Market Cap"),
        ]:
            metric_frame = QFrame()
            metric_frame.setProperty("card", True)
            metric_frame.setMinimumWidth(120)
            metric_vbox = QVBoxLayout(metric_frame)
            metric_vbox.setContentsMargins(12, 8, 12, 8)
            metric_vbox.setSpacing(4)

            label = QLabel(label_text)
            label.setProperty("muted", True)
            label.setStyleSheet("font-size: 11px;")
            metric_vbox.addWidget(label)

            value = QLabel("—")
            value.setStyleSheet("font-size: 14px; font-weight: 600;")
            metric_vbox.addWidget(value)
            self.metrics_labels[key] = value

            metrics_layout.addWidget(metric_frame)

        quote_layout.addLayout(metrics_layout)
        layout.addWidget(self.quote_group)

        # Fundamental Health Card
        self.health_group = QGroupBox("Fundamental Health")
        self.health_group.hide()
        health_layout = QVBoxLayout(self.health_group)

        # Health grade
        grade_layout = QHBoxLayout()
        self.health_grade_label = QLabel("Grade: —")
        self.health_grade_label.setStyleSheet("font-size: 18px; font-weight: 700;")
        grade_layout.addWidget(self.health_grade_label)

        self.health_score_label = QLabel("Score: —/100")
        self.health_score_label.setStyleSheet("font-size: 16px; font-weight: 500;")
        self.health_score_label.setProperty("muted", True)
        grade_layout.addWidget(self.health_score_label)
        grade_layout.addStretch()
        health_layout.addLayout(grade_layout)

        # Signal strength
        self.signal_label = QLabel("Signal: —")
        self.signal_label.setStyleSheet("font-size: 14px; font-weight: 500;")
        health_layout.addWidget(self.signal_label)

        # Watchlist toggle
        self.watchlist_btn = QPushButton("Add to Watchlist")
        self.watchlist_btn.setProperty("primary", True)
        self.watchlist_btn.clicked.connect(self._toggle_watchlist)
        health_layout.addWidget(self.watchlist_btn)

        layout.addWidget(self.health_group)
        layout.addStretch()

        return panel

    def _create_right_panel(self) -> QWidget:
        """Create right panel with tabs for deep dive data."""
        panel = QWidget()
        layout = QVBoxLayout(panel)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        self.tabs = QTabWidget()
        self.tabs.hide()

        # Historical Prices tab - with chart and table
        prices_widget = QWidget()
        prices_layout = QVBoxLayout(prices_widget)
        prices_layout.setContentsMargins(0, 0, 0, 0)
        prices_layout.setSpacing(8)

        # Chart (pyqtgraph) if available
        self.price_chart = None
        if PYQTGRAPH_AVAILABLE:
            self.price_chart = pg.PlotWidget()
            self.price_chart.setBackground('#0B1320')
            self.price_chart.showGrid(x=True, y=True, alpha=0.3)
            self.price_chart.getAxis('bottom').setPen(pg.mkPen('#F5F7FA'))
            self.price_chart.getAxis('left').setPen(pg.mkPen('#F5F7FA'))
            self.price_chart.getAxis('bottom').setTextPen(pg.mkPen('#F5F7FA'))
            self.price_chart.getAxis('left').setTextPen(pg.mkPen('#F5F7FA'))
            self.price_chart.setLabel('left', 'Price', color='#F5F7FA')
            self.price_chart.setLabel('bottom', 'Date', color='#F5F7FA')
            self.price_chart.setMinimumHeight(250)
            prices_layout.addWidget(self.price_chart, 2)
        else:
            # Placeholder when pyqtgraph not available
            chart_placeholder = QLabel("pyqtgraph not installed - chart unavailable")
            chart_placeholder.setProperty("muted", True)
            chart_placeholder.setAlignment(Qt.AlignmentFlag.AlignCenter)
            chart_placeholder.setMinimumHeight(100)
            prices_layout.addWidget(chart_placeholder)

        # Table
        self.prices_table = self._create_table(
            ["Date", "Open", "High", "Low", "Close", "Volume"]
        )
        prices_layout.addWidget(self.prices_table, 1)
        self.tabs.addTab(prices_widget, "Historical Prices")

        # Quarterly Results tab
        self.quarterly_table = self._create_table(
            ["Quarter", "Revenue", "Net Profit", "EPS", "YoY Rev %", "YoY Profit %"]
        )
        self.tabs.addTab(self.quarterly_table, "Quarterly Results")

        # Shareholding Pattern tab
        self.shareholding_table = self._create_table(
            ["Category", "Holders", "Shares", "% Holding"]
        )
        self.tabs.addTab(self.shareholding_table, "Shareholding")

        # Dividends tab
        self.dividends_table = self._create_table(
            ["Ex-Date", "Dividend", "Type", "Yield %"]
        )
        self.tabs.addTab(self.dividends_table, "Dividends")

        layout.addWidget(self.tabs)
        return panel

    def _create_table(self, headers: list[str]) -> QTableWidget:
        """Create a configured table widget."""
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setAlternatingRowColors(True)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        table.horizontalHeader().setStretchLastSection(True)
        table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        table.verticalHeader().setVisible(False)
        table.setShowGrid(False)
        return table

    def _perform_search(self) -> None:
        """Perform company search."""
        query = self.search_input.text().strip()
        if not query:
            return

        self.search_btn.setEnabled(False)
        self.search_btn.setText("Searching...")

        worker = ServiceWorker(self.service.search_companies, query)
        worker.signals.finished.connect(self._on_search_results)
        worker.signals.error.connect(self._on_search_error)
        self.thread_pool.start(worker)

    def _on_search_results(self, results: list) -> None:
        """Handle search results."""
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search")
        self._search_results = results

        if not results:
            self.results_group.hide()
            QMessageBox.information(self, "No Results", "No companies found matching your search.")
            return

        self.results_group.show()
        self.results_table.setRowCount(0)
        for company in results:
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)
            self.results_table.setItem(row, 0, QTableWidgetItem(company.ticker))
            self.results_table.setItem(row, 1, QTableWidgetItem(company.company_name))
            self.results_table.setItem(row, 2, QTableWidgetItem(company.exchange))

            select_btn = QPushButton("Select")
            select_btn.setProperty("primary", True)
            select_btn.clicked.connect(lambda _, c=company: self._load_stock(c))
            self.results_table.setCellWidget(row, 3, select_btn)

    def _on_search_error(self, error: str) -> None:
        """Handle search error."""
        self.search_btn.setEnabled(True)
        self.search_btn.setText("Search")
        QMessageBox.warning(self, "Search Error", f"Search failed:\n{error}")

    def _load_stock(self, company) -> None:
        """Load stock overview and deep dive."""
        self.results_group.hide()
        self.search_input.setText(f"{company.company_name} ({company.ticker})")

        # Load overview first
        self.quote_group.hide()
        self.health_group.hide()
        self.tabs.hide()

        worker = ServiceWorker(self.service.get_stock_overview, company.ticker)
        worker.signals.finished.connect(self._on_overview_loaded)
        worker.signals.error.connect(self._on_overview_error)
        self.thread_pool.start(worker)

        # Load deep dive in background
        deep_worker = ServiceWorker(self.service.get_stock_deep_dive, company.ticker)
        deep_worker.signals.finished.connect(self._on_deep_dive_loaded)
        deep_worker.signals.error.connect(self._on_deep_dive_error)
        self.thread_pool.start(deep_worker)

    def _on_overview_loaded(self, stock) -> None:
        """Handle loaded stock overview."""
        self._current_stock = stock
        self.quote_group.show()
        self.tabs.show()

        self.company_name_label.setText(stock.company_name)
        self.ticker_label.setText(f"{stock.ticker} • {stock.exchange} • {stock.sector}")

        self.price_label.setText(f"{stock.current_price:,.2f}")
        change = stock.change
        change_pct = stock.change_percent
        if change >= 0:
            self.change_label.setText(f"▲ {change:+.2f} ({change_pct:+.2f}%)")
            self.change_label.setStyleSheet("font-size: 16px; font-weight: 500; color: #00BFAE;")
            self.price_label.setStyleSheet("font-size: 28px; font-weight: 700; color: #00BFAE;")
        else:
            self.change_label.setText(f"▼ {change:+.2f} ({change_pct:+.2f}%)")
            self.change_label.setStyleSheet("font-size: 16px; font-weight: 500; color: #EF4444;")
            self.price_label.setStyleSheet("font-size: 28px; font-weight: 700; color: #EF4444;")

        self.metrics_labels["prev_close"].setText(f"{stock.previous_close:,.2f}")
        self.metrics_labels["open"].setText(f"{stock.open:,.2f}")
        self.metrics_labels["high"].setText(f"{stock.day_high:,.2f}")
        self.metrics_labels["low"].setText(f"{stock.day_low:,.2f}")
        self.metrics_labels["volume"].setText(f"{stock.volume:,.0f}" if stock.volume else "—")
        self.metrics_labels["market_cap"].setText(
            f"{stock.market_cap/1e7:,.0f} Cr" if stock.market_cap else "—"
        )

    def _on_overview_error(self, error: str) -> None:
        """Handle overview load error."""
        QMessageBox.warning(self, "Error", f"Failed to load stock overview:\n{error}")

    def _on_deep_dive_loaded(self, deep_dive) -> None:
        """Handle loaded deep dive data."""
        self.health_group.show()

        # Fundamental analysis
        fa = deep_dive.fundamental_analysis
        self.health_grade_label.setText(f"Grade: {fa.health_grade.value}")
        self.health_score_label.setText(f"Score: {fa.score.total_score:.0f}/100")

        # Color code grade
        grade_colors = {
            "A+": "#00BFAE", "A": "#00BFAE", "A-": "#00BFAE",
            "B+": "#00E5FF", "B": "#00E5FF", "B-": "#00E5FF",
            "C+": "#FF8A00", "C": "#FF8A00", "C-": "#FF8A00",
            "D": "#EF4444", "F": "#EF4444",
        }
        color = grade_colors.get(fa.health_grade.value, "#94A3B8")
        self.health_grade_label.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {color};")

        self.signal_label.setText(f"Signal: {fa.signal_strength.value}")

        # Update watchlist button state
        from core.watchlist import is_in_watchlist, WatchlistEntry
        entry = WatchlistEntry(
            name=deep_dive.stock.company_name,
            ticker=deep_dive.stock.ticker,
            exchange=deep_dive.stock.exchange,
        )
        in_watchlist = is_in_watchlist(entry)
        self.watchlist_btn.setText("Remove from Watchlist" if in_watchlist else "Add to Watchlist")
        self.watchlist_btn.setProperty("danger", in_watchlist)
        self.watchlist_btn.style().unpolish(self.watchlist_btn)
        self.watchlist_btn.style().polish(self.watchlist_btn)

        # Populate historical prices
        self.prices_table.setRowCount(0)
        for price in deep_dive.historical_prices[:100]:  # Limit to 100 rows
            row = self.prices_table.rowCount()
            self.prices_table.insertRow(row)
            self.prices_table.setItem(row, 0, QTableWidgetItem(str(price.date)))
            self.prices_table.setItem(row, 1, QTableWidgetItem(f"{price.open:,.2f}" if price.open else "—"))
            self.prices_table.setItem(row, 2, QTableWidgetItem(f"{price.high:,.2f}" if price.high else "—"))
            self.prices_table.setItem(row, 3, QTableWidgetItem(f"{price.low:,.2f}" if price.low else "—"))
            self.prices_table.setItem(row, 4, QTableWidgetItem(f"{price.close:,.2f}" if price.close else "—"))
            self.prices_table.setItem(row, 5, QTableWidgetItem(f"{price.volume:,.0f}" if price.volume else "—"))

        # Populate price chart (pyqtgraph)
        if self.price_chart and deep_dive.historical_prices:
            self.price_chart.clear()
            # Extract dates and close prices
            dates = []
            closes = []
            for i, price in enumerate(deep_dive.historical_prices):
                if price.close is not None:
                    dates.append(i)  # Use index for x-axis
                    closes.append(price.close)
            if closes:
                # Plot with cyan line
                pen = pg.mkPen('#00E5FF', width=2)
                self.price_chart.plot(dates, closes, pen=pen, name='Close Price')
                # Add scatter points for latest
                self.price_chart.plot([dates[-1]], [closes[-1]], pen=None,
                    symbol='o', symbolSize=8, symbolBrush='#00E5FF', symbolPen='#00E5FF')

        # Populate quarterly results
        self.quarterly_table.setRowCount(0)
        for qr in deep_dive.quarterly_results:
            row = self.quarterly_table.rowCount()
            self.quarterly_table.insertRow(row)
            self.quarterly_table.setItem(row, 0, QTableWidgetItem(str(qr.quarter)))
            self.quarterly_table.setItem(row, 1, QTableWidgetItem(f"{qr.revenue/1e7:,.1f} Cr" if qr.revenue else "—"))
            self.quarterly_table.setItem(row, 2, QTableWidgetItem(f"{qr.net_profit/1e7:,.1f} Cr" if qr.net_profit else "—"))
            self.quarterly_table.setItem(row, 3, QTableWidgetItem(f"{qr.eps:.2f}" if qr.eps else "—"))
            self.quarterly_table.setItem(row, 4, QTableWidgetItem(f"{qr.yoy_revenue_growth:+.1f}%" if qr.yoy_revenue_growth else "—"))
            self.quarterly_table.setItem(row, 5, QTableWidgetItem(f"{qr.yoy_profit_growth:+.1f}%" if qr.yoy_profit_growth else "—"))

        # Populate shareholding
        self.shareholding_table.setRowCount(0)
        if deep_dive.shareholding_pattern:
            sp = deep_dive.shareholding_pattern
            categories = [
                ("Promoters", sp.promoters_holders, sp.promoters_shares, sp.promoters_pct),
                ("FII", sp.fii_holders, sp.fii_shares, sp.fii_pct),
                ("DII", sp.dii_holders, sp.dii_shares, sp.dii_pct),
                ("Public", sp.public_holders, sp.public_shares, sp.public_pct),
                ("Others", sp.others_holders, sp.others_shares, sp.others_pct),
            ]
            for cat, holders, shares, pct in categories:
                row = self.shareholding_table.rowCount()
                self.shareholding_table.insertRow(row)
                self.shareholding_table.setItem(row, 0, QTableWidgetItem(cat))
                self.shareholding_table.setItem(row, 1, QTableWidgetItem(f"{holders:,.0f}" if holders else "—"))
                self.shareholding_table.setItem(row, 2, QTableWidgetItem(f"{shares:,.0f}" if shares else "—"))
                self.shareholding_table.setItem(row, 3, QTableWidgetItem(f"{pct:.2f}%" if pct else "—"))

        # Populate dividends
        self.dividends_table.setRowCount(0)
        for div in deep_dive.dividend_history[:50]:  # Limit to 50
            row = self.dividends_table.rowCount()
            self.dividends_table.insertRow(row)
            self.dividends_table.setItem(row, 0, QTableWidgetItem(str(div.ex_date) if div.ex_date else "—"))
            self.dividends_table.setItem(row, 1, QTableWidgetItem(f"{div.dividend:.2f}" if div.dividend else "—"))
            self.dividends_table.setItem(row, 2, QTableWidgetItem(div.dividend_type if div.dividend_type else "—"))
            self.dividends_table.setItem(row, 3, QTableWidgetItem(f"{div.yield_pct:.2f}%" if div.yield_pct else "—"))

    def _on_deep_dive_error(self, error: str) -> None:
        """Handle deep dive error."""
        # Don't show error dialog for deep dive, just log
        print(f"Deep dive error: {error}")

    def _toggle_watchlist(self) -> None:
        """Toggle current stock in watchlist."""
        if not self._current_stock:
            return

        from core.watchlist import WatchlistEntry, is_in_watchlist
        entry = WatchlistEntry(
            name=self._current_stock.company_name,
            ticker=self._current_stock.ticker,
            exchange=self._current_stock.exchange,
        )

        added = self.service.toggle_watchlist(self._current_stock)
        self.watchlist_changed.emit()

        if added:
            self.watchlist_btn.setText("Remove from Watchlist")
            self.watchlist_btn.setProperty("danger", True)
        else:
            self.watchlist_btn.setText("Add to Watchlist")
            self.watchlist_btn.setProperty("danger", False)

        self.watchlist_btn.style().unpolish(self.watchlist_btn)
        self.watchlist_btn.style().polish(self.watchlist_btn)