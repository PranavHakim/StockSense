"""Portfolio View - Portfolio summary, holdings, transactions."""

from __future__ import annotations

from decimal import Decimal
from datetime import date
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QHeaderView,
    QGroupBox,
    QMessageBox,
    QDialog,
    QFormLayout,
    QLineEdit,
    QComboBox,
    QSpinBox,
    QDoubleSpinBox,
    QDateEdit,
    QDialogButtonBox,
    QFrame,
    QAbstractItemView,
)

from core.app_service import StockSenseService
from core.portfolio import TransactionType
from gui.workers import ServiceWorker


class PortfolioView(QWidget):
    """Portfolio management view."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._portfolio = None
        self._setup_ui()
        self._load_portfolio()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Portfolio")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.refresh_prices_btn = QPushButton("Refresh Prices")
        self.refresh_prices_btn.clicked.connect(self._refresh_prices)
        header_layout.addWidget(self.refresh_prices_btn)

        self.add_txn_btn = QPushButton("Add Transaction")
        self.add_txn_btn.setProperty("primary", True)
        self.add_txn_btn.clicked.connect(self._show_add_transaction_dialog)
        header_layout.addWidget(self.add_txn_btn)

        layout.addLayout(header_layout)

        # Summary cards
        self.summary_group = QGroupBox("Portfolio Summary")
        summary_layout = QHBoxLayout(self.summary_group)
        summary_layout.setSpacing(16)

        self.summary_cards = {}
        for key, label_text, color in [
            ("invested", "Total Invested", "#00E5FF"),
            ("current_value", "Current Value", "#00BFAE"),
            ("unrealized_pnl", "Unrealized P&L", "#FF8A00"),
            ("realized_pnl", "Realized P&L", "#94A3B8"),
        ]:
            card = QFrame()
            card.setProperty("card", True)
            card.setMinimumWidth(180)
            card_vbox = QVBoxLayout(card)
            card_vbox.setContentsMargins(16, 12, 16, 12)
            card_vbox.setSpacing(4)

            label = QLabel(label_text)
            label.setProperty("muted", True)
            label.setStyleSheet("font-size: 12px;")
            card_vbox.addWidget(label)

            value = QLabel("—")
            value.setStyleSheet(f"font-size: 20px; font-weight: 700; color: {color};")
            card_vbox.addWidget(value)
            self.summary_cards[key] = value

            summary_layout.addWidget(card)

        layout.addWidget(self.summary_group)

        # Holdings table
        holdings_group = QGroupBox("Holdings")
        holdings_layout = QVBoxLayout(holdings_group)

        self.holdings_table = self._create_table([
            "Symbol", "Name", "Qty", "Avg Price", "Current Price",
            "Invested", "Current Value", "Unrealized P&L", "Unrealized %"
        ])
        self.holdings_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        holdings_layout.addWidget(self.holdings_table)

        layout.addWidget(holdings_group, 1)

        # Backup/Restore buttons
        backup_layout = QHBoxLayout()
        backup_layout.addStretch()

        self.backup_btn = QPushButton("Backup Portfolio")
        self.backup_btn.clicked.connect(self._backup_portfolio)
        backup_layout.addWidget(self.backup_btn)

        self.restore_btn = QPushButton("Restore Portfolio")
        self.restore_btn.clicked.connect(self._restore_portfolio)
        backup_layout.addWidget(self.restore_btn)

        layout.addLayout(backup_layout)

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

    def _load_portfolio(self) -> None:
        """Load portfolio in background."""
        worker = ServiceWorker(self.service.get_portfolio)
        worker.signals.finished.connect(self._on_portfolio_loaded)
        worker.signals.error.connect(self._on_portfolio_error)
        self.thread_pool.start(worker)

    def _on_portfolio_loaded(self, portfolio) -> None:
        """Handle loaded portfolio."""
        self._portfolio = portfolio

        if portfolio is None:
            self._show_empty_state()
            return

        # Update summary cards
        self.summary_cards["invested"].setText(f"₹{portfolio.total_invested:,.2f}")
        self.summary_cards["current_value"].setText(f"₹{portfolio.total_current_value:,.2f}")

        unrealized = portfolio.total_unrealized_pnl
        unrealized_pct = portfolio.total_unrealized_pnl_pct
        if unrealized >= 0:
            self.summary_cards["unrealized_pnl"].setText(f"▲ ₹{unrealized:,.2f} ({unrealized_pct:+.2f}%)")
            self.summary_cards["unrealized_pnl"].setStyleSheet("font-size: 20px; font-weight: 700; color: #00BFAE;")
        else:
            self.summary_cards["unrealized_pnl"].setText(f"▼ ₹{unrealized:,.2f} ({unrealized_pct:+.2f}%)")
            self.summary_cards["unrealized_pnl"].setStyleSheet("font-size: 20px; font-weight: 700; color: #EF4444;")

        self.summary_cards["realized_pnl"].setText(f"₹{portfolio.total_realized_pnl:,.2f}")

        # Populate holdings
        self.holdings_table.setRowCount(0)
        for holding in portfolio.active_holdings:
            row = self.holdings_table.rowCount()
            self.holdings_table.insertRow(row)

            self.holdings_table.setItem(row, 0, QTableWidgetItem(holding.ticker))
            self.holdings_table.setItem(row, 1, QTableWidgetItem(holding.company_name))
            self.holdings_table.setItem(row, 2, QTableWidgetItem(f"{holding.quantity:,.0f}"))
            self.holdings_table.setItem(row, 3, QTableWidgetItem(f"₹{holding.avg_price:,.2f}"))
            self.holdings_table.setItem(row, 4, QTableWidgetItem(f"₹{holding.current_price:,.2f}" if holding.current_price else "—"))

            invested = holding.quantity * holding.avg_price
            self.holdings_table.setItem(row, 5, QTableWidgetItem(f"₹{invested:,.2f}"))

            current_val = holding.quantity * (holding.current_price or 0)
            self.holdings_table.setItem(row, 6, QTableWidgetItem(f"₹{current_val:,.2f}" if holding.current_price else "—"))

            if holding.current_price:
                unrealized_pnl = current_val - invested
                unrealized_pct = (unrealized_pnl / invested * 100) if invested else 0
                pnl_item = QTableWidgetItem(f"₹{unrealized_pnl:+,.2f}")
                pct_item = QTableWidgetItem(f"{unrealized_pct:+.2f}%")
                if unrealized_pnl >= 0:
                    pnl_item.setForeground(Qt.GlobalColor.green)
                    pct_item.setForeground(Qt.GlobalColor.green)
                else:
                    pnl_item.setForeground(Qt.GlobalColor.red)
                    pct_item.setForeground(Qt.GlobalColor.red)
                self.holdings_table.setItem(row, 7, pnl_item)
                self.holdings_table.setItem(row, 8, pct_item)
            else:
                self.holdings_table.setItem(row, 7, QTableWidgetItem("—"))
                self.holdings_table.setItem(row, 8, QTableWidgetItem("—"))

    def _show_empty_state(self) -> None:
        """Show empty portfolio state."""
        for key in self.summary_cards:
            self.summary_cards[key].setText("—")
        self.holdings_table.setRowCount(0)

    def _on_portfolio_error(self, error: str) -> None:
        """Handle portfolio load error."""
        QMessageBox.warning(self, "Error", f"Failed to load portfolio:\n{error}")

    def _refresh_prices(self) -> None:
        """Refresh portfolio prices."""
        self.refresh_prices_btn.setEnabled(False)
        self.refresh_prices_btn.setText("Updating...")

        worker = ServiceWorker(self.service.refresh_portfolio_prices)
        worker.signals.finished.connect(self._on_prices_refreshed)
        worker.signals.error.connect(self._on_prices_refresh_error)
        self.thread_pool.start(worker)

    def _on_prices_refreshed(self, result: tuple) -> None:
        """Handle prices refreshed."""
        updated, failed = result
        self.refresh_prices_btn.setEnabled(True)
        self.refresh_prices_btn.setText("Refresh Prices")

        if updated > 0:
            QMessageBox.information(self, "Prices Updated", f"Updated {updated} holding(s)." + (f" {failed} failed." if failed else ""))
            self._load_portfolio()  # Reload to show new prices
        else:
            QMessageBox.warning(self, "Update Failed", "No prices could be updated." + (f" {failed} failed." if failed else ""))

    def _on_prices_refresh_error(self, error: str) -> None:
        """Handle price refresh error."""
        self.refresh_prices_btn.setEnabled(True)
        self.refresh_prices_btn.setText("Refresh Prices")
        QMessageBox.warning(self, "Error", f"Failed to refresh prices:\n{error}")

    def _show_add_transaction_dialog(self) -> None:
        """Show add transaction dialog."""
        dialog = TransactionDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            self._record_transaction(data)

    def _record_transaction(self, data: dict) -> None:
        """Record transaction in background."""
        self.add_txn_btn.setEnabled(False)
        self.add_txn_btn.setText("Recording...")

        worker = ServiceWorker(
            self.service.record_transaction,
            data["ticker"],
            data["exchange"],
            data["company_name"],
            Decimal(str(data["quantity"])),
            Decimal(str(data["price_per_share"])),
            Decimal(str(data["fees"])),
            Decimal(str(data["taxes"])),
            data["date"],
            data["notes"],
            data["transaction_type"],
        )
        worker.signals.finished.connect(self._on_transaction_recorded)
        worker.signals.error.connect(self._on_transaction_error)
        self.thread_pool.start(worker)

    def _on_transaction_recorded(self, portfolio) -> None:
        """Handle transaction recorded."""
        self.add_txn_btn.setEnabled(True)
        self.add_txn_btn.setText("Add Transaction")
        QMessageBox.information(self, "Success", "Transaction recorded successfully.")
        self._load_portfolio()

    def _on_transaction_error(self, error: str) -> None:
        """Handle transaction error."""
        self.add_txn_btn.setEnabled(True)
        self.add_txn_btn.setText("Add Transaction")
        QMessageBox.warning(self, "Error", f"Failed to record transaction:\n{error}")

    def _backup_portfolio(self) -> None:
        """Create portfolio backup."""
        worker = ServiceWorker(self.service.backup_portfolio)
        worker.signals.finished.connect(self._on_backup_created)
        worker.signals.error.connect(self._on_backup_error)
        self.thread_pool.start(worker)

    def _on_backup_created(self, backup_path) -> None:
        """Handle backup created."""
        QMessageBox.information(self, "Backup Created", f"Portfolio backed up to:\n{backup_path}")

    def _on_backup_error(self, error: str) -> None:
        """Handle backup error."""
        QMessageBox.warning(self, "Error", f"Failed to create backup:\n{error}")

    def _restore_portfolio(self) -> None:
        """Restore portfolio from backup."""
        from core.portfolio_storage import list_backups
        backups = list_backups()

        if not backups:
            QMessageBox.information(self, "No Backups", "No backup files found.")
            return

        # Show backup selection dialog
        from PySide6.QtWidgets import QListWidget, QListWidgetItem, QVBoxLayout, QDialog

        dialog = QDialog(self)
        dialog.setWindowTitle("Select Backup to Restore")
        dialog.resize(500, 400)
        layout = QVBoxLayout(dialog)

        list_widget = QListWidget()
        for backup in backups:
            item = QListWidgetItem(f"{backup.name} ({backup.stat().st_size} bytes)")
            item.setData(Qt.ItemDataRole.UserRole, backup)
            list_widget.addItem(item)

        layout.addWidget(list_widget)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        layout.addWidget(buttons)

        if dialog.exec() == QDialog.DialogCode.Accepted:
            selected = list_widget.currentItem()
            if selected:
                backup_path = selected.data(Qt.ItemDataRole.UserRole)
                self._perform_restore(backup_path)

    def _perform_restore(self, backup_path) -> None:
        """Perform portfolio restore."""
        worker = ServiceWorker(self.service.restore_portfolio, backup_path)
        worker.signals.finished.connect(self._on_portfolio_restored)
        worker.signals.error.connect(self._on_restore_error)
        self.thread_pool.start(worker)

    def _on_portfolio_restored(self, portfolio) -> None:
        """Handle portfolio restored."""
        QMessageBox.information(self, "Success", "Portfolio restored successfully.")
        self._load_portfolio()

    def _on_restore_error(self, error: str) -> None:
        """Handle restore error."""
        QMessageBox.warning(self, "Error", f"Failed to restore portfolio:\n{error}")


class TransactionDialog(QDialog):
    """Dialog for adding a new transaction."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Transaction")
        self.setModal(True)
        self.resize(400, 500)
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.ticker_input = QLineEdit()
        self.ticker_input.setPlaceholderText("e.g., RELIANCE.NS")
        form.addRow("Ticker *", self.ticker_input)

        self.exchange_combo = QComboBox()
        self.exchange_combo.addItems(["NSE", "BSE"])
        form.addRow("Exchange *", self.exchange_combo)

        self.name_input = QLineEdit()
        self.name_input.setPlaceholderText("e.g., Reliance Industries Ltd")
        form.addRow("Company Name *", self.name_input)

        self.type_combo = QComboBox()
        self.type_combo.addItems(["BUY", "SELL"])
        form.addRow("Type *", self.type_combo)

        self.qty_spin = QDoubleSpinBox()
        self.qty_spin.setRange(0.0001, 1000000)
        self.qty_spin.setDecimals(4)
        self.qty_spin.setSingleStep(1)
        form.addRow("Quantity *", self.qty_spin)

        self.price_spin = QDoubleSpinBox()
        self.price_spin.setRange(0.01, 1000000)
        self.price_spin.setDecimals(2)
        self.price_spin.setSingleStep(1)
        self.price_spin.setPrefix("₹ ")
        form.addRow("Price/Share *", self.price_spin)

        self.fees_spin = QDoubleSpinBox()
        self.fees_spin.setRange(0, 100000)
        self.fees_spin.setDecimals(2)
        self.fees_spin.setSingleStep(1)
        self.fees_spin.setPrefix("₹ ")
        form.addRow("Fees", self.fees_spin)

        self.taxes_spin = QDoubleSpinBox()
        self.taxes_spin.setRange(0, 100000)
        self.taxes_spin.setDecimals(2)
        self.taxes_spin.setSingleStep(1)
        self.taxes_spin.setPrefix("₹ ")
        form.addRow("Taxes", self.taxes_spin)

        self.date_edit = QDateEdit()
        self.date_edit.setDate(date.today())
        self.date_edit.setCalendarPopup(True)
        form.addRow("Date *", self.date_edit)

        self.notes_input = QLineEdit()
        self.notes_input.setPlaceholderText("Optional notes")
        form.addRow("Notes", self.notes_input)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_data(self) -> dict:
        """Get form data."""
        return {
            "ticker": self.ticker_input.text().strip().upper(),
            "exchange": self.exchange_combo.currentText(),
            "company_name": self.name_input.text().strip(),
            "quantity": self.qty_spin.value(),
            "price_per_share": self.price_spin.value(),
            "fees": self.fees_spin.value(),
            "taxes": self.taxes_spin.value(),
            "date": self.date_edit.date().toPython(),
            "notes": self.notes_input.text().strip(),
            "transaction_type": TransactionType(self.type_combo.currentText()),
        }