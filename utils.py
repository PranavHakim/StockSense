"""Utility helpers for StockSense."""

from __future__ import annotations

import re
from datetime import datetime
from typing import Any


def normalize_indian_ticker(user_input: str) -> str:
    """Return a Yahoo Finance ticker for an Indian NSE-listed stock.

    Examples:
        Reliance -> RELIANCE.NS
        tcs -> TCS.NS
        INFY.NS -> INFY.NS
    """
    cleaned = user_input.strip().upper()
    cleaned = re.sub(r"[^A-Z0-9.^-]", "", cleaned)

    if not cleaned:
        return ""

    if cleaned.endswith(".NS") or cleaned.endswith(".BO"):
        return cleaned

    return f"{cleaned}.NS"


def format_currency(value: Any, currency: str = "INR") -> str:
    """Format a currency value safely."""
    number = to_float(value)
    if number is None:
        return "N/A"
    symbol = "Rs. " if currency == "INR" else f"{currency} "
    return f"{symbol}{number:,.2f}"


def format_large_number(value: Any) -> str:
    """Format large values such as market cap in an Indian-friendly style."""
    number = to_float(value)
    if number is None:
        return "N/A"

    abs_number = abs(number)
    if abs_number >= 10_000_000:
        return f"Rs. {number / 10_000_000:,.2f} Cr"
    if abs_number >= 100_000:
        return f"Rs. {number / 100_000:,.2f} L"
    return f"Rs. {number:,.2f}"


def format_percent(value: Any) -> str:
    """Format a percentage value safely."""
    number = to_float(value)
    if number is None:
        return "N/A"
    sign = "+" if number > 0 else ""
    return f"{sign}{number:.2f}%"


def format_plain_number(value: Any) -> str:
    """Format an integer-like number safely."""
    number = to_float(value)
    if number is None:
        return "N/A"
    return f"{number:,.0f}"


def timestamp_for_filename() -> str:
    """Return a timestamp suitable for export filenames."""
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def to_float(value: Any) -> float | None:
    """Convert a value to float, returning None when not possible."""
    if value is None:
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None
