"""Terminal Charts for StockSense v0.4.

Provides sparklines, ASCII charts, and price history visualization
for terminal-based stock analysis.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal
from typing import Any


# Unicode characters for sparklines and charts
SPARKLINE_CHARS = "▁▂▃▄▅▆▇█"  # 8 levels
SPARKLINE_CHARS_EXTENDED = " ▁▂▃▄▅▆▇█"  # 9 levels with space for zero/negative

# Box drawing characters
BOX_HORIZONTAL = "─"
BOX_VERTICAL = "│"
BOX_TOP_LEFT = "┌"
BOX_TOP_RIGHT = "┐"
BOX_BOTTOM_LEFT = "└"
BOX_BOTTOM_RIGHT = "┘"
BOX_TEE_LEFT = "├"
BOX_TEE_RIGHT = "┤"
BOX_TEE_UP = "┴"
BOX_TEE_DOWN = "┬"
BOX_CROSS = "┼"

# Chart markers
MARKERS = {
    "dot": "●",
    "circle": "○",
    "square": "■",
    "triangle_up": "▲",
    "triangle_down": "▼",
    "diamond": "◆",
    "cross": "✚",
    "plus": "+",
    "line": "━",
    "dot_line": "·",
}


@dataclass(slots=True)
class PricePoint:
    """A single price data point."""
    timestamp: datetime
    price: float
    volume: int | None = None
    high: float | None = None
    low: float | None = None
    open: float | None = None


def generate_sparkline(
    values: list[float],
    width: int | None = None,
    chars: str = SPARKLINE_CHARS,
    color_threshold: float | None = None,
) -> str:
    """Generate a Unicode sparkline from a list of values.
    
    Args:
        values: List of numeric values
        width: Target width (None = use len(values))
        chars: Character set to use
        color_threshold: If set, values above threshold get different style
    
    Returns:
        Sparkline string
    """
    if not values:
        return ""
    
    if width is None:
        width = len(values)
    
    # Resample to target width if needed
    if len(values) != width:
        values = _resample(values, width)
    
    min_val = min(values)
    max_val = max(values)
    
    if max_val == min_val:
        # All same value - use middle character
        mid_char = chars[len(chars) // 2]
        return mid_char * width
    
    result = []
    num_levels = len(chars) - 1
    
    for i, val in enumerate(values):
        normalized = (val - min_val) / (max_val - min_val)
        idx = min(int(normalized * num_levels), num_levels)
        char = chars[idx]
        
        if color_threshold is not None and val >= color_threshold:
            # Could add color codes here if needed
            pass
        
        result.append(char)
    
    return "".join(result)


def generate_braille_sparkline(
    values: list[float],
    width: int | None = None,
    height: int = 4,
) -> str:
    """Generate a sparkline using Braille patterns for higher resolution.
    
    Each Braille character is 2x4 dots, so we get 2x resolution horizontally
    and 4x vertically.
    """
    if not values:
        return ""
    
    if width is None:
        width = len(values) // 2  # Each char = 2 columns
    
    # Resample
    if len(values) != width * 2:
        values = _resample(values, width * 2)
    
    min_val = min(values)
    max_val = max(values)
    
    if max_val == min_val:
        return "⠀" * width
    
    # Braille pattern dots (2 columns x 4 rows)
    # Dot positions: 0 3
    #              1 4
    #              2 5
    #              6 7
    BRAILLE_BASE = 0x2800
    
    result = []
    for i in range(0, len(values), 2):
        v1 = values[i]
        v2 = values[i + 1] if i + 1 < len(values) else v1
        
        # Normalize to 0-3 (4 rows)
        n1 = int((v1 - min_val) / (max_val - min_val) * 3.999) if max_val > min_val else 2
        n2 = int((v2 - min_val) / (max_val - min_val) * 3.999) if max_val > min_val else 2
        
        # Build Braille pattern
        pattern = 0
        # Left column (dots 0,1,2,6)
        for row in range(4):
            if row <= n1:
                if row == 3:
                    pattern |= 0x40  # dot 6
                else:
                    pattern |= (1 << row)  # dots 0,1,2
        
        # Right column (dots 3,4,5,7)
        for row in range(4):
            if row <= n2:
                if row == 3:
                    pattern |= 0x80  # dot 7
                else:
                    pattern |= (1 << (row + 3))  # dots 3,4,5
        
        result.append(chr(BRAILLE_BASE + pattern))
    
    return "".join(result)


def _resample(values: list[float], target_len: int) -> list[float]:
    """Resample a list to a target length using linear interpolation."""
    if not values or target_len <= 0:
        return []
    if target_len == 1:
        return [sum(values) / len(values)]
    if len(values) == target_len:
        return values[:]
    
    result = []
    step = (len(values) - 1) / (target_len - 1)
    
    for i in range(target_len):
        src_idx = i * step
        idx_low = int(src_idx)
        idx_high = min(idx_low + 1, len(values) - 1)
        frac = src_idx - idx_low
        
        if idx_low == idx_high:
            result.append(values[idx_low])
        else:
            val = values[idx_low] * (1 - frac) + values[idx_high] * frac
            result.append(val)
    
    return result


def create_ascii_chart(
    data: list[PricePoint],
    width: int = 80,
    height: int = 20,
    show_volume: bool = False,
    title: str = "",
    y_label: str = "Price",
) -> str:
    """Create an ASCII chart from price data.
    
    Args:
        data: List of PricePoint objects
        width: Chart width in characters
        height: Chart height in lines
        show_volume: Whether to show volume bars at bottom
        title: Chart title
        y_label: Y-axis label
    
    Returns:
        Multi-line ASCII chart string
    """
    if not data:
        return "No data available"
    
    prices = [p.price for p in data]
    min_price = min(prices)
    max_price = max(prices)
    
    # Add padding
    price_range = max_price - min_price
    if price_range == 0:
        price_range = max_price * 0.01 or 1
    padding = price_range * 0.05
    min_price -= padding
    max_price += padding
    
    # Volume data
    volumes = [p.volume for p in data if p.volume is not None]
    max_volume = max(volumes) if volumes else 1
    
    # Calculate chart area
    chart_height = height - (3 if show_volume else 2) - (1 if title else 0)
    chart_width = width - 12  # Leave room for Y-axis labels
    
    # Build Y-axis labels
    y_labels = []
    for i in range(chart_height + 1):
        val = max_price - (i / chart_height) * (max_price - min_price)
        if val >= 1000:
            label = f"{val/1000:.1f}K"
        elif val >= 100:
            label = f"{val:.0f}"
        else:
            label = f"{val:.2f}"
        y_labels.append(f"{label:>8}")
    
    # Create the grid
    grid = [[" " for _ in range(chart_width)] for _ in range(chart_height)]
    
    # Plot price line
    for i, price in enumerate(prices):
        x = int((i / (len(prices) - 1)) * (chart_width - 1)) if len(prices) > 1 else 0
        y = int(((max_price - price) / (max_price - min_price)) * (chart_height - 1))
        y = max(0, min(chart_height - 1, y))
        
        if 0 <= x < chart_width and 0 <= y < chart_height:
            # Use different chars for direction
            if i > 0:
                prev_price = prices[i - 1]
                if price > prev_price:
                    grid[y][x] = "╱"  # up
                elif price < prev_price:
                    grid[y][x] = "╲"  # down
                else:
                    grid[y][x] = "─"  # flat
            else:
                grid[y][x] = "●"
    
    # Plot volume bars if requested
    volume_rows = []
    if show_volume and volumes:
        vol_height = 3
        vol_grid = [[" " for _ in range(chart_width)] for _ in range(vol_height)]
        
        for i, vol in enumerate(volumes):
            if vol is None:
                continue
            x = int((i / (len(volumes) - 1)) * (chart_width - 1)) if len(volumes) > 1 else 0
            bar_h = int((vol / max_volume) * (vol_height - 1)) if max_volume > 0 else 0
            
            for h in range(bar_h + 1):
                y = vol_height - 1 - h
                if 0 <= y < vol_height and 0 <= x < chart_width:
                    vol_grid[y][x] = "█"
        
        for row in vol_grid:
            volume_rows.append("".join(row))
    
    # Build output
    lines = []
    
    if title:
        lines.append(f"{title:^{width}}")
    
    # Top border
    lines.append(f"{'':>8} {BOX_TOP_LEFT}{BOX_HORIZONTAL * chart_width}{BOX_TOP_RIGHT}")
    
    # Chart rows with Y-axis labels
    for i in range(chart_height):
        row_str = "".join(grid[i])
        lines.append(f"{y_labels[i]} {BOX_VERTICAL}{row_str}{BOX_VERTICAL}")
    
    # Bottom border with X-axis
    lines.append(f"{'':>8} {BOX_BOTTOM_LEFT}{BOX_HORIZONTAL * chart_width}{BOX_BOTTOM_RIGHT}")
    
    # X-axis labels (dates)
    if len(data) > 1:
        x_labels = [""] * chart_width
        num_labels = min(6, len(data))
        for i in range(num_labels):
            idx = int(i * (len(data) - 1) / (num_labels - 1))
            x_pos = int((idx / (len(prices) - 1)) * (chart_width - 1))
            date_str = data[idx].timestamp.strftime("%m/%d")
            # Center the label
            start = max(0, x_pos - len(date_str) // 2)
            for j, ch in enumerate(date_str):
                if start + j < chart_width:
                    x_labels[start + j] = ch
        
        label_line = " " * 10 + "".join(x_labels)
        lines.append(label_line)
    
    # Volume rows
    for vol_row in volume_rows:
        lines.append(f"{'':>8} {BOX_VERTICAL}{vol_row}{BOX_VERTICAL}")
    
    if volume_rows:
        lines.append(f"{'':>8} {BOX_BOTTOM_LEFT}{BOX_HORIZONTAL * chart_width}{BOX_BOTTOM_RIGHT}")
    
    return "\n".join(lines)


def create_price_comparison_chart(
    series: dict[str, list[float]],
    width: int = 80,
    height: int = 15,
    title: str = "",
    normalize: bool = True,
) -> str:
    """Create a multi-series comparison chart.
    
    Args:
        series: Dict of name -> list of values
        width: Chart width
        height: Chart height
        title: Chart title
        normalize: If True, normalize all series to 0-100% for comparison
    
    Returns:
        Multi-line ASCII chart
    """
    if not series:
        return "No data"
    
    # Normalize if requested
    if normalize:
        normalized = {}
        for name, values in series.items():
            if not values:
                normalized[name] = []
                continue
            base = values[0]
            if base != 0:
                normalized[name] = [(v / base - 1) * 100 for v in values]
            else:
                normalized[name] = [0] * len(values)
        series = normalized
    
    # Find global min/max
    all_values = [v for vals in series.values() for v in vals]
    if not all_values:
        return "No data"
    
    min_val = min(all_values)
    max_val = max(all_values)
    
    if max_val == min_val:
        min_val -= 1
        max_val += 1
    
    chart_width = width - 15
    chart_height = height - 3
    
    # Create grid
    grid = [[" " for _ in range(chart_width)] for _ in range(chart_height)]
    
    # Plot each series
    markers = list(MARKERS.values())
    for si, (name, values) in enumerate(series.items()):
        if not values:
            continue
        marker = markers[si % len(markers)]
        
        for i, val in enumerate(values):
            x = int((i / (len(values) - 1)) * (chart_width - 1)) if len(values) > 1 else 0
            y = int(((max_val - val) / (max_val - min_val)) * (chart_height - 1))
            y = max(0, min(chart_height - 1, y))
            
            if 0 <= x < chart_width and 0 <= y < chart_height:
                if grid[y][x] == " ":
                    grid[y][x] = marker
                else:
                    grid[y][x] = "┼"  # crossing
    
    # Y-axis labels
    lines = []
    if title:
        lines.append(f"{title:^{width}}")
    
    for i in range(chart_height):
        val = max_val - (i / chart_height) * (max_val - min_val)
        if normalize:
            label = f"{val:>+7.1f}%"
        else:
            label = f"{val:>8.2f}"
        row_str = "".join(grid[i])
        lines.append(f"{label} {BOX_VERTICAL}{row_str}{BOX_VERTICAL}")
    
    lines.append(f"{'':>9} {BOX_BOTTOM_LEFT}{BOX_HORIZONTAL * chart_width}{BOX_BOTTOM_RIGHT}")
    
    # Legend
    legend_parts = []
    for si, name in enumerate(series.keys()):
        marker = markers[si % len(markers)]
        legend_parts.append(f"{marker} {name}")
    lines.append("Legend: " + "  ".join(legend_parts))
    
    return "\n".join(lines)


def create_candlestick_chart(
    data: list[PricePoint],
    width: int = 80,
    height: int = 20,
    title: str = "",
) -> str:
    """Create an ASCII candlestick chart (OHLC).
    
    Requires high, low, open prices in PricePoint.
    """
    if not data:
        return "No data"
    
    # Check if we have OHLC data
    has_ohlc = all(p.high is not None and p.low is not None and p.open is not None for p in data)
    if not has_ohlc:
        return create_ascii_chart(data, width, height, title=title)
    
    # Find price range
    all_highs = [p.high for p in data]
    all_lows = [p.low for p in data]
    max_price = max(all_highs)
    min_price = min(all_lows)
    
    price_range = max_price - min_price
    if price_range == 0:
        price_range = max_price * 0.01 or 1
    padding = price_range * 0.05
    min_price -= padding
    max_price += padding
    
    chart_width = width - 12
    chart_height = height - 3
    
    grid = [[" " for _ in range(chart_width)] for _ in range(chart_height)]
    
    for i, point in enumerate(data):
        x = int((i / (len(data) - 1)) * (chart_width - 1)) if len(data) > 1 else 0
        
        high_y = int(((max_price - point.high) / (max_price - min_price)) * (chart_height - 1))
        low_y = int(((max_price - point.low) / (max_price - min_price)) * (chart_height - 1))
        open_y = int(((max_price - point.open) / (max_price - min_price)) * (chart_height - 1))
        close_y = int(((max_price - point.price) / (max_price - min_price)) * (chart_height - 1))
        
        high_y = max(0, min(chart_height - 1, high_y))
        low_y = max(0, min(chart_height - 1, low_y))
        open_y = max(0, min(chart_height - 1, open_y))
        close_y = max(0, min(chart_height - 1, close_y))
        
        # Draw wick (high-low line)
        for y in range(high_y, low_y + 1):
            if 0 <= y < chart_height:
                grid[y][x] = "│"
        
        # Draw body (open-close)
        is_green = point.price >= point.open
        body_top = min(open_y, close_y)
        body_bottom = max(open_y, close_y)
        
        for y in range(body_top, body_bottom + 1):
            if 0 <= y < chart_height:
                if grid[y][x] == "│":
                    grid[y][x] = "┼"
                else:
                    grid[y][x] = "█" if is_green else "░"
    
    # Build output
    lines = []
    if title:
        lines.append(f"{title:^{width}}")
    
    for i in range(chart_height):
        val = max_price - (i / chart_height) * (max_price - min_price)
        label = f"{val:>8.2f}"
        row_str = "".join(grid[i])
        lines.append(f"{label} {BOX_VERTICAL}{row_str}{BOX_VERTICAL}")
    
    lines.append(f"{'':>9} {BOX_BOTTOM_LEFT}{BOX_HORIZONTAL * chart_width}{BOX_BOTTOM_RIGHT}")
    
    return "\n".join(lines)


def format_price_change(current: float, previous: float, show_pct: bool = True) -> str:
    """Format price change with color indicators."""
    if previous == 0:
        return f"{current:.2f}"
    
    change = current - previous
    pct = (change / previous) * 100
    
    if change > 0:
        sign = "▲"
        color = "green"
    elif change < 0:
        sign = "▼"
        color = "red"
    else:
        sign = "■"
        color = "yellow"
    
    if show_pct:
        return f"[{color}]{current:.2f} {sign} {change:+.2f} ({pct:+.2f}%)[/{color}]"
    return f"[{color}]{current:.2f} {sign} {change:+.2f}[/{color}]"


def create_mini_chart(
    values: list[float],
    width: int = 40,
    height: int = 8,
    current_price: float | None = None,
) -> str:
    """Create a compact mini chart for inline display."""
    if not values:
        return ""
    
    # Simple line chart using Braille
    spark = generate_braille_sparkline(values, width=width // 2)
    
    lines = [spark]
    
    if current_price is not None:
        lines.append(f"Current: {current_price:.2f}")
    
    return "\n".join(lines)


def print_sparkline_test():
    """Test function for sparkline generation."""
    import random
    
    # Generate test data
    base = 100
    values = [base]
    for _ in range(50):
        change = random.uniform(-2, 2)
        base = max(1, base + change)
        values.append(base)
    
    print("Standard sparkline:")
    print(generate_sparkline(values, width=60))
    print()
    
    print("Braille sparkline (higher res):")
    print(generate_braille_sparkline(values, width=30))
    print()
    
    # Test with price points
    from datetime import datetime, timedelta
    points = []
    for i, v in enumerate(values):
        points.append(PricePoint(
            timestamp=datetime.now() - timedelta(days=50-i),
            price=v,
            volume=random.randint(1000000, 10000000),
            high=v + random.uniform(0, 1),
            low=v - random.uniform(0, 1),
            open=v - random.uniform(-0.5, 0.5),
        ))
    
    print("ASCII Chart:")
    print(create_ascii_chart(points, width=80, height=15, show_volume=True, title="TEST STOCK"))
    print()
    
    print("Candlestick Chart:")
    print(create_candlestick_chart(points, width=80, height=15, title="TEST STOCK (OHLC)"))
    print()


if __name__ == "__main__":
    print_sparkline_test()