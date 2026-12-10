"""
Unit tests for the notifier module.

Tests the cross-platform desktop notification dispatcher with mockable backend.
"""

from __future__ import annotations

import pytest

from core.notifier import (
    NotificationResult,
    NotificationBackend,
    WindowsToastBackend,
    PlyerBackend,
    DummyBackend,
    send_desktop_alert,
    send_price_alert,
    send_percentage_alert,
    check_and_notify_watchlist,
    enable_dry_run,
    disable_dry_run,
    get_sent_notifications,
    clear_sent_notifications,
    set_notification_callback,
)


# ==================== Test Backend Implementations ====================

class MockBackend(NotificationBackend):
    """Mock backend for testing."""

    def __init__(self, should_succeed: bool = True, error: str | None = None):
        self.should_succeed = should_succeed
        self.error = error
        self.sent_notifications: list[tuple[str, str, str | None]] = []

    @property
    def name(self) -> str:
        return "mock"

    def is_available(self) -> bool:
        return True

    def send(self, title: str, message: str, ticker: str | None = None) -> NotificationResult:
        self.sent_notifications.append((title, message, ticker))
        if self.should_succeed:
            return NotificationResult(success=True, backend=self.name)
        else:
            return NotificationResult(success=False, backend=self.name, error=self.error or "Mock error")


# ==================== Fixtures ====================

@pytest.fixture(autouse=True)
def reset_notifier_state():
    """Reset notifier global state before each test."""
    disable_dry_run()
    clear_sent_notifications()
    set_notification_callback(None)
    yield
    disable_dry_run()
    clear_sent_notifications()
    set_notification_callback(None)


# ==================== DummyBackend Tests ====================

class TestDummyBackend:
    """Tests for DummyBackend."""

    def test_dummy_backend_records_notifications(self):
        """Test that dummy backend records sent notifications."""
        backend = DummyBackend()
        
        result = backend.send("Test Title", "Test Message", "AAPL")
        
        assert result.success is True
        assert result.backend == "dummy"
        assert len(backend.sent_notifications) == 1
        assert backend.sent_notifications[0] == ("Test Title", "Test Message", "AAPL")

    def test_dummy_backend_with_callback(self):
        """Test dummy backend calls callback."""
        received = []
        
        def callback(title: str, message: str, ticker: str | None):
            received.append((title, message, ticker))
        
        backend = DummyBackend(callback=callback)
        backend.send("Title", "Message", "TSLA")
        
        assert len(received) == 1
        assert received[0] == ("Title", "Message", "TSLA")

    def test_dummy_backend_is_available(self):
        """Test dummy backend is always available."""
        backend = DummyBackend()
        assert backend.is_available() is True


# ==================== MockBackend Tests ====================

class TestMockBackend:
    """Tests for MockBackend."""

    def test_mock_backend_success(self):
        """Test mock backend success case."""
        backend = MockBackend(should_succeed=True)
        
        result = backend.send("Title", "Message", "AAPL")
        
        assert result.success is True
        assert result.backend == "mock"
        assert len(backend.sent_notifications) == 1

    def test_mock_backend_failure(self):
        """Test mock backend failure case."""
        backend = MockBackend(should_succeed=False, error="Test error")
        
        result = backend.send("Title", "Message", "AAPL")
        
        assert result.success is False
        assert result.backend == "mock"
        assert result.error == "Test error"

    def test_mock_backend_is_available(self):
        """Test mock backend availability."""
        backend = MockBackend()
        assert backend.is_available() is True


# ==================== Dry-run Mode Tests ====================

