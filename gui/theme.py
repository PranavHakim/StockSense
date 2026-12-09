"""StockSense GUI theme - QSS dark stylesheet with brand palette.

Brand Colors:
- Deep Navy canvas: #0B1320
- Elevated cards/tables: #111C2E
- Primary Orange accents/buttons: #FF8A00
- Cyan active tabs/highlights: #00E5FF
- Teal gains/positive: #00BFAE
- Off-white text: #F5F7FA
"""

from __future__ import annotations

QSS = """
/* ============================================================
 * StockSense Dark Theme - Brand Palette
 * ============================================================ */

/* Base Application */
QMainWindow, QWidget {
    background-color: #0B1320;
    color: #F5F7FA;
    font-family: "Segoe UI", "Inter", "Ubuntu", sans-serif;
    font-size: 13px;
}

/* Main Window */
QMainWindow {
    border: 1px solid #1A2538;
}

/* ------------------------------------------------------------
 * Menus & Menu Bar
 * ------------------------------------------------------------ */
QMenuBar {
    background-color: #0B1320;
    color: #F5F7FA;
    border-bottom: 1px solid #1A2538;
    padding: 4px 8px;
}
QMenuBar::item {
    background-color: transparent;
    padding: 6px 12px;
    border-radius: 4px;
}
QMenuBar::item:selected {
    background-color: #111C2E;
    color: #00E5FF;
}
QMenuBar::item:pressed {
    background-color: #1A2538;
}

QMenu {
    background-color: #111C2E;
    border: 1px solid #1A2538;
    border-radius: 6px;
    padding: 4px;
}
QMenu::item {
    padding: 8px 24px;
    border-radius: 4px;
}
QMenu::item:selected {
    background-color: #1A2538;
    color: #00E5FF;
}
QMenu::separator {
    height: 1px;
    background-color: #1A2538;
    margin: 4px 8px;
}

/* ------------------------------------------------------------
 * Toolbars
 * ------------------------------------------------------------ */
QToolBar {
    background-color: #0B1320;
    border: none;
    border-bottom: 1px solid #1A2538;
    spacing: 8px;
    padding: 4px 8px;
}
QToolBar::separator {
    background-color: #1A2538;
    width: 1px;
    margin: 4px 8px;
}
QToolButton {
    background-color: transparent;
    color: #F5F7FA;
    border: 1px solid transparent;
    border-radius: 4px;
    padding: 6px 12px;
}
QToolButton:hover {
    background-color: #111C2E;
    border-color: #1A2538;
    color: #00E5FF;
}
QToolButton:pressed, QToolButton:checked {
    background-color: #1A2538;
    border-color: #FF8A00;
    color: #FF8A00;
}
QToolButton:disabled {
    color: #4A5568;
}

/* ------------------------------------------------------------
 * Status Bar
 * ------------------------------------------------------------ */
QStatusBar {
    background-color: #0B1320;
    color: #94A3B8;
    border-top: 1px solid #1A2538;
    padding: 2px 8px;
}
QStatusBar::item {
    border: none;
}

/* ------------------------------------------------------------
 * Buttons
 * ------------------------------------------------------------ */
QPushButton {
    background-color: #111C2E;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    border-radius: 6px;
    padding: 8px 16px;
    font-weight: 500;
}
QPushButton:hover {
    background-color: #1A2538;
    border-color: #FF8A00;
    color: #FF8A00;
}
QPushButton:pressed {
    background-color: #1A2538;
    border-color: #FF8A00;
    color: #F5F7FA;
}
QPushButton:disabled {
    background-color: #0B1320;
    color: #4A5568;
    border-color: #1A2538;
}

/* Primary Action Button */
QPushButton[primary="true"] {
    background-color: #FF8A00;
    color: #0B1320;
    border: none;
    font-weight: 600;
}
QPushButton[primary="true"]:hover {
    background-color: #FF9F1F;
    color: #0B1320;
}
QPushButton[primary="true"]:pressed {
    background-color: #E67B00;
}
QPushButton[primary="true"]:disabled {
    background-color: #4A5568;
    color: #1A2538;
}

/* Secondary/Ghost Button */
QPushButton[ghost="true"] {
    background-color: transparent;
    border-color: #1A2538;
}
QPushButton[ghost="true"]:hover {
    background-color: #111C2E;
    border-color: #00E5FF;
    color: #00E5FF;
}

/* Danger Button */
QPushButton[danger="true"] {
    background-color: #1A2538;
    border-color: #EF4444;
    color: #EF4444;
}
QPushButton[danger="true"]:hover {
    background-color: #EF4444;
    color: #F5F7FA;
}

/* ------------------------------------------------------------
 * Line Edit, Text Edit, Combo Box, Spin Box
 * ------------------------------------------------------------ */
QLineEdit, QTextEdit, QPlainTextEdit, QComboBox, QSpinBox, QDoubleSpinBox {
    background-color: #111C2E;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    border-radius: 6px;
    padding: 8px 12px;
    selection-background-color: #FF8A00;
    selection-color: #0B1320;
}
QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {
    border-color: #00E5FF;
}
QLineEdit:disabled, QTextEdit:disabled, QComboBox:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled {
    background-color: #0B1320;
    color: #4A5568;
    border-color: #1A2538;
}

QComboBox {
    min-width: 140px;
}
QComboBox::drop-down {
    subcontrol-origin: padding;
    subcontrol-position: top right;
    width: 32px;
    border-left: 1px solid #1A2538;
    border-top-right-radius: 6px;
    border-bottom-right-radius: 6px;
}
QComboBox::down-arrow {
    image: none;
    border-left: 5px solid transparent;
    border-right: 5px solid transparent;
    border-top: 6px solid #94A3B8;
    margin-right: 8px;
}
QComboBox QAbstractItemView {
    background-color: #111C2E;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    selection-background-color: #1A2538;
    selection-color: #00E5FF;
    outline: none;
}
QComboBox QAbstractItemView::item {
    padding: 8px 12px;
}
QComboBox QAbstractItemView::item:selected {
    background-color: #1A2538;
    color: #00E5FF;
}

/* ------------------------------------------------------------
 * Tables & Views
 * ------------------------------------------------------------ */
QTableView, QTreeView, QListView {
    background-color: #111C2E;
    alternate-background-color: #0E1828;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    border-radius: 6px;
    gridline-color: #1A2538;
    selection-background-color: #1A2538;
    selection-color: #00E5FF;
    outline: none;
}
QTableView::item, QTreeView::item, QListView::item {
    padding: 8px;
    border: none;
}
QTableView::item:selected, QTreeView::item:selected, QListView::item:selected {
    background-color: #1A2538;
    color: #00E5FF;
}

/* Table Header */
QHeaderView::section {
    background-color: #0B1320;
    color: #94A3B8;
    border: none;
    border-bottom: 1px solid #1A2538;
    border-right: 1px solid #1A2538;
    padding: 10px 12px;
    font-weight: 600;
    font-size: 12px;
    text-transform: uppercase;
    letter-spacing: 0.5px;
}
QHeaderView::section:first {
    border-left: none;
}
QHeaderView::section:last {
    border-right: none;
}
QHeaderView::section:hover {
    background-color: #111C2E;
    color: #00E5FF;
}

/* ------------------------------------------------------------
 * Tab Widget
 * ------------------------------------------------------------ */
QTabWidget::pane {
    border: 1px solid #1A2538;
    border-radius: 6px;
    background-color: #111C2E;
    margin-top: -1px;
}
QTabBar::tab {
    background-color: transparent;
    color: #94A3B8;
    border: 1px solid transparent;
    border-bottom: none;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
    padding: 10px 20px;
    margin-right: 2px;
    font-weight: 500;
}
QTabBar::tab:hover {
    background-color: #111C2E;
    color: #F5F7FA;
}
QTabBar::tab:selected {
    background-color: #111C2E;
    color: #00E5FF;
    border-color: #1A2538;
    border-bottom: 1px solid #111C2E;
}
QTabBar::tab:disabled {
    color: #4A5568;
}

/* ------------------------------------------------------------
 * Group Box
 * ------------------------------------------------------------ */
QGroupBox {
    background-color: #111C2E;
    border: 1px solid #1A2538;
    border-radius: 8px;
    margin-top: 16px;
    padding-top: 16px;
    font-weight: 600;
    color: #F5F7FA;
}
QGroupBox::title {
    subcontrol-origin: margin;
    subcontrol-position: top left;
    padding: 0 10px;
    left: 12px;
    color: #00E5FF;
}

/* ------------------------------------------------------------
 * Scroll Bars
 * ------------------------------------------------------------ */
QScrollBar:vertical {
    background-color: #0B1320;
    width: 10px;
    border: none;
    margin: 0;
}
QScrollBar::handle:vertical {
    background-color: #1A2538;
    border-radius: 5px;
    min-height: 30px;
    margin: 2px;
}
QScrollBar::handle:vertical:hover {
    background-color: #2D3B52;
}
QScrollBar::handle:vertical:pressed {
    background-color: #FF8A00;
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {
    height: 0;
}
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
}

QScrollBar:horizontal {
    background-color: #0B1320;
    height: 10px;
    border: none;
    margin: 0;
}
QScrollBar::handle:horizontal {
    background-color: #1A2538;
    border-radius: 5px;
    min-width: 30px;
    margin: 2px;
}
QScrollBar::handle:horizontal:hover {
    background-color: #2D3B52;
}
QScrollBar::handle:horizontal:pressed {
    background-color: #FF8A00;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal {
    width: 0;
}

/* ------------------------------------------------------------
 * Progress Bar
 * ------------------------------------------------------------ */
QProgressBar {
    background-color: #111C2E;
    border: 1px solid #1A2538;
    border-radius: 6px;
    text-align: center;
    color: #F5F7FA;
    font-weight: 500;
}
QProgressBar::chunk {
    background-color: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 #FF8A00, stop:1 #FFB340);
    border-radius: 5px;
    margin: 1px;
}

/* ------------------------------------------------------------
 * Splitter
 * ------------------------------------------------------------ */
QSplitter::handle {
    background-color: #1A2538;
}
QSplitter::handle:horizontal {
    width: 2px;
}
QSplitter::handle:vertical {
    height: 2px;
}
QSplitter::handle:hover {
    background-color: #FF8A00;
}

/* ------------------------------------------------------------
 * Dock Widget
 * ------------------------------------------------------------ */
QDockWidget {
    background-color: #111C2E;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    titlebar-close-icon: url(:/icons/close.png);
    titlebar-normal-icon: url(:/icons/undock.png);
}
QDockWidget::title {
    background-color: #0B1320;
    border-bottom: 1px solid #1A2538;
    padding: 8px 12px;
    font-weight: 600;
    color: #00E5FF;
}
QDockWidget::float-button, QDockWidget::close-button {
    background-color: transparent;
    border: none;
    padding: 4px;
}
QDockWidget::float-button:hover, QDockWidget::close-button:hover {
    background-color: #1A2538;
    border-radius: 4px;
}

/* ------------------------------------------------------------
 * Tooltip
 * ------------------------------------------------------------ */
QToolTip {
    background-color: #111C2E;
    color: #F5F7FA;
    border: 1px solid #1A2538;
    border-radius: 6px;
    padding: 8px 12px;
    font-size: 12px;
}

/* ------------------------------------------------------------
 * Check Box & Radio Button
 * ------------------------------------------------------------ */
QCheckBox, QRadioButton {
    color: #F5F7FA;
    spacing: 8px;
}
QCheckBox::indicator, QRadioButton::indicator {
    width: 18px;
    height: 18px;
    border-radius: 4px;
    border: 2px solid #1A2538;
    background-color: #111C2E;
}
QCheckBox::indicator:checked {
    background-color: #FF8A00;
    border-color: #FF8A00;
    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTIiIGhlaWdodD0iOSIgdmlld0JveD0iMCAwIDEyIDkiIGZpbGw9Im5vbmUiIHhtbG5zPSJodHRwOi8vd3d3LnczLm9yZy8yMDAwL3N2ZyI+CjxwYXRoIGQ9Ik0xIDQuNUw0LjUgOEwxMSAxIiBzdHJva2U9IiMwQjEzMjAiIHN0cm9rZS13aWR0aD0iMiIgc3Ryb2tlLWxpbmVjYXA9InJvdW5kIiBzdHJva2UtbGluZWpvaW49InJvdW5kIi8+Cjwvc3ZnPg==);
}
QCheckBox::indicator:hover, QRadioButton::indicator:hover {
    border-color: #FF8A00;
}
QRadioButton::indicator {
    border-radius: 9px;
}
QRadioButton::indicator:checked {
    background-color: #111C2E;
    border-color: #00E5FF;
    image: url(data:image/svg+xml;base64,PHN2ZyB3aWR0aD0iMTIiIGhlaWdodD0iMTIiIHZpZXdCb3g9IjAgMCAxMiAxMiIgZmlsbD0ibm9uZSIgeG1sbnM9Imh0dHA6Ly93d3cudzMub3JnLzIwMDAvc3ZnIj4KPGNpcmNsZSBjeD0iNiIgY3k9IjYiIHI9IjQiIGZpbGw9IiMwMEU1RkYiLz4KPC9zdmc+);
}

/* ------------------------------------------------------------
 * Slider
 * ------------------------------------------------------------ */
QSlider::groove:horizontal {
    background-color: #1A2538;
    height: 6px;
    border-radius: 3px;
}
QSlider::handle:horizontal {
    background-color: #FF8A00;
    width: 18px;
    height: 18px;
    border-radius: 9px;
    margin: -6px 0;
}
QSlider::handle:horizontal:hover {
    background-color: #FF9F1F;
}
QSlider::sub-page:horizontal {
    background-color: #FF8A00;
    border-radius: 3px;
}

/* ------------------------------------------------------------
 * Label
 * ------------------------------------------------------------ */
QLabel {
    color: #F5F7FA;
}
QLabel[heading="true"] {
    font-size: 18px;
    font-weight: 700;
    color: #F5F7FA;
}
QLabel[subheading="true"] {
    font-size: 14px;
    font-weight: 600;
    color: #00E5FF;
}
QLabel[muted="true"] {
    color: #94A3B8;
}
QLabel[positive="true"] {
    color: #00BFAE;
}
QLabel[negative="true"] {
    color: #EF4444;
}
QLabel[accent="true"] {
    color: #FF8A00;
}

/* ------------------------------------------------------------
 * Frame / Card
 * ------------------------------------------------------------ */
QFrame[card="true"] {
    background-color: #111C2E;
    border: 1px solid #1A2538;
    border-radius: 8px;
}
QFrame[card="true"]:hover {
    border-color: #2D3B52;
}

/* ------------------------------------------------------------
 * Dialog
 * ------------------------------------------------------------ */
QDialog {
    background-color: #0B1320;
    border: 1px solid #1A2538;
    border-radius: 8px;
}
QDialog QDialogButtonBox {
    padding: 12px;
}
"""

def apply_theme(app):
    """Apply the StockSense dark theme to a QApplication."""
    app.setStyleSheet(QSS)