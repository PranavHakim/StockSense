"""StockSense brand logo rendering.

Provides the canonical StockSense logo with exact brand palette colors.
Used by both the startup splash screen and the main menu header.
"""

from __future__ import annotations

from rich.text import Text


# ----------------------------------------------------------------------
# StockSense Brand Colors (exact hex palette)
# ----------------------------------------------------------------------
BRAND_NAVY = "#0B1320"      # Deep Navy background reference
BRAND_ORANGE = "#FF8A00"    # Brand Orange - second 'S', arrow, tagline dots
BRAND_CYAN = "#00E5FF"      # Electric Cyan - first 'S', RESEARCH., tagline bullets
BRAND_TEAL = "#00BFAE"      # Teal - ascending chart bars
BRAND_WHITE = "#F5F7FA"     # Off-White - magnifying glass, STOCK wordmark, INVEST WISELY.


# ----------------------------------------------------------------------
# StockSense ASCII LOGO (terminal) - shared render helper
# ----------------------------------------------------------------------
# The logo consists of:
#   1. Magnifying glass at bottom-left (BRAND_WHITE)
#   2. Intertwined SS mark: left 'S' in BRAND_CYAN, right 'S' in BRAND_ORANGE
#   3. Ascending teal bars with dashed trendline on right (BRAND_TEAL)
#   4. Top-right arrow in BRAND_ORANGE
#   5. Wordmark below: 'S  T  O  C  K' in BRAND_WHITE + 'S  E  N  S  E' in BRAND_CYAN
#   6. Tagline: '• RESEARCH.  ANALYZE.  INVEST WISELY. •' with per-segment colors
#
# Pure ASCII, ~72 cols wide, Windows-safe.
# ----------------------------------------------------------------------
SPLASH_MARK_LINES = [
    "    #########   ########   ########     ",
    "   #########  ####   ########   ####   ",
    "   ######## ## ### ########## ### ##   ",
    "   ######## ### #  ####  #### #  ###   ",
    "   ######## ##     ##########     ##   ",
    "   ########################## ########  ",
    "    #################################  ",
    "      /                         ^     ",
    "     | O          __---___----_/      ",
    "      \\__  _----'           \\_--'    ",
    "        \\__| |  | | | | | |           ",
    "          \\||_ ||_||_||_||            ",
]

# Wordmark lines (without color) - used for plain-text fallback
SPLASH_WORDMARK_LINES = [
    "S  T  O  C  K",
    "S  E  N  S  E",
]

# Tagline segments: (text, color)
TAGLINE_SEGMENTS = [
    ("• ", BRAND_CYAN),
    ("RESEARCH.", BRAND_CYAN),
    ("  ", BRAND_WHITE),
    ("ANALYZE.", BRAND_ORANGE),
    ("  ", BRAND_WHITE),
    ("INVEST WISELY.", BRAND_WHITE),
    (" •", BRAND_CYAN),
]


def render_logo(use_color: bool = True) -> Text:
    """Render the StockSense logo as a Rich Text object.

    This is the SINGLE canonical logo renderer used by both the startup
    splash screen and the main menu header. It returns a Rich Text with
    per-character/segment colors applied according to the brand palette.

    Args:
        use_color: If True, apply brand colors. If False, return plain text
                   for narrow terminals or plain-text fallback.

    Returns:
        A Rich Text object containing the complete logo (mark + wordmark + tagline).
    """
    result = Text()

    if use_color:
        # Build the colored SS mark line by line
        for i, line in enumerate(SPLASH_MARK_LINES):
            # Color logic:
            # - The intertwined SS uses BRAND_CYAN for the first S (roughly left half)
            #   and BRAND_ORANGE for the second S (right half).
            # - The magnifying glass (bottom 4 lines, index 8-11) uses BRAND_WHITE.
            # - The chart bars (lines with | and ||) use BRAND_TEAL.
            # - The arrow (^) uses BRAND_ORANGE.

            line_text = Text()

            # Determine which region this line belongs to
            if i >= 8:  # Magnifying glass area (lines 8-11, 0-indexed)
                line_text.append(line, style=BRAND_WHITE)
            else:
                # SS mark area - split at roughly column 20
                left_part = line[:20]
                right_part = line[20:]
                line_text.append(left_part, style=BRAND_CYAN)
                # Right part contains second S and chart bars
                # Further split: chart bars (|, ||) in BRAND_TEAL, arrow (^) in BRAND_ORANGE
                for char in right_part:
                    if char in '|\\':
                        line_text.append(char, style=BRAND_TEAL)
                    elif char == '^':
                        line_text.append(char, style=BRAND_ORANGE)
                    elif char in '#':
                        # Second S area
                        line_text.append(char, style=BRAND_ORANGE)
                    else:
                        line_text.append(char, style=BRAND_ORANGE)

            result.append(line_text)
            if i < len(SPLASH_MARK_LINES) - 1:
                result.append("\n")

        # Wordmark
        result.append("\n")
        result.append("S  T  O  C  K", style=BRAND_WHITE)
        result.append("\n")
        result.append("S  E  N  S  E", style=BRAND_CYAN)

        # Tagline
        result.append("\n")
        for text, color in TAGLINE_SEGMENTS:
            result.append(text, style=color)
    else:
        # Plain-text fallback (no colors)
        for i, line in enumerate(SPLASH_MARK_LINES):
            result.append(line)
            if i < len(SPLASH_MARK_LINES) - 1:
                result.append("\n")
        result.append("\n")
        result.append("S  T  O  C  K\n")
        result.append("S  E  N  S  E\n")
        for text, _ in TAGLINE_SEGMENTS:
            result.append(text)

    return result


# Legacy constants kept for backward compatibility (tests may reference them)
SPLASH_MARK = "\n".join(SPLASH_MARK_LINES)
SPLASH_WORDMARK = "\n".join(SPLASH_WORDMARK_LINES)