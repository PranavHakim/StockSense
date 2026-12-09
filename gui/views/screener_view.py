"""Screener View - Multi-stock screener with presets and custom filters."""

from __future__ import annotations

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
    QComboBox,
    QDoubleSpinBox,
    QSpinBox,
    QLineEdit,
    QFormLayout,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QSplitter,
    QAbstractItemView,
    QTabWidget,
)

from core.app_service import StockSenseService
from core.screener_storage import ScreenerCriteria
from api.screener import get_builtin_presets, ScreenerResult
from gui.workers import ServiceWorker


class ScreenerCriteriaDialog(QDialog):
    """Dialog for creating/editing screener criteria."""

    def __init__(self, parent=None, criteria: ScreenerCriteria | None = None):
        super().__init__(parent)
        self.setWindowTitle("Screener Criteria")
        self.setModal(True)
        self.resize(450, 550)
        self._criteria = criteria or ScreenerCriteria()
        self._setup_ui()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)

        form = QFormLayout()
        form.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.name_input = QLineEdit()
        self.name_input.setText(self._criteria.name)
        self.name_input.setPlaceholderText("e.g., My Custom Filter")
        form.addRow("Preset Name *", self.name_input)

        self.exchange_combo = QComboBox()
        self.exchange_combo.addItems(["ALL", "NSE", "BSE", "US"])
        self.exchange_combo.setCurrentText(self._criteria.exchange)
        form.addRow("Exchange", self.exchange_combo)

        self.sector_input = QLineEdit()
        self.sector_input.setText(self._criteria.sector or "")
        self.sector_input.setPlaceholderText("e.g., Technology, Financial Services")
        form.addRow("Sector", self.sector_input)

        self.min_pe_spin = QDoubleSpinBox()
        self.min_pe_spin.setRange(0, 1000)
        self.min_pe_spin.setDecimals(1)
        self.min_pe_spin.setSingleStep(1)
        self.min_pe_spin.setSpecialValueText("None")
        self.min_pe_spin.setValue(self._criteria.min_pe or 0)
        form.addRow("Min P/E", self.min_pe_spin)

        self.max_pe_spin = QDoubleSpinBox()
        self.max_pe_spin.setRange(0, 1000)
        self.max_pe_spin.setDecimals(1)
        self.max_pe_spin.setSingleStep(1)
        self.max_pe_spin.setSpecialValueText("None")
        self.max_pe_spin.setValue(self._criteria.max_pe or 0)
        form.addRow("Max P/E", self.max_pe_spin)

        self.min_roe_spin = QDoubleSpinBox()
        self.min_roe_spin.setRange(0, 100)
        self.min_roe_spin.setDecimals(1)
        self.min_roe_spin.setSingleStep(1)
        self.min_roe_spin.setSuffix("%")
        self.min_roe_spin.setSpecialValueText("None")
        self.min_roe_spin.setValue(self._criteria.min_roe or 0)
        form.addRow("Min ROE", self.min_roe_spin)

        self.min_mcap_spin = QDoubleSpinBox()
        self.min_mcap_spin.setRange(0, 10_000_000)
        self.min_mcap_spin.setDecimals(0)
        self.min_mcap_spin.setSingleStep(1000)
        self.min_mcap_spin.setSuffix(" Cr")
        self.min_mcap_spin.setSpecialValueText("None")
        self.min_mcap_spin.setValue(self._criteria.min_market_cap or 0)
        form.addRow("Min Market Cap", self.min_mcap_spin)

        self.max_mcap_spin = QDoubleSpinBox()
        self.max_mcap_spin.setRange(0, 10_000_000)
        self.max_mcap_spin.setDecimals(0)
        self.max_mcap_spin.setSingleStep(1000)
        self.max_mcap_spin.setSuffix(" Cr")
        self.max_mcap_spin.setSpecialValueText("None")
        self.max_mcap_spin.setValue(self._criteria.max_market_cap or 0)
        form.addRow("Max Market Cap", self.max_mcap_spin)

        self.min_rsi_spin = QDoubleSpinBox()
        self.min_rsi_spin.setRange(0, 100)
        self.min_rsi_spin.setDecimals(1)
        self.min_rsi_spin.setSingleStep(1)
        self.min_rsi_spin.setSpecialValueText("None")
        self.min_rsi_spin.setValue(self._criteria.min_rsi or 0)
        form.addRow("Min RSI (14)", self.min_rsi_spin)

        self.max_rsi_spin = QDoubleSpinBox()
        self.max_rsi_spin.setRange(0, 100)
        self.max_rsi_spin.setDecimals(1)
        self.max_rsi_spin.setSingleStep(1)
        self.max_rsi_spin.setSpecialValueText("None")
        self.max_rsi_spin.setValue(self._criteria.max_rsi or 0)
        form.addRow("Max RSI (14)", self.max_rsi_spin)

        self.trend_combo = QComboBox()
        self.trend_combo.addItems(["Any", "BULLISH", "BEARISH", "SIDEWAYS"])
        if self._criteria.trend_regime:
            self.trend_combo.setCurrentText(self._criteria.trend_regime)
        else:
            self.trend_combo.setCurrentText("Any")
        form.addRow("Trend Regime", self.trend_combo)

        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 100)
        self.limit_spin.setValue(self._criteria.limit)
        form.addRow("Max Results", self.limit_spin)

        layout.addLayout(form)

        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def get_criteria(self) -> ScreenerCriteria:
        """Get the criteria from the dialog."""
        trend = self.trend_combo.currentText()
        return ScreenerCriteria(
            name=self.name_input.text().strip() or "Custom",
            exchange=self.exchange_combo.currentText(),
            sector=self.sector_input.text().strip() or None,
            min_pe=self.min_pe_spin.value() if self.min_pe_spin.value() > 0 else None,
            max_pe=self.max_pe_spin.value() if self.max_pe_spin.value() > 0 else None,
            min_roe=self.min_roe_spin.value() if self.min_roe_spin.value() > 0 else None,
            min_market_cap=self.min_mcap_spin.value() if self.min_mcap_spin.value() > 0 else None,
            max_market_cap=self.max_mcap_spin.value() if self.max_mcap_spin.value() > 0 else None,
            min_rsi=self.min_rsi_spin.value() if self.min_rsi_spin.value() > 0 else None,
            max_rsi=self.max_rsi_spin.value() if self.max_rsi_spin.value() > 0 else None,
            trend_regime=trend if trend != "Any" else None,
            limit=self.limit_spin.value(),
        )


