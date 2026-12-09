"""Reusable worker for running StockSenseService calls off the UI thread."""

from __future__ import annotations

from typing import Any, Callable

from PySide6.QtCore import QObject, QRunnable, Signal


class WorkerSignals(QObject):
    """Signals emitted by ServiceWorker."""
    finished = Signal(object)  # Emits result on success
    error = Signal(str)        # Emits error message on failure
    progress = Signal(str)     # Emits progress message (optional)


class ServiceWorker(QRunnable):
    """QRunnable that executes a callable in a thread pool and emits signals."""

    def __init__(
        self,
        func: Callable[..., Any],
        *args: Any,
        **kwargs: Any,
    ):
        super().__init__()
        self.func = func
        self.args = args
        self.kwargs = kwargs
        self.signals = WorkerSignals()
        self.setAutoDelete(True)

    def run(self) -> None:
        """Execute the callable and emit finished or error signal."""
        try:
            result = self.func(*self.args, **self.kwargs)
            self.signals.finished.emit(result)
        except Exception as e:
            self.signals.error.emit(str(e))