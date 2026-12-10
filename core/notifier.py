"""
Cross-platform desktop notification dispatcher for StockSense.

Provides a unified interface for sending desktop notifications on Windows,
macOS, and Linux with fallback support and mockable backend for testing.
"""

from __future__ import annotations

import logging
import os
import platform
import subprocess
import threading
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import Callable

logger = logging.getLogger(__name__)


@dataclass
class NotificationResult:
    """Result of a notification send attempt."""
    success: bool
    backend: str
    error: str | None = None


class NotificationBackend(ABC):
    """Abstract base class for notification backends."""

    @abstractmethod
    def send(self, title: str, message: str, ticker: str | None = None) -> NotificationResult:
        """Send a notification. Returns NotificationResult."""
        pass

    @abstractmethod
    def is_available(self) -> bool:
        """Check if this backend is available on the current system."""
        pass

    @property
    @abstractmethod
    def name(self) -> str:
        """Backend identifier name."""
        pass


class WindowsToastBackend(NotificationBackend):
    """Windows 10/11 toast notification backend using PowerShell."""

    @property
    def name(self) -> str:
        return "windows_toast"

    def is_available(self) -> bool:
        return platform.system() == "Windows"

    def send(self, title: str, message: str, ticker: str | None = None) -> NotificationResult:
        """Send Windows toast notification via PowerShell."""
        try:
            # Escape special characters for PowerShell
            safe_title = title.replace("'", "''").replace('"', '""')
            safe_message = message.replace("'", "''").replace('"', '""')

            # Build toast XML
            toast_xml = f"""
            <toast>
                <visual>
                    <binding template="ToastGeneric">
                        <text>{safe_title}</text>
                        <text>{safe_message}</text>
                    </binding>
                </visual>
            </toast>
            """

            # PowerShell command to show toast
            ps_script = f"""
            [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
            [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType = WindowsRuntime] | Out-Null

            $xml = @'
{toast_xml}
'@

            $doc = New-Object Windows.Data.Xml.Dom.XmlDocument
            $doc.LoadXml($xml)
            $toast = New-Object Windows.UI.Notifications.ToastNotification $doc
            $appId = 'StockSense'
            [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier($appId).Show($toast)
            """

            # Run PowerShell command non-blocking
            cmd = ["powershell", "-NoProfile", "-WindowStyle", "Hidden", "-Command", ps_script]

            # Use subprocess with short timeout
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=5,
                creationflags=subprocess.CREATE_NO_WINDOW if hasattr(subprocess, 'CREATE_NO_WINDOW') else 0
            )

            if result.returncode == 0:
                return NotificationResult(success=True, backend=self.name)
            else:
                logger.warning(f"Windows toast failed: {result.stderr}")
                return NotificationResult(success=False, backend=self.name, error=result.stderr)

        except subprocess.TimeoutExpired:
            return NotificationResult(success=False, backend=self.name, error="Timeout")
        except Exception as e:
            logger.warning(f"Windows toast error: {e}")
            return NotificationResult(success=False, backend=self.name, error=str(e))


class PlyerBackend(NotificationBackend):
    """Cross-platform notification backend using plyer library."""

    def __init__(self):
        self._plyer = None
        self._checked = False

    @property
    def name(self) -> str:
        return "plyer"

    def is_available(self) -> bool:
        if self._checked:
            return self._plyer is not None

        try:
            import plyer
            self._plyer = plyer
            self._checked = True
            return True
        except ImportError:
            self._checked = True
            return False

    def send(self, title: str, message: str, ticker: str | None = None) -> NotificationResult:
        """Send notification via plyer."""
        if not self.is_available():
            return NotificationResult(success=False, backend=self.name, error="plyer not available")

        try:
            # Run in a separate thread to avoid blocking
            def _send():
                try:
                    self._plyer.notification.notify(
                        title=title,
                        message=message,
                        app_name="StockSense",
                        timeout=10,
                    )
                except Exception as e:
                    logger.debug(f"Plyer notification error (non-blocking): {e}")

            thread = threading.Thread(target=_send, daemon=True)
            thread.start()
            thread.join(timeout=2)  # Wait briefly for initiation

            return NotificationResult(success=True, backend=self.name)

        except Exception as e:
            logger.warning(f"Plyer notification error: {e}")
            return NotificationResult(success=False, backend=self.name, error=str(e))


class DummyBackend(NotificationBackend):
    """Dummy backend for testing/dry-run mode."""

    def __init__(self, callback: Callable[[str, str, str | None], None] | None = None):
        self.callback = callback
        self.sent_notifications: list[tuple[str, str, str | None]] = []

    @property
    def name(self) -> str:
        return "dummy"

    def is_available(self) -> bool:
        return True

    def send(self, title: str, message: str, ticker: str | None = None) -> NotificationResult:
        """Record notification for testing."""
        self.sent_notifications.append((title, message, ticker))
        if self.callback:
            try:
                self.callback(title, message, ticker)
            except Exception:
                pass
        return NotificationResult(success=True, backend=self.name)