class TestDryRunMode:
    """Tests for dry-run mode."""

    def test_enable_dry_run(self):
        """Test enabling dry-run mode."""
        enable_dry_run()
        
        result = send_desktop_alert("Title", "Message", "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert len(notifications) == 1
        assert notifications[0] == ("Title", "Message", "AAPL")

    def test_disable_dry_run(self):
        """Test disabling dry-run mode."""
        enable_dry_run()
        send_desktop_alert("Title", "Message", "AAPL")
        
        disable_dry_run()
        
        # Should not record in dry-run mode after disable
        result = send_desktop_alert("Title2", "Message2", "MSFT")
        # Result depends on actual backends, but dry-run recording should be disabled
        notifications = get_sent_notifications()
        assert len(notifications) == 1  # Only the first one

    def test_clear_sent_notifications(self):
        """Test clearing sent notifications."""
        enable_dry_run()
        send_desktop_alert("Title", "Message", "AAPL")
        send_desktop_alert("Title2", "Message2", "MSFT")
        
        assert len(get_sent_notifications()) == 2
        
        clear_sent_notifications()
        
        assert len(get_sent_notifications()) == 0

    def test_dry_run_with_callback(self):
        """Test dry-run mode with callback."""
        received = []
        
        def callback(title: str, message: str, ticker: str | None):
            received.append((title, message, ticker))
        
        enable_dry_run(callback=callback)
        send_desktop_alert("Title", "Message", "AAPL")
        
        assert len(received) == 1
        assert received[0] == ("Title", "Message", "AAPL")


# ==================== send_desktop_alert Tests ====================

class TestSendDesktopAlert:
    """Tests for send_desktop_alert function."""

    def test_send_desktop_alert_basic(self):
        """Test basic send_desktop_alert in dry-run mode."""
        enable_dry_run()
        
        result = send_desktop_alert("Test Alert", "Test message body", "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert len(notifications) == 1
        assert notifications[0] == ("Test Alert", "Test message body", "AAPL")

    def test_send_desktop_alert_without_ticker(self):
        """Test send_desktop_alert without ticker."""
        enable_dry_run()
        
        result = send_desktop_alert("Test Alert", "Test message body")
        
        assert result is True
        notifications = get_sent_notifications()
        assert notifications[0][2] is None  # ticker should be None

    def test_send_desktop_alert_special_characters(self):
        """Test send_desktop_alert with special characters."""
        enable_dry_run()
        
        result = send_desktop_alert("Alert: $AAPL", "Price > $150 & volume high!", "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert notifications[0][0] == "Alert: $AAPL"
        assert notifications[0][1] == "Price > $150 & volume high!"


# ==================== send_price_alert Tests ====================

class TestSendPriceAlert:
    """Tests for send_price_alert function."""

    def test_send_price_alert_above(self):
        """Test price alert for 'above' direction."""
        enable_dry_run()
        
        result = send_price_alert("AAPL", 175.50, 175.00, "above")
        
        assert result is True
        notifications = get_sent_notifications()
        assert len(notifications) == 1
        title, message, ticker = notifications[0]
        assert ticker == "AAPL"
        assert "rose above" in message
        assert "175.00" in message
        assert "175.50" in message

    def test_send_price_alert_below(self):
        """Test price alert for 'below' direction."""
        enable_dry_run()
        
        result = send_price_alert("TSLA", 240.00, 250.00, "below")
        
        assert result is True
        notifications = get_sent_notifications()
        title, message, ticker = notifications[0]
        assert ticker == "TSLA"
        assert "fell below" in message
        assert "250.00" in message
        assert "240.00" in message


# ==================== send_percentage_alert Tests ====================

class TestSendPercentageAlert:
    """Tests for send_percentage_alert function."""

    def test_send_percentage_alert_positive(self):
        """Test percentage alert for positive change."""
        enable_dry_run()
        
        result = send_percentage_alert("NVDA", 5.25, "1d")
        
        assert result is True
        notifications = get_sent_notifications()
        title, message, ticker = notifications[0]
        assert ticker == "NVDA"
        assert "+5.25%" in title or "5.25%" in title
        assert "5.25%" in message

    def test_send_percentage_alert_negative(self):
        """Test percentage alert for negative change."""
        enable_dry_run()
        
        result = send_percentage_alert("META", -3.50, "1w")
        
        assert result is True
        notifications = get_sent_notifications()
        title, message, ticker = notifications[0]
        assert ticker == "META"
        assert "-3.50%" in title
        assert "1w" in message


# ==================== check_and_notify_watchlist Tests ====================

class TestCheckAndNotifyWatchlist:
    """Tests for check_and_notify_watchlist function."""

    def test_check_watchlist_triggered_above(self):
        """Test watchlist check with triggered 'above' alert."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 180.00  # Above target
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 1
        assert triggered[0]["ticker"] == "AAPL"
        assert triggered[0]["current_price"] == 180.00
        assert triggered[0]["target_price"] == 175.00
        assert triggered[0]["direction"] == "above"
        
        # Check notification was sent
        notifications = get_sent_notifications()
        assert len(notifications) == 1

    def test_check_watchlist_triggered_below(self):
        """Test watchlist check with triggered 'below' alert."""
        enable_dry_run()
        
        watchlist = {
            "TSLA": {"target_price": 250.00, "direction": "below", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 240.00  # Below target
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 1
        assert triggered[0]["direction"] == "below"
        assert triggered[0]["current_price"] == 240.00

    def test_check_watchlist_not_triggered(self):
        """Test watchlist check with no triggered alerts."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 170.00  # Below target (not triggered for 'above')
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 0
        assert len(get_sent_notifications()) == 0

    def test_check_watchlist_disabled_alert(self):
        """Test watchlist check ignores disabled alerts."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": False},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 180.00
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 0

    def test_check_watchlist_missing_target_or_direction(self):
        """Test watchlist check skips incomplete alerts."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "enabled": True},  # Missing direction
            "MSFT": {"direction": "above", "enabled": True},    # Missing target_price
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 180.00
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 0

    def test_check_watchlist_price_fetcher_returns_none(self):
        """Test watchlist check handles None from price fetcher."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return None  # Simulate fetch failure
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        assert len(triggered) == 0

    def test_check_watchlist_notify_false(self):
        """Test watchlist check with notify=False."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            return 180.00
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=False)
        
        assert len(triggered) == 1
        assert len(get_sent_notifications()) == 0  # No notification sent

    def test_check_watchlist_multiple_tickers(self):
        """Test watchlist check with multiple tickers."""
        enable_dry_run()
        
        watchlist = {
            "AAPL": {"target_price": 175.00, "direction": "above", "enabled": True},
            "MSFT": {"target_price": 400.00, "direction": "below", "enabled": True},
            "TSLA": {"target_price": 250.00, "direction": "above", "enabled": True},
        }
        
        def price_fetcher(ticker: str) -> float | None:
            prices = {"AAPL": 180.00, "MSFT": 390.00, "TSLA": 240.00}
            return prices.get(ticker)
        
        triggered = check_and_notify_watchlist(watchlist, price_fetcher, notify=True)
        
        # AAPL: 180 > 175 (above) - TRIGGERED
        # MSFT: 390 < 400 (below) - TRIGGERED
        # TSLA: 240 < 250 (above) - NOT triggered
        assert len(triggered) == 2
        tickers = {t["ticker"] for t in triggered}
        assert tickers == {"AAPL", "MSFT"}
        assert len(get_sent_notifications()) == 2


# ==================== NotificationBackend Base Tests ====================

class TestNotificationBackend:
    """Tests for NotificationBackend abstract base class."""

    def test_abstract_methods(self):
        """Test that abstract methods must be implemented."""
        with pytest.raises(TypeError):
            NotificationBackend()  # type: ignore


# ==================== WindowsToastBackend Tests ====================

class TestWindowsToastBackend:
    """Tests for WindowsToastBackend."""

    def test_is_available_on_windows(self, monkeypatch):
        """Test WindowsToastBackend availability on Windows."""
        monkeypatch.setattr("platform.system", lambda: "Windows")
        backend = WindowsToastBackend()
        assert backend.is_available() is True

    def test_is_available_on_non_windows(self, monkeypatch):
        """Test WindowsToastBackend availability on non-Windows."""
        monkeypatch.setattr("platform.system", lambda: "Linux")
        backend = WindowsToastBackend()
        assert backend.is_available() is False

    def test_name_property(self):
        """Test backend name."""
        backend = WindowsToastBackend()
        assert backend.name == "windows_toast"


# ==================== PlyerBackend Tests ====================

class TestPlyerBackend:
    """Tests for PlyerBackend."""

    def test_is_available_without_plyer(self, monkeypatch):
        """Test PlyerBackend availability when plyer not installed."""
        # Mock import to fail
        def mock_import(name, *args, **kwargs):
            if name == "plyer":
                raise ImportError("No module named 'plyer'")
            return __import__(name, *args, **kwargs)
        
        monkeypatch.setattr("builtins.__import__", mock_import)
        
        backend = PlyerBackend()
        assert backend.is_available() is False

    def test_name_property(self):
        """Test backend name."""
        backend = PlyerBackend()
        assert backend.name == "plyer"


# ==================== set_notification_callback Tests ====================

class TestNotificationCallback:
    """Tests for set_notification_callback."""

    def test_callback_called_on_send(self):
        """Test callback is called when notification sent."""
        received = []
        
        def callback(title: str, message: str, ticker: str | None):
            received.append((title, message, ticker))
        
        set_notification_callback(callback)
        enable_dry_run()
        
        send_desktop_alert("Title", "Message", "AAPL")
        
        assert len(received) == 1
        assert received[0] == ("Title", "Message", "AAPL")

    def test_callback_cleared(self):
        """Test callback can be cleared."""
        received = []
        
        def callback(title: str, message: str, ticker: str | None):
            received.append((title, message, ticker))
        
        set_notification_callback(callback)
        enable_dry_run()
        send_desktop_alert("Title1", "Message1", "AAPL")
        
        set_notification_callback(None)
        send_desktop_alert("Title2", "Message2", "MSFT")
        
        assert len(received) == 1
        assert received[0][0] == "Title1"


# ==================== Edge Cases ====================

class TestEdgeCases:
    """Edge case tests."""

    def test_empty_title_and_message(self):
        """Test sending notification with empty strings."""
        enable_dry_run()
        
        result = send_desktop_alert("", "", "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert notifications[0] == ("", "", "AAPL")

    def test_very_long_message(self):
        """Test sending notification with very long message."""
        enable_dry_run()
        
        long_message = "x" * 10000
        result = send_desktop_alert("Title", long_message, "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert notifications[0][1] == long_message

    def test_unicode_characters(self):
        """Test sending notification with unicode characters."""
        enable_dry_run()
        
        result = send_desktop_alert("📈 Alert", "AAPL 🚀 to the moon! 🌙", "AAPL")
        
        assert result is True
        notifications = get_sent_notifications()
        assert "🚀" in notifications[0][1]
        assert "🌙" in notifications[0][1]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])