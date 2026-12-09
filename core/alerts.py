"""Persistent Alerts System for StockSense v0.6.

Provides price, indicator, and percent-change alerts with
configurable conditions (above, below, crosses).
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
from dataclasses import dataclass
from datetime import datetime, timezone
from enum import Enum
from pathlib import Path
from typing import Any

from utils.paths import writable_dir


class AlertType(Enum):
    """Type of alert trigger."""

    PRICE = "price"                 # Price level alert
    INDICATOR = "indicator"         # Technical indicator alert
    PERCENT_CHANGE = "percent_change"  # Percent change alert


class AlertCondition(Enum):
    """Condition for triggering an alert."""

    ABOVE = "above"           # Value goes above threshold
    BELOW = "below"           # Value goes below threshold
    CROSSES_UP = "crosses_up"     # Crosses above threshold
    CROSSES_DOWN = "crosses_down" # Crosses below threshold


class AlertStatus(Enum):
    """Current status of an alert."""

    ACTIVE = "active"       # Monitoring for trigger
    TRIGGERED = "triggered" # Alert has fired
    ACKNOWLEDGED = "acknowledged"  # User has acknowledged
    DISABLED = "disabled"   # Manually disabled


@dataclass(frozen=True, slots=True)
class Alert:
    """A single alert configuration.

    Immutable after creation. Use factory methods or replace() for modifications.
    """

    id: str
    ticker: str
    exchange: str
    company_name: str
    alert_type: AlertType
    condition: AlertCondition
    threshold: float
    indicator_name: str | None = None  # For indicator alerts (e.g., "RSI 14", "SMA 20")
    status: AlertStatus = AlertStatus.ACTIVE
    created_at: datetime = None
    triggered_at: datetime | None = None
    triggered_value: float | None = None
    notes: str = ""

    def __post_init__(self) -> None:
        if self.created_at is None:
            object.__setattr__(self, 'created_at', datetime.now(timezone.utc))
        if self.created_at.tzinfo is None:
            object.__setattr__(self, 'created_at', self.created_at.replace(tzinfo=timezone.utc))
        if self.triggered_at and self.triggered_at.tzinfo is None:
            object.__setattr__(self, 'triggered_at', self.triggered_at.replace(tzinfo=timezone.utc))

    @property
    def key(self) -> tuple[str, str, AlertType, AlertCondition, float]:
        """Unique key for deduplication (ticker, exchange, type, condition, threshold)."""
        return (self.ticker.upper(), self.exchange.upper(), self.alert_type, self.condition, self.threshold)

    def to_dict(self) -> dict[str, Any]:
        """Serialize to dictionary for JSON storage."""
        return {
            "id": self.id,
            "ticker": self.ticker,
            "exchange": self.exchange,
            "company_name": self.company_name,
            "alert_type": self.alert_type.value,
            "condition": self.condition.value,
            "threshold": self.threshold,
            "indicator_name": self.indicator_name,
            "status": self.status.value,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "triggered_value": self.triggered_value,
            "notes": self.notes,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Alert:
        """Deserialize from dictionary."""
        return cls(
            id=data["id"],
            ticker=data["ticker"],
            exchange=data["exchange"],
            company_name=data["company_name"],
            alert_type=AlertType(data["alert_type"]),
            condition=AlertCondition(data["condition"]),
            threshold=float(data["threshold"]),
            indicator_name=data.get("indicator_name"),
            status=AlertStatus(data.get("status", "active")),
            created_at=datetime.fromisoformat(data["created_at"]) if data.get("created_at") else None,
            triggered_at=datetime.fromisoformat(data["triggered_at"]) if data.get("triggered_at") else None,
            triggered_value=data.get("triggered_value"),
            notes=data.get("notes", ""),
        )

    def trigger(self, value: float) -> Alert:
        """Return a new alert with triggered status."""
        return Alert(
            id=self.id,
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            alert_type=self.alert_type,
            condition=self.condition,
            threshold=self.threshold,
            indicator_name=self.indicator_name,
            status=AlertStatus.TRIGGERED,
            created_at=self.created_at,
            triggered_at=datetime.now(timezone.utc),
            triggered_value=value,
            notes=self.notes,
        )

    def acknowledge(self) -> Alert:
        """Return a new alert with acknowledged status."""
        return Alert(
            id=self.id,
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            alert_type=self.alert_type,
            condition=self.condition,
            threshold=self.threshold,
            indicator_name=self.indicator_name,
            status=AlertStatus.ACKNOWLEDGED,
            created_at=self.created_at,
            triggered_at=self.triggered_at,
            triggered_value=self.triggered_value,
            notes=self.notes,
        )

    def disable(self) -> Alert:
        """Return a new alert with disabled status."""
        return Alert(
            id=self.id,
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            alert_type=self.alert_type,
            condition=self.condition,
            threshold=self.threshold,
            indicator_name=self.indicator_name,
            status=AlertStatus.DISABLED,
            created_at=self.created_at,
            triggered_at=self.triggered_at,
            triggered_value=self.triggered_value,
            notes=self.notes,
        )

    def enable(self) -> Alert:
        """Return a new alert with active status (reset if triggered)."""
        return Alert(
            id=self.id,
            ticker=self.ticker,
            exchange=self.exchange,
            company_name=self.company_name,
            alert_type=self.alert_type,
            condition=self.condition,
            threshold=self.threshold,
            indicator_name=self.indicator_name,
            status=AlertStatus.ACTIVE,
            created_at=self.created_at,
            triggered_at=None,
            triggered_value=None,
            notes=self.notes,
        )

    @classmethod
    def create_price_alert(
        cls,
        ticker: str,
        exchange: str,
        company_name: str,
        condition: AlertCondition,
        threshold: float,
        notes: str = "",
    ) -> Alert:
        """Factory for price alerts."""
        import uuid
        return cls(
            id=str(uuid.uuid4())[:8],
            ticker=ticker.upper(),
            exchange=exchange.upper(),
            company_name=company_name,
            alert_type=AlertType.PRICE,
            condition=condition,
            threshold=threshold,
            notes=notes,
        )

    @classmethod
    def create_indicator_alert(
        cls,
        ticker: str,
        exchange: str,
        company_name: str,
        indicator_name: str,
        condition: AlertCondition,
        threshold: float,
        notes: str = "",
    ) -> Alert:
        """Factory for technical indicator alerts."""
        import uuid
        return cls(
            id=str(uuid.uuid4())[:8],
            ticker=ticker.upper(),
            exchange=exchange.upper(),
            company_name=company_name,
            alert_type=AlertType.INDICATOR,
            condition=condition,
            threshold=threshold,
            indicator_name=indicator_name,
            notes=notes,
        )

    @classmethod
    def create_percent_change_alert(
        cls,
        ticker: str,
        exchange: str,
        company_name: str,
        condition: AlertCondition,
        threshold: float,  # Percent threshold (e.g., 5.0 for 5%)
        notes: str = "",
    ) -> Alert:
        """Factory for percent change alerts."""
        import uuid
        return cls(
            id=str(uuid.uuid4())[:8],
            ticker=ticker.upper(),
            exchange=exchange.upper(),
            company_name=company_name,
            alert_type=AlertType.PERCENT_CHANGE,
            condition=condition,
            threshold=threshold,
            notes=notes,
        )


ALERTS_DIR_NAME = "data"
ALERTS_FILE_NAME = "alerts.json"


def alerts_file() -> Path:
    """Return the path to the alerts JSON in the writable app-data dir."""
    return writable_dir(ALERTS_DIR_NAME) / ALERTS_FILE_NAME


def load_alerts(path: str | Path | None = None) -> list[Alert]:
    """Load alerts from disk.

    Returns an empty list on missing/malformed file.
    """
    json_path = Path(path) if path is not None else alerts_file()
    if not json_path.exists():
        return []

    try:
        with json_path.open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logging.exception("Alerts file could not be read; starting empty.")
        return _recover_empty(exc)

    if not isinstance(payload, dict):
        items = payload if isinstance(payload, list) else []
    else:
        items = payload.get("alerts", [])

    if not isinstance(items, list):
        return []

    alerts: list[Alert] = []
    seen: set[tuple] = set()
    for item in items:
        if not isinstance(item, dict):
            continue
        try:
            alert = Alert.from_dict(item)
        except (TypeError, AttributeError, ValueError, KeyError):
            continue
        if not (alert.ticker and alert.exchange and alert.company_name):
            continue
        if alert.exchange not in {"NSE", "BSE"}:
            continue
        if alert.key in seen:
            continue
        seen.add(alert.key)
        alerts.append(alert)

    return alerts


def save_alerts(
    alerts: list[Alert], path: str | Path | None = None
) -> None:
    """Persist alerts to disk using an atomic write.

    Deduplicates and preserves insertion order before writing.
    """
    normalized = _dedupe(alerts)
    payload = {"alerts": [alert.to_dict() for alert in normalized]}
    json_path = Path(path) if path is not None else alerts_file()
    json_path.parent.mkdir(parents=True, exist_ok=True)

    # Atomic write: create a temp file in the same directory, then rename.
    tmp_fd, tmp_name = tempfile.mkstemp(
        prefix=".alerts_", suffix=".tmp", dir=str(json_path.parent)
    )
    try:
        with os.fdopen(tmp_fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, indent=2)
            handle.write("\n")
        os.replace(tmp_name, json_path)
    except Exception:
        # Ensure temp file is removed on failure.
        try:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
        except OSError:
            pass
        raise


def add_alert(
    alert: Alert, path: str | Path | None = None
) -> list[Alert]:
    """Add an alert to the list without creating duplicates.

    Returns the resulting alert list.
    """
    alerts = load_alerts(path)
    if not any(a.key == alert.key for a in alerts):
        alerts.append(alert)
        save_alerts(alerts, path)
    return alerts


def remove_alert(
    alert: Alert, path: str | Path | None = None
) -> list[Alert]:
    """Remove an alert by matching key.

    Returns the resulting alert list.
    """
    alerts = load_alerts(path)
    remaining = [a for a in alerts if a.key != alert.key]
    if len(remaining) != len(alerts):
        save_alerts(remaining, path)
    return remaining


def remove_alert_by_id(
    alert_id: str, path: str | Path | None = None
) -> list[Alert]:
    """Remove an alert by its ID.

    Returns the resulting alert list.
    """
    alerts = load_alerts(path)
    remaining = [a for a in alerts if a.id != alert_id]
    if len(remaining) != len(alerts):
        save_alerts(remaining, path)
    return remaining


def get_alert_by_id(
    alert_id: str, alerts: list[Alert] | None = None
) -> Alert | None:
    """Find an alert by ID."""
    cache = alerts if alerts is not None else load_alerts()
    for alert in cache:
        if alert.id == alert_id:
            return alert
    return None


def update_alert(
    alert: Alert, path: str | Path | None = None
) -> list[Alert]:
    """Update an existing alert (replace by ID).

    Returns the resulting alert list.
    """
    alerts = load_alerts(path)
    updated = [alert if a.id == alert.id else a for a in alerts]
    if updated != alerts:
        save_alerts(updated, path)
    return updated


def _dedupe(alerts: list[Alert]) -> list[Alert]:
    """De-duplicate by key preserving insertion order."""
    seen: set[tuple] = set()
    result: list[Alert] = []
    for alert in alerts:
        if alert.key in seen:
            continue
        seen.add(alert.key)
        result.append(alert)
    return result


def _recover_empty(exc: Exception) -> list[Alert]:
    """Log a malformed alerts file and recover to an empty list."""
    logging.warning("Alerts JSON was malformed: %s. Starting empty.", exc)
    return []


def check_price_alerts(
    alerts: list[Alert],
    current_prices: dict[str, float],  # ticker -> current_price
) -> list[Alert]:
    """Check price alerts against current prices.

    Returns list of newly triggered alerts.
    """
    triggered = []
    for alert in alerts:
        if alert.status != AlertStatus.ACTIVE:
            continue
        if alert.alert_type != AlertType.PRICE:
            continue

        price = current_prices.get(alert.ticker.upper())
        if price is None:
            continue

        should_trigger = False
        if alert.condition == AlertCondition.ABOVE and price > alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.BELOW and price < alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.CROSSES_UP:
            # For crosses, we'd need previous price - simplified to ABOVE
            should_trigger = price > alert.threshold
        elif alert.condition == AlertCondition.CROSSES_DOWN:
            # For crosses, we'd need previous price - simplified to BELOW
            should_trigger = price < alert.threshold

        if should_trigger:
            triggered.append(alert.trigger(price))

    return triggered


def check_indicator_alerts(
    alerts: list[Alert],
    indicator_values: dict[tuple[str, str], float],  # (ticker, indicator_name) -> value
) -> list[Alert]:
    """Check indicator alerts against current indicator values.

    Returns list of newly triggered alerts.
    """
    triggered = []
    for alert in alerts:
        if alert.status != AlertStatus.ACTIVE:
            continue
        if alert.alert_type != AlertType.INDICATOR:
            continue
        if not alert.indicator_name:
            continue

        value = indicator_values.get((alert.ticker.upper(), alert.indicator_name))
        if value is None:
            continue

        should_trigger = False
        if alert.condition == AlertCondition.ABOVE and value > alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.BELOW and value < alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.CROSSES_UP:
            should_trigger = value > alert.threshold
        elif alert.condition == AlertCondition.CROSSES_DOWN:
            should_trigger = value < alert.threshold

        if should_trigger:
            triggered.append(alert.trigger(value))

    return triggered


def check_percent_change_alerts(
    alerts: list[Alert],
    percent_changes: dict[str, float],  # ticker -> percent_change
) -> list[Alert]:
    """Check percent change alerts against current percent changes.

    Returns list of newly triggered alerts.
    """
    triggered = []
    for alert in alerts:
        if alert.status != AlertStatus.ACTIVE:
            continue
        if alert.alert_type != AlertType.PERCENT_CHANGE:
            continue

        pct = percent_changes.get(alert.ticker.upper())
        if pct is None:
            continue

        should_trigger = False
        if alert.condition == AlertCondition.ABOVE and pct > alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.BELOW and pct < alert.threshold:
            should_trigger = True
        elif alert.condition == AlertCondition.CROSSES_UP:
            should_trigger = pct > alert.threshold
        elif alert.condition == AlertCondition.CROSSES_DOWN:
            should_trigger = pct < alert.threshold

        if should_trigger:
            triggered.append(alert.trigger(pct))

    return triggered


def check_all_alerts(
    alerts: list[Alert] | None = None,
    current_prices: dict[str, float] | None = None,
    indicator_values: dict[tuple[str, str], float] | None = None,
    percent_changes: dict[str, float] | None = None,
) -> list[Alert]:
    """Check all active alerts against current market data.

    Returns list of newly triggered alerts.
    """
    if alerts is None:
        alerts = load_alerts()

    all_triggered = []

    if current_prices:
        all_triggered.extend(check_price_alerts(alerts, current_prices))
    if indicator_values:
        all_triggered.extend(check_indicator_alerts(alerts, indicator_values))
    if percent_changes:
        all_triggered.extend(check_percent_change_alerts(alerts, percent_changes))

    return all_triggered


__all__ = [
    "AlertType",
    "AlertCondition",
    "AlertStatus",
    "Alert",
    "alerts_file",
    "load_alerts",
    "save_alerts",
    "add_alert",
    "remove_alert",
    "remove_alert_by_id",
    "get_alert_by_id",
    "update_alert",
    "check_price_alerts",
    "check_indicator_alerts",
    "check_percent_change_alerts",
    "check_all_alerts",
]