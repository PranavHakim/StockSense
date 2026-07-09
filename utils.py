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
    """Format currency using Indian numbering."""

    number = to_float(value)

    if number is None:
        return "N/A"

    symbol = "₹" if currency == "INR" else f"{currency} "

    return f"{symbol}{format_indian_number(number)}"


def format_large_number(value: Any) -> str:
    """Format market-cap style values using Indian numbering."""

    number = to_float(value)

    if number is None:
        return "N/A"

    abs_number = abs(number)

    # 1 Lakh Crore = 1,000,000,000,000
    if abs_number >= 1_000_000_000_000:
        return f"₹{number / 1_000_000_000_000:.2f} Lakh Cr"

    # 1 Crore = 10,000,000
    if abs_number >= 10_000_000:
        crores = number / 10_000_000
        return f"₹{format_indian_number(crores)} Cr"

    # 1 Lakh = 100,000
    if abs_number >= 100_000:
        lakhs = number / 100_000
        return f"₹{format_indian_number(lakhs)} Lakh"

    return f"₹{format_indian_number(number)}"


def format_percent(value: Any) -> str:
    """Format percentage values."""

    number = to_float(value)

    if number is None:
        return "N/A"

    if number > 0:
        return f"+{number:.2f}%"

    return f"{number:.2f}%"


def format_plain_number(value: Any) -> str:
    """Format whole numbers using Indian commas."""

    number = to_float(value)

    if number is None:
        return "N/A"

    return format_indian_number(int(number))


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

def format_indian_number(value: int | float | None) -> str:
    """Format numbers using the Indian numbering system."""

    if value is None:
        return "N/A"

    negative = value < 0
    value = abs(value)

    if isinstance(value, float):
        integer, decimal = f"{value:.2f}".split(".")
    else:
        integer = str(int(value))
        decimal = ""

    if len(integer) <= 3:
        result = integer
    else:
        last3 = integer[-3:]
        rest = integer[:-3]

        groups: list[str] = []

        while len(rest) > 2:
            groups.insert(0, rest[-2:])
            rest = rest[:-2]

        if rest:
            groups.insert(0, rest)

        result = ",".join(groups + [last3])

    if decimal:
        result += "." + decimal

    if negative:
        result = "-" + result

    return result