"""Brand ASCII logo renderer for StockSense terminal screens."""

from __future__ import annotations

from rich.text import Text

BRAND_NAVY = "#0B1320"
BRAND_ORANGE = "#FF8A00"
BRAND_CYAN = "#00E5FF"
BRAND_TEAL = "#00BFAE"
BRAND_WHITE = "#F5F7FA"

# 72-column dashed SS monogram + lower-left magnifier + rising teal bars & orange arrow
LOGO_ROWS: list[list[tuple[str, str]]] = [
    [("                                                                    ", BRAND_WHITE), ("_>", BRAND_ORANGE)],
    [("         ", BRAND_WHITE), (".--------.", BRAND_CYAN), ("      ", BRAND_WHITE), (".--------.", BRAND_ORANGE), ("                                ", BRAND_WHITE), ("/", BRAND_ORANGE)],
    [("        ", BRAND_WHITE), ("/  .----.  \\", BRAND_CYAN), ("    ", BRAND_WHITE), ("/  .----.  \\", BRAND_ORANGE), ("                             ", BRAND_WHITE), ("./", BRAND_ORANGE)],
    [("       ", BRAND_WHITE), ("|  |      '--'", BRAND_CYAN), ("  ", BRAND_WHITE), ("|  |      '--'", BRAND_ORANGE), ("                         ", BRAND_WHITE), (".-'  ", BRAND_ORANGE), (".--.", BRAND_TEAL)],
    [("       ", BRAND_WHITE), ("|  '._____.   ", BRAND_CYAN), ("  ", BRAND_WHITE), ("|  '._____.   ", BRAND_ORANGE), ("                      ", BRAND_WHITE), (".-' ", BRAND_ORANGE), (".--.|  |", BRAND_TEAL)],
    [("        ", BRAND_WHITE), ("'-------. \\   ", BRAND_CYAN), ("  ", BRAND_WHITE), ("'-------. \\   ", BRAND_ORANGE), ("                  ", BRAND_WHITE), (".-'", BRAND_ORANGE), (".--.|  ||  |", BRAND_TEAL)],
    [("       ", BRAND_WHITE), (".---.", BRAND_WHITE), ("     ", BRAND_WHITE), ("| |", BRAND_CYAN), ("   ", BRAND_WHITE), (".--.      | |", BRAND_ORANGE), ("                 ", BRAND_WHITE), (".-'   ", BRAND_ORANGE), ("|  ||  ||  |", BRAND_TEAL)],
    [("      ", BRAND_WHITE), ("/ .-. \\", BRAND_WHITE), ("    ", BRAND_WHITE), ("| |", BRAND_CYAN), ("  ", BRAND_WHITE), ("|  |       | |", BRAND_ORANGE), ("             ", BRAND_WHITE), (".--'  ", BRAND_ORANGE), (".--.|  ||  ||  |", BRAND_TEAL)],
    [("     ", BRAND_WHITE), ("| (   ) |", BRAND_WHITE), ("__/  /", BRAND_CYAN), ("   ", BRAND_WHITE), ("\\  '-----'  /", BRAND_ORANGE), ("         ", BRAND_WHITE), (".--'  ", BRAND_ORANGE), (".--.|  ||  ||  ||  |", BRAND_TEAL)],
    [("      ", BRAND_WHITE), ("\\ '-' /", BRAND_WHITE), ("'----'", BRAND_CYAN), ("     ", BRAND_WHITE), ("'---------'", BRAND_ORANGE), ("      ", BRAND_WHITE), (".--'  ", BRAND_ORANGE), (".--.|  ||  ||  ||  ||  |", BRAND_TEAL)],
    [("     ", BRAND_WHITE), ("/ '---'", BRAND_WHITE), ("                               ", BRAND_WHITE), ("'--''--''--''--''--''--''--'", BRAND_TEAL)],
]


def render_logo(use_color: bool = True) -> Text:
    """Render the StockSense SS monogram, wordmark, and brand tagline."""
    out = Text()
    for row in LOGO_ROWS:
        for segment, color in row:
            if use_color:
                out.append(segment, style=f"bold {color}")
            else:
                out.append(segment)
        out.append("\n")

    out.append("\n")
    if use_color:
        out.append("           S  T  O  C  K     ", style=f"bold {BRAND_WHITE}")
        out.append("S  E  N  S  E\n", style=f"bold {BRAND_CYAN}")
        out.append("        • ", style=f"bold {BRAND_CYAN}")
        out.append("RESEARCH.  ", style=f"bold {BRAND_CYAN}")
        out.append("ANALYZE.  ", style=f"bold {BRAND_ORANGE}")
        out.append("INVEST WISELY.", style=f"bold {BRAND_WHITE}")
        out.append(" •", style=f"bold {BRAND_CYAN}")
    else:
        out.append("           S  T  O  C  K     S  E  N  S  E\n")
        out.append("        • RESEARCH.  ANALYZE.  INVEST WISELY. •")
    return out
