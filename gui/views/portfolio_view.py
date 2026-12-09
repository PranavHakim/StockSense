"""Portfolio View - Portfolio summary, holdings, transactions."""

from __future__ import annotations

from decimal import Decimal
from datetime import date
from typing import Any

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QTabWidget,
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
from core.alerts import (
    Alert,
    AlertType,
    AlertCondition,
    AlertStatus,
)
from gui.workers import ServiceWorker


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


class AlertDialog(QDialog):
    """Dialog for adding a new alert."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Add Price Alert")
        self.setModal(True)
        self.resize(400, 350)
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

        self.target_price_spin = QDoubleSpinBox()
        self.target_price_spin.setRange(0.01, 1000000)
        self.target_price_spin.setDecimals(2)
        self.target_price_spin.setSingleStep(1)
        self.target_price_spin.setPrefix("₹ ")
        form.addRow("Target Price *", self.target_price_spin)

        self.condition_combo = QComboBox()
        self.condition_combo.addItems(["Above", "Below"])
        form.addRow("Condition *", self.condition_combo)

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
            "target_price": self.target_price_spin.value(),
            "condition": AlertCondition(self.condition_combo.currentText().upper()),
        }



class PortfolioView(QWidget):
    """Portfolio management view."""

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._portfolio = None
        self._setup_ui()
        self._alerts = []
        self._load_portfolio()
        self._load_alerts()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Tab widget
        self.tabs = QTabWidget()
        layout.addWidget(self.tabs, 1)

        # Portfolio tab
        portfolio_tab = QWidget()
        self._setup_portfolio_tab(portfolio_tab)
        self.tabs.addTab(portfolio_tab, "Portfolio")

        # Alerts tab
        alerts_tab = QWidget()
        self._setup_alerts_tab(alerts_tab)
        self.tabs.addTab(alerts_tab, "Alerts")

        # Risk Analytics tab
        risk_tab = QWidget()
        self._setup_risk_tab(risk_tab)
        self.tabs.addTab(risk_tab, "Risk Analytics")

    def _setup_portfolio_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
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



    """Portfolio management view."""

    # ============================================================
    # Alerts Tab
    # ============================================================
    def _setup_alerts_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Price Alerts")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.add_alert_btn = QPushButton("Add Alert")
        self.add_alert_btn.setProperty("primary", True)
        self.add_alert_btn.clicked.connect(self._show_add_alert_dialog)
        header_layout.addWidget(self.add_alert_btn)

        self.check_alerts_btn = QPushButton("Check Now")
        self.check_alerts_btn.clicked.connect(self._check_alerts)
        header_layout.addWidget(self.check_alerts_btn)

        layout.addLayout(header_layout)

        # Alerts table
        self.alerts_table = self._create_table([
            "Ticker", "Name", "Type", "Condition", "Target", "Status", "Created"
        ])
        self.alerts_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.alerts_table, 1)

        # Remove button
        remove_layout = QHBoxLayout()
        remove_layout.addStretch()

        self.remove_alert_btn = QPushButton("Remove Selected")
        self.remove_alert_btn.clicked.connect(self._remove_selected_alert)
        remove_layout.addWidget(self.remove_alert_btn)

        layout.addLayout(remove_layout)

    def _load_alerts(self) -> None:
        """Load alerts in background."""
        worker = ServiceWorker(self.service.get_alerts)
        worker.signals.finished.connect(self._on_alerts_loaded)
        worker.signals.error.connect(self._on_alerts_error)
        self.thread_pool.start(worker)

    def _on_alerts_loaded(self, alerts) -> None:
        """Handle loaded alerts."""
        self._alerts = alerts
        self.alerts_table.setRowCount(0)
        for alert in alerts:
            row = self.alerts_table.rowCount()
            self.alerts_table.insertRow(row)

            target = f"₹{alert.target_price:.2f}" if alert.target_price else f"{alert.threshold_pct:.2f}% ({alert.period})"
            status_text = alert.status.value

            self.alerts_table.setItem(row, 0, QTableWidgetItem(alert.ticker))
            self.alerts_table.setItem(row, 1, QTableWidgetItem(alert.company_name))
            self.alerts_table.setItem(row, 2, QTableWidgetItem(alert.alert_type.value))
            self.alerts_table.setItem(row, 3, QTableWidgetItem(alert.condition.value))
            self.alerts_table.setItem(row, 4, QTableWidgetItem(target))
            self.alerts_table.setItem(row, 5, QTableWidgetItem(status_text))
            self.alerts_table.setItem(row, 6, QTableWidgetItem(alert.created_at.strftime("%Y-%m-%d %H:%M")))

            # Color code status
            status_item = self.alerts_table.item(row, 5)
            if alert.status.value == "active":
                status_item.setForeground(Qt.GlobalColor.green)
            elif alert.status.value == "triggered":
                status_item.setForeground(Qt.GlobalColor.red)
            elif alert.status.value == "acknowledged":
                status_item.setForeground(Qt.GlobalColor.yellow)
            else:
                status_item.setForeground(Qt.GlobalColor.gray)

    def _on_alerts_error(self, error: str) -> None:
        """Handle alerts load error."""
        QMessageBox.warning(self, "Error", f"Failed to load alerts:\n{error}")

    def _show_add_alert_dialog(self) -> None:
        """Show add alert dialog."""
        dialog = AlertDialog(self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            data = dialog.get_data()
            self._create_alert(data)

    def _create_alert(self, data: dict) -> None:
        """Create alert in background."""
        self.add_alert_btn.setEnabled(False)
        self.add_alert_btn.setText("Adding...")

        alert = Alert.create_price_alert(
            ticker=data["ticker"],
            exchange=data["exchange"],
            company_name=data["company_name"],
            target_price=data["target_price"],
            condition=data["condition"],
        )

        worker = ServiceWorker(self.service.add_alert, alert)
        worker.signals.finished.connect(self._on_alert_created)
        worker.signals.error.connect(self._on_alert_error)
        self.thread_pool.start(worker)

    def _on_alert_created(self, alert) -> None:
        """Handle alert created."""
        self.add_alert_btn.setEnabled(True)
        self.add_alert_btn.setText("Add Alert")
        QMessageBox.information(self, "Success", f"Alert created: {alert.ticker} {alert.condition.value} ₹{alert.target_price:.2f}")
        self._load_alerts()

    def _on_alert_error(self, error: str) -> None:
        """Handle alert creation error."""
        self.add_alert_btn.setEnabled(True)
        self.add_alert_btn.setText("Add Alert")
        QMessageBox.warning(self, "Error", f"Failed to create alert:\n{error}")

    def _remove_selected_alert(self) -> None:
        """Remove selected alert."""
        selected = self.alerts_table.currentRow()
        if selected < 0:
            QMessageBox.information(self, "No Selection", "Please select an alert to remove.")
            return

        alert = self._alerts[selected]
        confirm = QMessageBox.question(
            self,
            "Confirm Remove",
            f"Remove alert for {alert.ticker} ({alert.condition.value} ₹{alert.target_price:.2f})?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        worker = ServiceWorker(self.service.remove_alert, alert)
        worker.signals.finished.connect(self._on_alert_removed)
        worker.signals.error.connect(self._on_alert_remove_error)
        self.thread_pool.start(worker)

    def _on_alert_removed(self, success: bool) -> None:
        """Handle alert removed."""
        if success:
            QMessageBox.information(self, "Success", "Alert removed successfully.")
            self._load_alerts()
        else:
            QMessageBox.warning(self, "Error", "Alert not found.")

    def _on_alert_remove_error(self, error: str) -> None:
        """Handle alert removal error."""
        QMessageBox.warning(self, "Error", f"Failed to remove alert:\n{error}")

    def _check_alerts(self) -> None:
        """Check all alerts."""
        self.check_alerts_btn.setEnabled(False)
        self.check_alerts_btn.setText("Checking...")

        worker = ServiceWorker(self.service.check_alerts)
        worker.signals.finished.connect(self._on_alerts_checked)
        worker.signals.error.connect(self._on_alerts_check_error)
        self.thread_pool.start(worker)

    def _on_alerts_checked(self, triggered) -> None:
        """Handle alerts checked."""
        self.check_alerts_btn.setEnabled(True)
        self.check_alerts_btn.setText("Check Now")

        if triggered:
            msg = f"{len(triggered)} alert(s) triggered:\n\n"
            for alert in triggered:
                msg += f"• {alert.ticker}: {alert.condition.value} ₹{alert.target_price:.2f}\n"
            QMessageBox.warning(self, "Alerts Triggered", msg)
        else:
            QMessageBox.information(self, "No Alerts Triggered", "No alerts were triggered at this time.")
        self._load_alerts()

    def _on_alerts_check_error(self, error: str) -> None:
        """Handle alerts check error."""
        self.check_alerts_btn.setEnabled(True)
        self.check_alerts_btn.setText("Check Now")
        QMessageBox.warning(self, "Error", f"Failed to check alerts:\n{error}")

    # ============================================================
    # Risk Analytics Tab
    # ============================================================
    def _setup_risk_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Portfolio Risk Analytics")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.refresh_risk_btn = QPushButton("Refresh Risk Analysis")
        self.refresh_risk_btn.setProperty("primary", True)
        self.refresh_risk_btn.clicked.connect(self._load_risk_analysis)
        header_layout.addWidget(self.refresh_risk_btn)

        layout.addLayout(header_layout)

        # Summary cards
        self.risk_summary_group = QGroupBox("Risk Summary")
        risk_summary_layout = QHBoxLayout(self.risk_summary_group)
        risk_summary_layout.setSpacing(16)

        self.risk_summary_cards = {}
        for key, label_text, color in [
            ("var_95", "VaR (95%)", "#EF4444"),
            ("volatility", "Volatility", "#F97316"),
            ("beta", "Portfolio Beta", "#3B82F6"),
            ("sharpe", "Sharpe Ratio", "#00BFAE"),
            ("max_dd", "Max Drawdown", "#EF4444"),
        ]:
            card = QFrame()
            card.setProperty("card", True)
            card.setMinimumWidth(150)
            card_vbox = QVBoxLayout(card)
            card_vbox.setContentsMargins(16, 12, 16, 12)
            card_vbox.setSpacing(4)

            label = QLabel(label_text)
            label.setProperty("muted", True)
            label.setStyleSheet("font-size: 11px;")
            card_vbox.addWidget(label)

            value = QLabel("—")
            value.setStyleSheet(f"font-size: 18px; font-weight: 700; color: {color};")
            card_vbox.addWidget(value)
            self.risk_summary_cards[key] = value

            risk_summary_layout.addWidget(card)

        layout.addWidget(self.risk_summary_group)

        # Tabs for detailed views
        self.risk_detail_tabs = QTabWidget()
        layout.addWidget(self.risk_detail_tabs, 1)

        # Correlation Matrix tab
        corr_tab = QWidget()
        self._setup_correlation_tab(corr_tab)
        self.risk_detail_tabs.addTab(corr_tab, "Correlation Matrix")

        # Sector Exposure tab
        sector_tab = QWidget()
        self._setup_sector_exposure_tab(sector_tab)
        self.risk_detail_tabs.addTab(sector_tab, "Sector Exposure")

        # Holding Risk tab
        holding_tab = QWidget()
        self._setup_holding_risk_tab(holding_tab)
        self.risk_detail_tabs.addTab(holding_tab, "Holding Risk")

    def _load_risk_analysis(self) -> None:
        """Load portfolio risk analysis in background."""
        self.refresh_risk_btn.setEnabled(False)
        self.refresh_risk_btn.setText("Analyzing...")

        worker = ServiceWorker(self.service.get_portfolio_risk)
        worker.signals.finished.connect(self._on_risk_loaded)
        worker.signals.error.connect(self._on_risk_error)
        self.thread_pool.start(worker)

    def _on_risk_loaded(self, risk) -> None:
        """Handle loaded risk analysis."""
        self.refresh_risk_btn.setEnabled(True)
        self.refresh_risk_btn.setText("Refresh Risk Analysis")

        # Update summary cards
        self.risk_summary_cards["var_95"].setText(f"{risk.var_result.var_percentage:.2f}% (₹{risk.var_result.var_absolute:,.0f})")
        self.risk_summary_cards["volatility"].setText(f"{risk.portfolio_volatility:.2f}%")
        
        if risk.portfolio_beta:
            self.risk_summary_cards["beta"].setText(f"{risk.portfolio_beta:.2f}")
        else:
            self.risk_summary_cards["beta"].setText("N/A")
        
        if risk.sharpe_ratio:
            self.risk_summary_cards["sharpe"].setText(f"{risk.sharpe_ratio:.2f}")
        else:
            self.risk_summary_cards["sharpe"].setText("N/A")
        
        if risk.max_drawdown:
            self.risk_summary_cards["max_dd"].setText(f"{risk.max_drawdown:.2f}%")
        else:
            self.risk_summary_cards["max_dd"].setText("N/A")

        # Update correlation matrix
        self._update_correlation_table(risk.correlation_matrix)
        # Update sector exposure
        self._update_sector_exposure_table(risk.sector_exposure)
        # Update holding risk
        self._update_holding_risk_table(risk.holdings_risk)

    def _on_risk_error(self, error: str) -> None:
        """Handle risk analysis error."""
        self.refresh_risk_btn.setEnabled(True)
        self.refresh_risk_btn.setText("Refresh Risk Analysis")
        QMessageBox.warning(self, "Error", f"Failed to load risk analysis:\n{error}")

    def _setup_correlation_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 8, 0, 0)

        self.correlation_table = self._create_table([])
        layout.addWidget(self.correlation_table, 1)

        # Highly correlated pairs
        pairs_group = QGroupBox("Highly Correlated Pairs (>0.7)")
        pairs_layout = QVBoxLayout(pairs_group)
        self.correlated_pairs_label = QLabel("None found")
        self.correlated_pairs_label.setProperty("muted", True)
        pairs_layout.addWidget(self.correlated_pairs_label)
        layout.addWidget(pairs_group)

    def _update_correlation_table(self, corr_matrix) -> None:
        """Update correlation matrix table."""
        tickers = corr_matrix.tickers
        if not tickers:
            self.correlation_table.setColumnCount(0)
            self.correlation_table.setRowCount(0)
            self.correlated_pairs_label.setText("No holdings for correlation analysis")
            return

        self.correlation_table.setColumnCount(len(tickers) + 1)
        self.correlation_table.setHorizontalHeaderLabels([""] + tickers)
        self.correlation_table.setRowCount(len(tickers))

        for i, ticker in enumerate(tickers):
            self.correlation_table.setItem(i, 0, QTableWidgetItem(ticker))
            for j in range(len(tickers)):
                val = corr_matrix.matrix[i][j]
                item = QTableWidgetItem(f"{val:.2f}")
                if val > 0.5:
                    item.setForeground(Qt.GlobalColor.green)
                elif val < -0.5:
                    item.setForeground(Qt.GlobalColor.red)
                self.correlation_table.setItem(i, j + 1, item)

        # Highly correlated pairs
        pairs = corr_matrix.get_highly_correlated_pairs(0.7)
        if pairs:
            pairs_text = "\n".join([f"{t1} - {t2}: {corr:.2f}" for t1, t2, corr in pairs])
            self.correlated_pairs_label.setText(pairs_text)
        else:
            self.correlated_pairs_label.setText("None found (threshold > 0.7)")

    def _setup_sector_exposure_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 8, 0, 0)

        self.sector_table = self._create_table(["Sector", "Allocation", "Value"])
        self.sector_table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.sector_table, 1)

        # Concentration info
        conc_group = QGroupBox("Concentration Risk")
        conc_layout = QHBoxLayout(conc_group)
        self.hhi_label = QLabel("HHI: —")
        self.top_sector_label = QLabel("Top Sector: —")
        conc_layout.addWidget(self.hhi_label)
        conc_layout.addStretch()
        conc_layout.addWidget(self.top_sector_label)
        layout.addWidget(conc_group)

    def _update_sector_exposure_table(self, sector_exp) -> None:
        """Update sector exposure table."""
        if not sector_exp.sector_allocations:
            self.sector_table.setRowCount(0)
            self.hhi_label.setText("HHI: —")
            self.top_sector_label.setText("Top Sector: —")
            return

        sorted_sectors = sorted(sector_exp.sector_allocations.items(), key=lambda x: -x[1])
        self.sector_table.setRowCount(len(sorted_sectors))

        for row, (sector, pct) in enumerate(sorted_sectors):
            value = sector_exp.sector_values[sector]
            self.sector_table.setItem(row, 0, QTableWidgetItem(sector))
            self.sector_table.setItem(row, 1, QTableWidgetItem(f"{pct:.1f}%"))
            self.sector_table.setItem(row, 2, QTableWidgetItem(f"₹{value:,.2f}"))

        self.hhi_label.setText(f"HHI: {sector_exp.concentration_risk:.3f}")
        self.top_sector_label.setText(f"Top Sector: {sector_exp.top_sector} ({sector_exp.top_sector_pct:.1f}%)")

    def _setup_holding_risk_tab(self, tab: QWidget) -> None:
        layout = QVBoxLayout(tab)
        layout.setContentsMargins(0, 8, 0, 0)

        self.holding_risk_table = self._create_table([
            "Ticker", "Company", "Weight", "Beta", "Volatility",
            "Corr to Port", "VaR Contrib", "Max DD"
        ])
        self.holding_risk_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        layout.addWidget(self.holding_risk_table, 1)

        # Concentrated holdings
        conc_group = QGroupBox("Concentrated Holdings (>15%)")
        conc_layout = QVBoxLayout(conc_group)
        self.concentrated_label = QLabel("None")
        self.concentrated_label.setProperty("muted", True)
        conc_layout.addWidget(self.concentrated_label)
        layout.addWidget(conc_group)

    def _update_holding_risk_table(self, holdings_risk) -> None:
        """Update holding risk table."""
        if not holdings_risk:
            self.holding_risk_table.setRowCount(0)
            self.concentrated_label.setText("None")
            return

        # Sort by VaR contribution descending
        sorted_holdings = sorted(holdings_risk, key=lambda h: h.var_contribution, reverse=True)
        self.holding_risk_table.setRowCount(len(sorted_holdings))

        for row, hrisk in enumerate(sorted_holdings):
            self.holding_risk_table.setItem(row, 0, QTableWidgetItem(hrisk.ticker))
            self.holding_risk_table.setItem(row, 1, QTableWidgetItem(hrisk.company_name[:30]))
            self.holding_risk_table.setItem(row, 2, QTableWidgetItem(f"{hrisk.weight:.1%}"))
            self.holding_risk_table.setItem(row, 3, QTableWidgetItem(f"{hrisk.beta:.2f}" if hrisk.beta else "N/A"))
            self.holding_risk_table.setItem(row, 4, QTableWidgetItem(f"{hrisk.volatility:.1f}%"))
            self.holding_risk_table.setItem(row, 5, QTableWidgetItem(f"{hrisk.correlation_to_portfolio:.2f}"))
            self.holding_risk_table.setItem(row, 6, QTableWidgetItem(f"{hrisk.var_contribution:.2f}%"))
            self.holding_risk_table.setItem(row, 7, QTableWidgetItem(f"{hrisk.max_drawdown:.1f}%" if hrisk.max_drawdown else "N/A"))

        # Concentrated holdings
        concentrated = [h for h in holdings_risk if h.weight > 0.15]
        if concentrated:
            conc_text = ", ".join([f"{h.ticker} ({h.weight:.1%})" for h in concentrated])
            self.concentrated_label.setText(conc_text)
        else:
            self.concentrated_label.setText("None (>15%)")
