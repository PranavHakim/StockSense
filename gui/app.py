"""StockSense PySide6 Desktop Application."""

from __future__ import annotations

import sys
from typing import Optional

from PySide6.QtCore import Qt, QThreadPool
from PySide6.QtWidgets import (
    QApplication,
    QMainWindow,
    QWidget,
    QVBoxLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QStackedWidget,
    QListWidget,
    QListWidgetItem,
    QSplashScreen,
    QMessageBox,
)
from PySide6.QtGui import QPixmap, QIcon

from core.app_service import StockSenseService
from core.settings import Settings
from gui.theme import apply_theme
from gui.assets import window_icon, splash_pixmap, get_header_pixmap
from gui.views import (
    MarketView,
    ResearchView,
    PortfolioView,
    NewsView,
    ScreenerView,
    BacktesterView,
    FundamentalsView,
    ComparatorView,
)
from gui.workers import ServiceWorker


class StockSenseWindow(QMainWindow):
    """Main application window with sidebar navigation and stacked views."""

    def __init__(self, service: StockSenseService, settings: Settings):
        super().__init__()
        self.service = service
        self.settings = settings
        self.thread_pool = QThreadPool.globalInstance()

        self.setWindowTitle("StockSense")
        self.resize(1400, 900)
        self.setWindowIcon(window_icon())

        self._setup_ui()
        self._apply_theme()

    def _apply_theme(self) -> None:
        """Apply the StockSense dark theme."""
        apply_theme(QApplication.instance())

    def _setup_ui(self) -> None:
        """Set up the main window UI."""
        central = QWidget()
        self.setCentralWidget(central)
        main_layout = QHBoxLayout(central)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Sidebar
        self.sidebar = self._create_sidebar()
        main_layout.addWidget(self.sidebar)

        # Main content area
        self.content_stack = QStackedWidget()
        main_layout.addWidget(self.content_stack, 1)

        # Create views
        self.market_view = MarketView(self.service, self.thread_pool)
        self.research_view = ResearchView(self.service, self.thread_pool)
        self.portfolio_view = PortfolioView(self.service, self.thread_pool)
        self.news_view = NewsView(self.service, self.thread_pool)
        self.screener_view = ScreenerView(self.service, self.thread_pool)
        self.backtester_view = BacktesterView(self.service, self.thread_pool)
        self.fundamentals_view = FundamentalsView(self.service, self.thread_pool)
        self.comparator_view = ComparatorView(self.service, self.thread_pool)

        # Connect watchlist change signal
        self.research_view.watchlist_changed.connect(self.market_view._load_watchlist)
        # Connect screener open research signal
        self.screener_view.open_research_requested.connect(self._open_research_from_screener)

        # Add views to stack
        self.content_stack.addWidget(self.market_view)      # index 0
        self.content_stack.addWidget(self.research_view)    # index 1
        self.content_stack.addWidget(self.portfolio_view)   # index 2
        self.content_stack.addWidget(self.news_view)        # index 3
        self.content_stack.addWidget(self.screener_view)      # index 4
        self.content_stack.addWidget(self.backtester_view)    # index 5
        self.content_stack.addWidget(self.fundamentals_view)  # index 6
        self.content_stack.addWidget(self.comparator_view)    # index 7

        # Set initial view
        self.sidebar.setCurrentRow(0)
        self.content_stack.setCurrentIndex(0)

    def _create_sidebar(self) -> QListWidget:
        """Create the navigation sidebar."""
        sidebar = QListWidget()
        sidebar.setFixedWidth(220)
        sidebar.setObjectName("sidebar")
        sidebar.setStyleSheet("""
            QListWidget#sidebar {
                background-color: #0B1320;
                border-right: 1px solid #1A2538;
                outline: none;
            }
            QListWidget::item {
                padding: 16px 20px;
                border: none;
                color: #94A3B8;
                font-size: 14px;
                font-weight: 500;
            }
            QListWidget::item:hover {
                background-color: #111C2E;
                color: #F5F7FA;
            }
            QListWidget::item:selected {
                background-color: #111C2E;
                color: #00E5FF;
                border-left: 3px solid #00E5FF;
            }
        """)

        # Header logo area
        header_widget = QWidget()
        header_layout = QVBoxLayout(header_widget)
        header_layout.setContentsMargins(16, 20, 16, 20)
        header_layout.setSpacing(8)

        # Logo
        logo_label = QLabel()
        logo_pixmap = get_header_pixmap(48)
        logo_label.setPixmap(logo_pixmap)
        logo_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header_layout.addWidget(logo_label)

        # App name
        name_label = QLabel("STOCKSENSE")
        name_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        name_label.setStyleSheet("""
            font-size: 16px;
            font-weight: 700;
            color: #F5F7FA;
            letter-spacing: 2px;
        """)
        header_layout.addWidget(name_label)

        # Tagline
        tagline = QLabel("Research. Analyze. Invest Wisely.")
        tagline.setAlignment(Qt.AlignmentFlag.AlignCenter)
        tagline.setStyleSheet("font-size: 11px; color: #00E5FF; letter-spacing: 0.5px;")
        header_layout.addWidget(tagline)

        # Add header as first item (non-selectable)
        header_item = QListWidgetItem()
        header_item.setSizeHint(header_widget.sizeHint())
        header_item.setFlags(Qt.ItemFlag.NoItemFlags)
        sidebar.addItem(header_item)
        sidebar.setItemWidget(header_item, header_widget)

        # Navigation items
        nav_items = [
            ("📈  Market & Watchlist", 0),
            ("🔬  Stock Research & Analytics", 1),
            ("💼  Portfolio", 2),
            ("📰  News & AI Brief", 3),
            ("🔍  Stock Screener", 4),
            ("⏱️  Strategy Backtester", 5),
            ("📊  Multi-Year Fundamentals", 6),
            ("⚖️  Compare Tickers", 7),
        ]

        for text, index in nav_items:
            item = QListWidgetItem(text)
            item.setData(Qt.ItemDataRole.UserRole, index)
            sidebar.addItem(item)

        sidebar.currentRowChanged.connect(self._on_sidebar_changed)

        return sidebar

    def _on_sidebar_changed(self, row: int) -> None:
        """Handle sidebar selection change."""
        # Skip header row (index 0)
        if row == 0:
            return

        # Map sidebar row to stack index (subtract 1 for header)
        stack_index = row - 1
        if 0 <= stack_index < self.content_stack.count():
            self.content_stack.setCurrentIndex(stack_index)

    def closeEvent(self, event) -> None:
        """Handle window close event."""
        # Wait for thread pool to finish
        self.thread_pool.waitForDone(1000)
        super().closeEvent(event)

    def _open_research_from_screener(self, symbol: str) -> None:
        """Open a symbol from screener in Research View."""
        self.research_view.search_and_load(symbol)
        # Switch to Research View (index 1 in stack = sidebar row 2)
        self.sidebar.setCurrentRow(2)


def launch_gui(settings: Optional[Settings] = None) -> int:
    """Launch the StockSense PySide6 GUI application.

    Args:
        settings: Optional Settings instance. If None, loads default settings.

    Returns:
        Application exit code.
    """
    # Create QApplication (or get existing instance)
    app = QApplication.instance()
    if app is None:
        app = QApplication(sys.argv)
        app.setApplicationName("StockSense")
        app.setApplicationDisplayName("StockSense")
        app.setOrganizationName("StockSense")

    # Apply theme early
    apply_theme(app)

    # Show splash screen
    splash_pix = splash_pixmap()
    splash = QSplashScreen(splash_pix)
    splash.setWindowFlags(Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)
    splash.show()
    app.processEvents()

    # Initialize service
    if settings is None:
        from core.settings import get_settings
        settings = get_settings()

    service = StockSenseService(settings)

    # Create main window
    window = StockSenseWindow(service, settings)

    # Close splash and show window
    splash.finish(window)
    window.show()

    # Run application
    return app.exec()


if __name__ == "__main__":
    sys.exit(launch_gui())