# Global backend instances and configuration
_backends: list[NotificationBackend] = []
_dummy_backend: DummyBackend | None = None
_use_dummy = False
_notification_callback: Callable[[str, str, str | None], None] | None = None


def _get_default_backends() -> list[NotificationBackend]:
    """Get the default ordered list of backends to try."""
    return [
        WindowsToastBackend(),
        PlyerBackend(),
    ]


def set_notification_callback(callback: Callable[[str, str, str | None], None] | None) -> None:
    """Set a callback function to be called when notifications are sent (for testing)."""
    global _notification_callback
    _notification_callback = callback


def enable_dry_run(callback: Callable[[str, str, str | None], None] | None = None) -> None:
    """Enable dry-run mode using dummy backend."""
    global _use_dummy, _dummy_backend
    _use_dummy = True
    _dummy_backend = DummyBackend(callback)


def disable_dry_run() -> None:
    """Disable dry-run mode."""
    global _use_dummy
    _use_dummy = False


def get_sent_notifications() -> list[tuple[str, str, str | None]]:
    """Get list of notifications sent in dry-run mode."""
    if _dummy_backend:
        return _dummy_backend.sent_notifications.copy()
    return []


def clear_sent_notifications() -> None:
    """Clear recorded notifications in dry-run mode."""
    if _dummy_backend:
        _dummy_backend.sent_notifications.clear()


def send_desktop_alert(
    title: str,
    message: str,
    ticker: str | None = None
) -> bool:
    """
    Send a desktop notification alert.

    Args:
        title: Notification title
        message: Notification message body
        ticker: Optional ticker symbol for context

    Returns:
        True if notification was sent successfully, False otherwise
    """
    global _backends, _use_dummy, _dummy_backend

    if _notification_callback:
        _notification_callback(title, message, ticker)

    # Dry-run mode
    if _use_dummy and _dummy_backend:
        _dummy_backend.send(title, message, ticker)
        return True

    # Initialize backends if needed
    if not _backends:
        _backends = _get_default_backends()

    # Try each backend in order
    for backend in _backends:
        if not backend.is_available():
            continue

        try:
            result = backend.send(title, message, ticker)
            if result.success:
                logger.debug(f"Notification sent via {backend.name}")
                return True
            else:
                logger.debug(f"Backend {backend.name} failed: {result.error}")
        except Exception as e:
            logger.debug(f"Backend {backend.name} exception: {e}")

    logger.warning("All notification backends failed")
    return False


def send_price_alert(ticker: str, current_price: float, target_price: float, direction: str) -> bool:
    """
    Send a formatted price alert notification.

    Args:
        ticker: Stock ticker symbol
        current_price: Current price
        target_price: Target price that was crossed
        direction: "above" or "below"

    Returns:
        True if sent successfully
    """
    direction_text = "rose above" if direction == "above" else "fell below"
    title = f"📈 Price Alert: {ticker}"
    message = f"{ticker} {direction_text} ${target_price:.2f} (current: ${current_price:.2f})"
    return send_desktop_alert(title, message, ticker)


def send_percentage_alert(ticker: str, change_pct: float, period: str = "1d") -> bool:
    """
    Send a percentage change alert notification.

    Args:
        ticker: Stock ticker symbol
        change_pct: Percentage change
        period: Time period (e.g., "1d", "1w", "1m")

    Returns:
        True if sent successfully
    """
    direction = "📈" if change_pct >= 0 else "📉"
    title = f"{direction} {ticker} {period} Change: {change_pct:+.2f}%"
    message = f"{ticker} moved {change_pct:+.2f}% over {period}"
    return send_desktop_alert(title, message, ticker)


# Convenience function for watchlist alerts
def check_and_notify_watchlist(
    watchlist: dict[str, dict],
    price_fetcher: Callable[[str], float | None],
    notify: bool = True
) -> list[dict]:
    """
    Check watchlist for alert conditions and optionally send notifications.

    Args:
        watchlist: Dict of ticker -> {target_price, direction, ...}
        price_fetcher: Function to fetch current price for a ticker
        notify: Whether to send desktop notifications

    Returns:
        List of triggered alerts
    """
    triggered = []

    for ticker, config in watchlist.items():
        target = config.get("target_price")
        direction = config.get("direction")  # "above" or "below"
        enabled = config.get("enabled", True)

        if not enabled or target is None or direction is None:
            continue

        current = price_fetcher(ticker)
        if current is None:
            continue

        alert_triggered = False
        if direction == "above" and current >= target:
            alert_triggered = True
        elif direction == "below" and current <= target:
            alert_triggered = True

        if alert_triggered:
            alert_info = {
                "ticker": ticker,
                "current_price": current,
                "target_price": target,
                "direction": direction,
            }
            triggered.append(alert_info)

            if notify:
                send_price_alert(ticker, current, target, direction)

    return triggered