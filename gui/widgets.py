"""Reusable custom widgets for StockSense PySide6 GUI."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer, QRectF
from PySide6.QtGui import QPainter, QPen, QColor, QFont
from PySide6.QtWidgets import QWidget, QHBoxLayout, QLabel, QVBoxLayout, QFrame

try:
    import pyqtgraph as pg
    PYQTGRAPH_AVAILABLE = True
except ImportError:
    PYQTGRAPH_AVAILABLE = False


class AnimatedLoaderBar(QFrame):
    """Non-blocking animated arc spinner + status text for async operations."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._angle = 0
        self._active = False
        self.setStyleSheet("""
            QFrame {
                background-color: #111C2E;
                border: 1px solid #1E2E48;
                border-radius: 8px;
                padding: 6px 12px;
            }
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(10, 6, 10, 6)
        layout.setSpacing(10)

        self._spinner = _SpinnerCanvas(self)
        layout.addWidget(self._spinner)

        self._label = QLabel("Ready")
        self._label.setStyleSheet("color: #00E5FF; font-weight: 600; border: none; background: transparent;")
        layout.addWidget(self._label, 1)

        self._timer = QTimer(self)
        self._timer.setInterval(30)
        self._timer.timeout.connect(self._tick)
        self.hide()

    def _tick(self) -> None:
        self._angle = (self._angle + 12) % 360
        self._spinner.set_angle(self._angle)

    def start(self, message: str = "Loading market data...") -> None:
        """Start animation and display status text."""
        self._label.setText(message)
        self._active = True
        self.show()
        if not self._timer.isActive():
            self._timer.start()

    def stop(self) -> None:
        """Stop animation and hide bar."""
        self._active = False
        self._timer.stop()
        self.hide()

    @property
    def is_loading(self) -> bool:
        return self._active


class _SpinnerCanvas(QWidget):
    """Crisp dual-arc QPainter spinner in brand Orange & Cyan."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._angle = 0
        self.setFixedSize(20, 20)

    def set_angle(self, angle: int) -> None:
        self._angle = angle
        self.update()

    def paintEvent(self, event) -> None:
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        rect = QRectF(2.5, 2.5, 15.0, 15.0)

        pen_bg = QPen(QColor("#1E2E48"), 2.5)
        painter.setPen(pen_bg)
        painter.drawEllipse(rect)

        pen_fg = QPen(QColor("#FF8A00"), 2.5)
        pen_fg.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_fg)
        painter.drawArc(rect, -self._angle * 16, 120 * 16)

        pen_cyan = QPen(QColor("#00E5FF"), 2.5)
        pen_cyan.setCapStyle(Qt.PenCapStyle.RoundCap)
        painter.setPen(pen_cyan)
        painter.drawArc(rect, (-self._angle + 180) * 16, 90 * 16)
        painter.end()


class InteractiveSeriesChart(QFrame):
    """Interactive PyQtGraph line/bar chart with clean dark styling."""

    def __init__(self, title: str = "", parent: QWidget | None = None):
        super().__init__(parent)
        self.setStyleSheet("""
            QFrame {
                background-color: #111C2E;
                border: 1px solid #1E2E48;
                border-radius: 8px;
            }
        """)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)

        self._title_label = QLabel(title)
        self._title_label.setStyleSheet("color: #F5F7FA; font-weight: 700; font-size: 13px; border: none;")
        layout.addWidget(self._title_label)

        if PYQTGRAPH_AVAILABLE:
            self._plot = pg.PlotWidget()
            self._plot.setBackground("#0B1320")
            self._plot.showGrid(x=True, y=True, alpha=0.2)
            self._plot.setMinimumHeight(230)
            layout.addWidget(self._plot, 1)
        else:
            self._plot = None
            self._fallback = QLabel("Chart preview ready.")
            self._fallback.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self._fallback.setStyleSheet("color: #94A3B8; border: none;")
            layout.addWidget(self._fallback, 1)

    def plot_series(self, series_map: dict[str, list[float]], title: str | None = None) -> None:
        """Plot one or more named numeric series."""
        if title:
            self._title_label.setText(title)
        if not PYQTGRAPH_AVAILABLE or self._plot is None:
            self._fallback.setText(f"{self._title_label.text()} ({len(series_map)} series)")
            return

        self._plot.clear()
        self._plot.addLegend(offset=(10, 10))
        palette = ["#00E5FF", "#FF8A00", "#00BFAE", "#A855F7", "#F43F5E", "#EAB308"]
        for idx, (name, values) in enumerate(series_map.items()):
            if not values:
                continue
            color = palette[idx % len(palette)]
            pen = pg.mkPen(color=color, width=2.2)
            self._plot.plot(list(range(len(values))), values, name=name, pen=pen)