class ScreenerView(QWidget):
    """Multi-stock screener view with presets and custom filters."""

    # Signal to open a ticker in ResearchView
    open_research_requested = Signal(str)

    def __init__(self, service: StockSenseService, thread_pool):
        super().__init__()
        self.service = service
        self.thread_pool = thread_pool
        self._presets: list[ScreenerCriteria] = []
        self._results: list[ScreenerResult] = []
        self._setup_ui()
        self._load_presets()

    def _setup_ui(self) -> None:
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 12, 12, 12)
        layout.setSpacing(12)

        # Header
        header_layout = QHBoxLayout()
        title = QLabel("Stock Screener")
        title.setProperty("heading", True)
        header_layout.addWidget(title)
        header_layout.addStretch()

        self.run_btn = QPushButton("Run Screener")
        self.run_btn.setProperty("primary", True)
        self.run_btn.clicked.connect(self._run_screener)
        header_layout.addWidget(self.run_btn)

        layout.addLayout(header_layout)

        # Main splitter
        splitter = QSplitter(Qt.Orientation.Vertical)
        layout.addWidget(splitter, 1)

        # Top panel: Presets & Filters
        top_panel = QWidget()
        top_layout = QVBoxLayout(top_panel)
        top_layout.setContentsMargins(0, 0, 0, 0)
        top_layout.setSpacing(12)

        # Preset selector
        preset_group = QGroupBox("Presets")
        preset_layout = QHBoxLayout(preset_group)

        self.preset_combo = QComboBox()
        self.preset_combo.setMinimumWidth(250)
        self.preset_combo.currentTextChanged.connect(self._on_preset_changed)
        preset_layout.addWidget(self.preset_combo)

        self.new_preset_btn = QPushButton("New Custom")
        self.new_preset_btn.clicked.connect(self._new_custom_preset)
        preset_layout.addWidget(self.new_preset_btn)

        self.save_preset_btn = QPushButton("Save as Preset")
        self.save_preset_btn.clicked.connect(self._save_current_as_preset)
        preset_layout.addWidget(self.save_preset_btn)

        self.delete_preset_btn = QPushButton("Delete Preset")
        self.delete_preset_btn.clicked.connect(self._delete_current_preset)
        preset_layout.addWidget(self.delete_preset_btn)

        preset_layout.addStretch()
        top_layout.addWidget(preset_group)

        # Filter controls
        filter_group = QGroupBox("Filters")
        filter_layout = QFormLayout(filter_group)
        filter_layout.setLabelAlignment(Qt.AlignmentFlag.AlignRight)

        self.exchange_combo = QComboBox()
        self.exchange_combo.addItems(["ALL", "NSE", "BSE", "US"])
        filter_layout.addRow("Exchange", self.exchange_combo)

        self.sector_input = QLineEdit()
        self.sector_input.setPlaceholderText("e.g., Technology, Financial Services")
        filter_layout.addRow("Sector", self.sector_input)

        self.min_pe_spin = QDoubleSpinBox()
        self.min_pe_spin.setRange(0, 1000)
        self.min_pe_spin.setDecimals(1)
        self.min_pe_spin.setSingleStep(1)
        self.min_pe_spin.setSpecialValueText("None")
        filter_layout.addRow("Min P/E", self.min_pe_spin)

        self.max_pe_spin = QDoubleSpinBox()
        self.max_pe_spin.setRange(0, 1000)
        self.max_pe_spin.setDecimals(1)
        self.max_pe_spin.setSingleStep(1)
        self.max_pe_spin.setSpecialValueText("None")
        filter_layout.addRow("Max P/E", self.max_pe_spin)

        self.min_roe_spin = QDoubleSpinBox()
        self.min_roe_spin.setRange(0, 100)
        self.min_roe_spin.setDecimals(1)
        self.min_roe_spin.setSingleStep(1)
        self.min_roe_spin.setSuffix("%")
        self.min_roe_spin.setSpecialValueText("None")
        filter_layout.addRow("Min ROE", self.min_roe_spin)

        self.min_mcap_spin = QDoubleSpinBox()
        self.min_mcap_spin.setRange(0, 10_000_000)
        self.min_mcap_spin.setDecimals(0)
        self.min_mcap_spin.setSingleStep(1000)
        self.min_mcap_spin.setSuffix(" Cr")
        self.min_mcap_spin.setSpecialValueText("None")
        filter_layout.addRow("Min Market Cap", self.min_mcap_spin)

        self.max_mcap_spin = QDoubleSpinBox()
        self.max_mcap_spin.setRange(0, 10_000_000)
        self.max_mcap_spin.setDecimals(0)
        self.max_mcap_spin.setSingleStep(1000)
        self.max_mcap_spin.setSuffix(" Cr")
        self.max_mcap_spin.setSpecialValueText("None")
        filter_layout.addRow("Max Market Cap", self.max_mcap_spin)

        self.min_rsi_spin = QDoubleSpinBox()
        self.min_rsi_spin.setRange(0, 100)
        self.min_rsi_spin.setDecimals(1)
        self.min_rsi_spin.setSingleStep(1)
        self.min_rsi_spin.setSpecialValueText("None")
        filter_layout.addRow("Min RSI (14)", self.min_rsi_spin)

        self.max_rsi_spin = QDoubleSpinBox()
        self.max_rsi_spin.setRange(0, 100)
        self.max_rsi_spin.setDecimals(1)
        self.max_rsi_spin.setSingleStep(1)
        self.max_rsi_spin.setSpecialValueText("None")
        filter_layout.addRow("Max RSI (14)", self.max_rsi_spin)

        self.trend_combo = QComboBox()
        self.trend_combo.addItems(["Any", "BULLISH", "BEARISH", "SIDEWAYS"])
        filter_layout.addRow("Trend Regime", self.trend_combo)

        self.limit_spin = QSpinBox()
        self.limit_spin.setRange(1, 100)
        self.limit_spin.setValue(25)
        filter_layout.addRow("Max Results", self.limit_spin)

        top_layout.addWidget(filter_group)

        splitter.addWidget(top_panel)

        # Bottom panel: Results table
        bottom_panel = QWidget()
        bottom_layout = QVBoxLayout(bottom_panel)
        bottom_layout.setContentsMargins(0, 0, 0, 0)

        results_group = QGroupBox("Results")
        results_layout = QVBoxLayout(results_group)

        self.results_table = self._create_table([
            "Symbol", "Name", "Exchange", "Sector", "Price", "Change %",
            "P/E", "ROE %", "Mkt Cap (Cr)", "Health Grade"
        ])
        self.results_table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.results_table.doubleClicked.connect(self._on_result_double_clicked)
        results_layout.addWidget(self.results_table)

        # Results actions
        actions_layout = QHBoxLayout()
        actions_layout.addStretch()

        self.open_research_btn = QPushButton("Open in Research")
        self.open_research_btn.clicked.connect(self._open_selected_in_research)
        actions_layout.addWidget(self.open_research_btn)

        self.add_watchlist_btn = QPushButton("Add to Watchlist")
        self.add_watchlist_btn.clicked.connect(self._add_selected_to_watchlist)
        actions_layout.addWidget(self.add_watchlist_btn)

        results_layout.addLayout(actions_layout)
        bottom_layout.addWidget(results_group, 1)

        splitter.addWidget(bottom_panel)

        # Set initial splitter sizes (30% top, 70% bottom)
        splitter.setSizes([300, 700])

        # Status label
        self.status_label = QLabel("Select a preset or configure filters, then click Run Screener")
        self.status_label.setProperty("muted", True)
        layout.addWidget(self.status_label)

    def _create_table(self, headers: list[str]) -> QTableWidget:
        """Create a configured table widget."""
        table = QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        table.setAlternatingRowColors(True)
        table.setSortingEnabled(True)
        table.verticalHeader().setVisible(False)
        table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        return table

    def _load_presets(self) -> None:
        """Load presets from service in background."""
        worker = ServiceWorker(self.service.get_screener_presets)
        worker.signals.finished.connect(self._on_presets_loaded)
        worker.signals.error.connect(self._on_presets_error)
        self.thread_pool.start(worker)

    def _on_presets_loaded(self, presets: list[ScreenerCriteria]) -> None:
        """Handle loaded presets."""
        self._presets = presets
        self.preset_combo.clear()
        for preset in presets:
            label = f"{preset.name}"
            if preset.name in [p.name for p in get_builtin_presets()]:
                label += " (built-in)"
            self.preset_combo.addItem(label, preset)

        if self.preset_combo.count() > 0:
            self.preset_combo.setCurrentIndex(0)
            self._apply_preset_to_filters(self._presets[0])

    def _on_presets_error(self, error: str) -> None:
        """Handle presets load error."""
        QMessageBox.warning(self, "Error", f"Failed to load presets:\n{error}")

    def _on_preset_changed(self, text: str) -> None:
        """Handle preset selection change."""
        idx = self.preset_combo.currentIndex()
        if idx >= 0 and idx < len(self._presets):
            self._apply_preset_to_filters(self._presets[idx])

    def _apply_preset_to_filters(self, criteria: ScreenerCriteria) -> None:
        """Apply preset criteria to filter controls."""
        self.exchange_combo.setCurrentText(criteria.exchange)
        self.sector_input.setText(criteria.sector or "")
        self.min_pe_spin.setValue(criteria.min_pe or 0)
        self.max_pe_spin.setValue(criteria.max_pe or 0)
        self.min_roe_spin.setValue(criteria.min_roe or 0)
        self.min_mcap_spin.setValue(criteria.min_market_cap or 0)
        self.max_mcap_spin.setValue(criteria.max_market_cap or 0)
        self.min_rsi_spin.setValue(criteria.min_rsi or 0)
        self.max_rsi_spin.setValue(criteria.max_rsi or 0)
        if criteria.trend_regime:
            self.trend_combo.setCurrentText(criteria.trend_regime)
        else:
            self.trend_combo.setCurrentText("Any")
        self.limit_spin.setValue(criteria.limit)

    def _get_current_criteria(self) -> ScreenerCriteria:
        """Get current criteria from filter controls."""
        trend = self.trend_combo.currentText()
        return ScreenerCriteria(
            name=self.preset_combo.currentText().replace(" (built-in)", ""),
            exchange=self.exchange_combo.currentText(),
            sector=self.sector_input.text().strip() or None,
            min_pe=self.min_pe_spin.value() if self.min_pe_spin.value() > 0 else None,
            max_pe=self.max_pe_spin.value() if self.max_pe_spin.value() > 0 else None,
            min_roe=self.min_roe_spin.value() if self.min_roe_spin.value() > 0 else None,
            min_market_cap=self.min_mcap_spin.value() if self.min_mcap_spin.value() > 0 else None,
            max_market_cap=self.max_mcap_spin.value() if self.max_mcap_spin.value() > 0 else None,
            min_rsi=self.min_rsi_spin.value() if self.min_rsi_spin.value() > 0 else None,
            max_rsi=self.max_rsi_spin.value() if self.max_rsi_spin.value() > 0 else None,
            trend_regime=trend if trend != "Any" else None,
            limit=self.limit_spin.value(),
        )

    def _new_custom_preset(self) -> None:
        """Create a new custom preset from current filters."""
        criteria = self._get_current_criteria()
        criteria.name = "Custom"
        dialog = ScreenerCriteriaDialog(self, criteria)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_criteria = dialog.get_criteria()
            self._save_preset(new_criteria)

    def _save_current_as_preset(self) -> None:
        """Save current filter settings as a new preset."""
        criteria = self._get_current_criteria()
        dialog = ScreenerCriteriaDialog(self, criteria)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            new_criteria = dialog.get_criteria()
            self._save_preset(new_criteria)

    def _save_preset(self, criteria: ScreenerCriteria) -> None:
        """Save a preset via service."""
        worker = ServiceWorker(self.service.save_screener_preset, criteria)
        worker.signals.finished.connect(self._on_preset_saved)
        worker.signals.error.connect(self._on_preset_save_error)
        self.thread_pool.start(worker)

    def _on_preset_saved(self, success: bool) -> None:
        """Handle preset saved."""
        if success:
            QMessageBox.information(self, "Success", "Preset saved successfully.")
            self._load_presets()
        else:
            QMessageBox.warning(self, "Error", "Failed to save preset (may be a built-in preset).")

    def _on_preset_save_error(self, error: str) -> None:
        """Handle preset save error."""
        QMessageBox.warning(self, "Error", f"Failed to save preset:\n{error}")

    def _delete_current_preset(self) -> None:
        """Delete the currently selected preset."""
        idx = self.preset_combo.currentIndex()
        if idx < 0 or idx >= len(self._presets):
            return

        preset = self._presets[idx]
        # Check if built-in
        builtin_names = {p.name for p in get_builtin_presets()}
        if preset.name in builtin_names:
            QMessageBox.information(self, "Cannot Delete", "Built-in presets cannot be deleted.")
            return

        confirm = QMessageBox.question(
            self,
            "Confirm Delete",
            f"Delete preset '{preset.name}'?",
            QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
        )
        if confirm != QMessageBox.StandardButton.Yes:
            return

        worker = ServiceWorker(self.service.delete_screener_preset, preset.name)
        worker.signals.finished.connect(self._on_preset_deleted)
        worker.signals.error.connect(self._on_preset_delete_error)
        self.thread_pool.start(worker)

    def _on_preset_deleted(self, success: bool) -> None:
        """Handle preset deleted."""
        if success:
            QMessageBox.information(self, "Success", "Preset deleted successfully.")
            self._load_presets()
        else:
            QMessageBox.warning(self, "Error", "Failed to delete preset.")

    def _on_preset_delete_error(self, error: str) -> None:
        """Handle preset delete error."""
        QMessageBox.warning(self, "Error", f"Failed to delete preset:\n{error}")

    def _run_screener(self) -> None:
        """Run the screener with current criteria."""
        criteria = self._get_current_criteria()
        self.run_btn.setEnabled(False)
        self.run_btn.setText("Screening...")
        self.status_label.setText("Running screener...")

        worker = ServiceWorker(self.service.run_screener, criteria)
        worker.signals.finished.connect(self._on_screener_finished)
        worker.signals.error.connect(self._on_screener_error)
        self.thread_pool.start(worker)

    def _on_screener_finished(self, results: list[ScreenerResult]) -> None:
        """Handle screener results."""
        self.run_btn.setEnabled(True)
        self.run_btn.setText("Run Screener")
        self._results = results
        self._populate_results_table(results)
        self.status_label.setText(f"Found {len(results)} matching stocks")

    def _on_screener_error(self, error: str) -> None:
        """Handle screener error."""
        self.run_btn.setEnabled(True)
        self.run_btn.setText("Run Screener")
        self.status_label.setText("Error running screener")
        QMessageBox.warning(self, "Error", f"Failed to run screener:\n{error}")

    def _populate_results_table(self, results: list[ScreenerResult]) -> None:
        """Populate the results table."""
        self.results_table.setRowCount(0)
        for result in results:
            row = self.results_table.rowCount()
            self.results_table.insertRow(row)

            change_color = "#00BFAE" if result.change_pct >= 0 else "#EF4444"
            change_text = f"{result.change_pct:+.2f}%"

            self.results_table.setItem(row, 0, QTableWidgetItem(result.symbol))
            self.results_table.setItem(row, 1, QTableWidgetItem(result.name))
            self.results_table.setItem(row, 2, QTableWidgetItem(result.exchange))
            self.results_table.setItem(row, 3, QTableWidgetItem(result.sector))
            self.results_table.setItem(row, 4, QTableWidgetItem(f"₹{result.price:,.2f}" if result.exchange != "US" else f"${result.price:,.2f}"))

            change_item = QTableWidgetItem(change_text)
            change_item.setForeground(Qt.GlobalColor.green if result.change_pct >= 0 else Qt.GlobalColor.red)
            self.results_table.setItem(row, 5, change_item)

            self.results_table.setItem(row, 6, QTableWidgetItem(f"{result.pe_ratio:.1f}" if result.pe_ratio else "N/A"))
            self.results_table.setItem(row, 7, QTableWidgetItem(f"{result.roe:.1f}%" if result.roe else "N/A"))
            self.results_table.setItem(row, 8, QTableWidgetItem(f"{result.market_cap:,.0f}" if result.market_cap else "N/A"))
            self.results_table.setItem(row, 9, QTableWidgetItem(result.health_grade or "N/A"))

    def _on_result_double_clicked(self, index) -> None:
        """Handle double-click on result row."""
        row = index.row()
        if 0 <= row < len(self._results):
            symbol = self._results[row].symbol
            self.open_research_requested.emit(symbol)

    def _open_selected_in_research(self) -> None:
        """Open selected result in Research View."""
        selected = self.results_table.currentRow()
        if selected < 0 or selected >= len(self._results):
            QMessageBox.information(self, "No Selection", "Please select a stock first.")
            return
        symbol = self._results[selected].symbol
        self.open_research_requested.emit(symbol)

    def _add_selected_to_watchlist(self) -> None:
        """Add selected result to watchlist."""
        selected = self.results_table.currentRow()
        if selected < 0 or selected >= len(self._results):
            QMessageBox.information(self, "No Selection", "Please select a stock first.")
            return

        result = self._results[selected]
        from core.watchlist import WatchlistEntry, add_to_watchlist
        entry = WatchlistEntry(name=result.name, ticker=result.symbol, exchange=result.exchange)
        success = add_to_watchlist(entry)
        if success:
            QMessageBox.information(self, "Success", f"Added {result.symbol} to watchlist.")
        else:
            QMessageBox.information(self, "Already Exists", f"{result.symbol} is already in your watchlist.")