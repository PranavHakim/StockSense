"""Market & Watchlist View - Market snapshot and watchlist."""

from __future__ import annotations

from decimal import Decimal
from typing import Any

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QTableWidget,
    QTableWidgetItem,
    QPushButton,
    QLabel,
    QHeaderView,
    QGroupBox,
    QSplitter,
    QAbstractItemView,
    QMessageBox,
)

from core.app_service import StockSenseService
from gui.workers import ServiceWorker


class MarketView(QWidget):
    """Market snapshot and watchlist view."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._setup_ui()
        self._load_market_snapshot()
        self._load_watchlist()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header with refresh button
        header_layout = QHBoxLayout()
        title = QLabel("Market & Watchlist")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.refresh_btn = QPushButton("Refresh")
        self.refresh_btn.setProperty("primary", True)
        self.refresh_btn.clicked.connect(self._load_market_snapshot)
        header_layout.addWidget(self.refresh_btn)
        layout.addLayout(header_layout)

        # Splitter for market snapshot and watchlist
        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter)

        # Market Snapshot Section
        market_group = QGroupBox("Market Snapshot")
        market_layout = QVBoxLayout(market_group)

        # Tabs for different market data
        from PySide6.QtWidgets import QTabWidget
        self.market_tabs = QTabWidget()
        market_layout.addWidget(self.market_tabs)

        # Indices Overview tab
        self.indices_table = self._create_table(["Index", "Value", "Change", "Change %"])
        self.market_tabs.addTab(self.indices_table, "Indices")

        # Gainers tab
        self.gainers_table = self._create_table(["Symbol", "Name", "Price", "Change %"])
        self.market_tabs.addTab(self.gainers_table, "Top Gainers")

        # Losers tab
        self.losers_table = self._create_table(["Symbol", "Name", "Price", "Change %"])
        self.market_tabs.addTab(self.losers_table, "Top Losers")

        # Global Indices tab
        self.global_table = self._create_table(["Index", "Value", "Change", "Change %"])
        self.market_tabs.addTab(self.global_table, "Global Indices")

        # Commodities tab
        self.commodities_table = self._create_table(["Commodity", "Price", "Change", "Change %"])
        self.market_tabs.addTab(self.commodities_table, "Commodities")

        # Currencies tab
        self.currencies_table = self._create_table(["Pair", "Rate", "Change", "Change %"])
        self.market_tabs.addTab(self.currencies_table, "FX Rates")

        splitter.addWidget(market_group)

        # Watchlist Section
        watchlist_group = QGroupBox("Watchlist")
        watchlist_layout = QVBoxLayout(watchlist_group)

        self.watchlist_table = self._create_table(
            ["Symbol", "Name", "Exchange", "Last Price", "Change", "Change %", "Action"]
        )
        self.watchlist_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        watchlist_layout.addWidget(self.watchlist_table)

        # Empty state label
        self.watchlist_empty = QLabel("Watchlist is empty. Add stocks from Research view.")
        self.watchlist_empty.setProperty("muted", True)
        self.watchlist_empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.watchlist_empty.hide()
        watchlist_layout.addWidget(self.watchlist_empty)

        splitter.addWidget(watchlist_group)
        splitter.setStretchFactor(0, 3)
        splitter.setStretchFactor(1, 2)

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

    def _load_market_snapshot(self) -> None:
        """Load market snapshot in background."""
        self.refresh_btn.setEnabled(False)
        self.refresh_btn.setText("Loading...")

        worker = ServiceWorker(self.service.get_market_snapshot)
        worker.signals.finished.connect(self._on_market_snapshot_loaded)
        worker.signals.error.connect(self._on_market_error)
        self.thread_pool.start(worker)

    def _on_market_snapshot_loaded(self, snapshot) -> None:
        """Handle loaded market snapshot."""
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("Refresh")

        # Populate Indices Overview
        self._populate_table(self.indices_table, snapshot.overview, self._format_index_row)

        # Populate Gainers
        self._populate_table(self.gainers_table, snapshot.gainers, self._format_mover_row)

        # Populate Losers
        self._populate_table(self.losers_table, snapshot.losers, self._format_mover_row)

        # Populate Global Indices
        self._populate_table(self.global_table, snapshot.global_indices, self._format_index_row)

        # Populate Commodities
        self._populate_table(self.commodities_table, snapshot.commodities, self._format_commodity_row)

        # Populate Currencies
        self._populate_table(self.currencies_table, snapshot.currencies, self._format_currency_row)

    def _on_market_error(self, error: str) -> None:
        """Handle market data error."""
        self.refresh_btn.setEnabled(True)
        self.refresh_btn.setText("Refresh")
        QMessageBox.warning(self, "Market Data Error", f"Failed to load market data:\n{error}")

    def _populate_table(self, table: QTableWidget, items: list, formatter) -> None:
        """Populate table with formatted rows."""
        table.setRowCount(0)
        for item in items:
            row = table.rowCount()
            table.insertRow(row)
            formatter(table, row, item)

    def _format_index_row(self, table: QTableWidget, row: int, index) -> None:
        """Format market index row."""
        table.setItem(row, 0, QTableWidgetItem(index.name))
        table.setItem(row, 1, QTableWidgetItem(f"{index.value:,.2f}"))
        change = index.change
        change_pct = index.change_percent
        change_item = QTableWidgetItem(f"{change:+.2f}")
        pct_item = QTableWidgetItem(f"{change_pct:+.2f}%")
        if change >= 0:
            change_item.setForeground(Qt.GlobalColor.green)
            pct_item.setForeground(Qt.GlobalColor.green)
        else:
            change_item.setForeground(Qt.GlobalColor.red)
            pct_item.setForeground(Qt.GlobalColor.red)
        table.setItem(row, 2, change_item)
        table.setItem(row, 3, pct_item)

    def _format_mover_row(self, table: QTableWidget, row: int, mover) -> None:
        """Format market mover row."""
        table.setItem(row, 0, QTableWidgetItem(getattr(mover, "ticker", getattr(mover, "symbol", ""))))
        table.setItem(row, 1, QTableWidgetItem(getattr(mover, "company_name", getattr(mover, "name", getattr(mover, "ticker", "")))))
        table.setItem(row, 2, QTableWidgetItem(f"{mover.price:,.2f}"))
        change_pct = mover.change_percent
        pct_item = QTableWidgetItem(f"{change_pct:+.2f}%")
        if change_pct >= 0:
            pct_item.setForeground(Qt.GlobalColor.green)
        else:
            pct_item.setForeground(Qt.GlobalColor.red)
        table.setItem(row, 3, pct_item)

    def _format_commodity_row(self, table: QTableWidget, row: int, commodity) -> None:
        """Format commodity row."""
        table.setItem(row, 0, QTableWidgetItem(commodity.name))
        table.setItem(row, 1, QTableWidgetItem(f"{commodity.price:,.2f}"))
        change_pct = commodity.change_percent
        change = getattr(commodity, "change", commodity.price * (change_pct / 100.0))
        change_item = QTableWidgetItem(f"{change:+.2f}")
        pct_item = QTableWidgetItem(f"{change_pct:+.2f}%")
        if change_pct >= 0:
            change_item.setForeground(Qt.GlobalColor.green)
            pct_item.setForeground(Qt.GlobalColor.green)
        else:
            change_item.setForeground(Qt.GlobalColor.red)
            pct_item.setForeground(Qt.GlobalColor.red)
        table.setItem(row, 2, change_item)
        table.setItem(row, 3, pct_item)

    def _format_currency_row(self, table: QTableWidget, row: int, currency) -> None:
        """Format currency row."""
        rate_val = getattr(currency, "value", getattr(currency, "rate", 0.0))
        table.setItem(row, 0, QTableWidgetItem(currency.pair))
        table.setItem(row, 1, QTableWidgetItem(f"{rate_val:.4f}"))
        change_pct = currency.change_percent
        change = getattr(currency, "change", rate_val * (change_pct / 100.0))
        change_item = QTableWidgetItem(f"{change:+.4f}")
        pct_item = QTableWidgetItem(f"{change_pct:+.2f}%")
        if change_pct >= 0:
            change_item.setForeground(Qt.GlobalColor.green)
            pct_item.setForeground(Qt.GlobalColor.green)
        else:
            change_item.setForeground(Qt.GlobalColor.red)
            pct_item.setForeground(Qt.GlobalColor.red)
        table.setItem(row, 2, change_item)
        table.setItem(row, 3, pct_item)

    def _load_watchlist(self) -> None:
        """Load watchlist in background."""
        worker = ServiceWorker(self.service.get_watchlist)
        worker.signals.finished.connect(self._on_watchlist_loaded)
        worker.signals.error.connect(self._on_watchlist_error)
        self.thread_pool.start(worker)

    def _on_watchlist_loaded(self, entries: list) -> None:
        """Handle loaded watchlist."""
        self.watchlist_table.setRowCount(0)
        self.watchlist_empty.setVisible(len(entries) == 0)

        for entry in entries:
            row = self.watchlist_table.rowCount()
            self.watchlist_table.insertRow(row)

            self.watchlist_table.setItem(row, 0, QTableWidgetItem(entry.ticker))
            self.watchlist_table.setItem(row, 1, QTableWidgetItem(entry.name))
            self.watchlist_table.setItem(row, 2, QTableWidgetItem(entry.exchange))

            # Fetch current price for watchlist item
            self._fetch_watchlist_price(row, entry)

    def _fetch_watchlist_price(self, row: int, entry) -> None:
        """Fetch current price for a watchlist entry."""
        from core.app_service import StockSenseService
        # We'll use the service to get stock overview
        worker = ServiceWorker(self.service.get_stock_overview, entry.ticker)
        worker.signals.finished.connect(lambda stock, r=row: self._on_watchlist_price_loaded(r, stock))
        worker.signals.error.connect(lambda e, r=row: self._on_watchlist_price_error(r, e))
        self.thread_pool.start(worker)

    def _on_watchlist_price_loaded(self, row: int, stock) -> None:
        """Handle loaded watchlist price."""
        if row >= self.watchlist_table.rowCount():
            return
        self.watchlist_table.setItem(row, 3, QTableWidgetItem(f"{stock.current_price:,.2f}"))
        change = stock.change
        change_pct = stock.change_percent
        change_item = QTableWidgetItem(f"{change:+.2f}")
        pct_item = QTableWidgetItem(f"{change_pct:+.2f}%")
        if change >= 0:
            change_item.setForeground(Qt.GlobalColor.green)
            pct_item.setForeground(Qt.GlobalColor.green)
        else:
            change_item.setForeground(Qt.GlobalColor.red)
            pct_item.setForeground(Qt.GlobalColor.red)
        self.watchlist_table.setItem(row, 4, change_item)
        self.watchlist_table.setItem(row, 5, pct_item)

        # Remove button
        remove_btn = QPushButton("Remove")
        remove_btn.setProperty("danger", True)
        remove_btn.clicked.connect(lambda _, r=row, t=stock.ticker: self._remove_from_watchlist(r, t))
        self.watchlist_table.setCellWidget(row, 6, remove_btn)

    def _on_watchlist_price_error(self, row: int, error: str) -> None:
        """Handle watchlist price error."""
        if row >= self.watchlist_table.rowCount():
            return
        self.watchlist_table.setItem(row, 3, QTableWidgetItem("N/A"))
        self.watchlist_table.setItem(row, 4, QTableWidgetItem("—"))
        self.watchlist_table.setItem(row, 5, QTableWidgetItem("—"))

        remove_btn = QPushButton("Remove")
        remove_btn.setProperty("danger", True)
        remove_btn.clicked.connect(lambda _, r=row: self._remove_from_watchlist(r, ""))
        self.watchlist_table.setCellWidget(row, 6, remove_btn)

    def _remove_from_watchlist(self, row: int, ticker: str) -> None:
        """Remove item from watchlist."""
        from core.watchlist import WatchlistEntry, remove_from_watchlist
        # We need the full entry - use the row data
        name = self.watchlist_table.item(row, 1).text() if self.watchlist_table.item(row, 1) else ""
        exchange = self.watchlist_table.item(row, 2).text() if self.watchlist_table.item(row, 2) else ""
        entry = WatchlistEntry(name=name, ticker=ticker, exchange=exchange)
        remove_from_watchlist(entry)
        self.watchlist_table.removeRow(row)
        if self.watchlist_table.rowCount() == 0:
            self.watchlist_empty.show()

    def _on_watchlist_error(self, error: str) -> None:
        """Handle watchlist load error."""
        self.watchlist_empty.setText(f"Failed to load watchlist: {error}")
        self.watchlist_empty.show()