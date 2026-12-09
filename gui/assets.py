"""StockSense GUI assets - Embedded brand SVG icons."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtGui import QIcon, QPixmap, QPainter, QColor
from PySide6.QtCore import QSize, Qt
from PySide6.QtSvg import QSvgRenderer

# Brand Colors
BRAND_NAVY = "#0B1320"
BRAND_ORANGE = "#FF8A00"
BRAND_CYAN = "#00E5FF"
BRAND_TEAL = "#00BFAE"
BRAND_WHITE = "#F5F7FA"

# StockSense Brand SVG Logo
# Matches brand logo sheet:
# - Left S: #FF8A00 (Orange)
# - Right S: #00E5FF (Cyan)
# - Bars: #00BFAE (Teal)
# - Magnifying glass: #F5F7FA (Off-white)
STOCKSENSE_LOGO_SVG = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg width="256" height="256" viewBox="0 0 256 256" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="bgGrad" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{BRAND_NAVY}"/>
      <stop offset="100%" stop-color="#111C2E"/>
    </linearGradient>
  </defs>
  
  <!-- Background circle -->
  <circle cx="128" cy="128" r="120" fill="url(#bgGrad)" stroke="{BRAND_ORANGE}" stroke-width="2"/>
  
  <!-- Left S (Orange) -->
  <path d="M70 65
           C70 50, 85 45, 95 45
           C110 45, 115 55, 115 65
           C115 75, 100 85, 85 85
           C75 85, 70 78, 70 68
           C70 62, 75 58, 85 58
           C95 58, 100 65, 100 72
           C100 80, 90 90, 75 90
           C60 90, 55 80, 55 65
           C55 50, 65 40, 80 40" 
        fill="none" stroke="{BRAND_ORANGE}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
  
  <!-- Right S (Cyan) -->
  <path d="M186 65
           C186 50, 171 45, 161 45
           C146 45, 141 55, 141 65
           C141 75, 156 85, 171 85
           C181 85, 186 78, 186 68
           C186 62, 181 58, 171 58
           C161 58, 156 65, 156 72
           C156 80, 166 90, 181 90
           C196 90, 201 80, 201 65
           C201 50, 191 40, 176 40" 
        fill="none" stroke="{BRAND_CYAN}" stroke-width="8" stroke-linecap="round" stroke-linejoin="round"/>
  
  <!-- Connecting curve between S's (Orange to Cyan gradient) -->
  <path d="M115 70 Q145 70 141 80" 
        fill="none" stroke-width="4" stroke-linecap="round">
    <animate attributeName="stroke" 
             values="{BRAND_ORANGE};{BRAND_CYAN};{BRAND_ORANGE}" 
             dur="3s" repeatCount="indefinite"/>
  </path>
  
  <!-- Rising bars (Teal) -->
  <g fill="{BRAND_TEAL}">
    <rect x="195" y="130" width="8" height="35" rx="2"/>
    <rect x="208" y="115" width="8" height="50" rx="2"/>
    <rect x="221" y="95" width="8" height="70" rx="2"/>
    <rect x="234" y="70" width="8" height="95" rx="2"/>
  </g>
  
  <!-- Trend line arrow (Orange) -->
  <path d="M195 165 Q210 140 225 110 Q235 90 240 65" 
        fill="none" stroke="{BRAND_ORANGE}" stroke-width="3" stroke-linecap="round" stroke-dasharray="5,3"/>
  <polygon points="238,60 245,70 232,68" fill="{BRAND_ORANGE}"/>
  
  <!-- Magnifying glass (Off-white) - bottom left -->
  <circle cx="55" cy="200" r="18" fill="none" stroke="{BRAND_WHITE}" stroke-width="3" stroke-linecap="round"/>
  <line x1="68" y1="213" x2="78" y2="223" stroke="{BRAND_WHITE}" stroke-width="3" stroke-linecap="round"/>
  <!-- Lens reflection -->
  <circle cx="48" cy="193" r="3" fill="{BRAND_WHITE}" opacity="0.6"/>
  
  <!-- STOCKSENSE wordmark -->
  <text x="128" y="235" text-anchor="middle" font-family="Segoe UI, Inter, sans-serif" 
        font-size="16" font-weight="700" fill="{BRAND_WHITE}" letter-spacing="2">
    STOCKSENSE
  </text>
</svg>"""

# Simplified window icon SVG (no text, just the mark)
WINDOW_ICON_SVG = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg width="64" height="64" viewBox="0 0 64 64" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="iconBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{BRAND_NAVY}"/>
      <stop offset="100%" stop-color="#111C2E"/>
    </linearGradient>
  </defs>
  <rect width="64" height="64" rx="12" fill="url(#iconBg)"/>
  
  <!-- Left S (Orange) -->
  <path d="M18 18
           C18 12, 23 10, 26 10
           C30 10, 31 13, 31 16
           C31 18, 27 21, 24 21
           C22 21, 20 20, 20 18" 
        fill="none" stroke="{BRAND_ORANGE}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  
  <!-- Right S (Cyan) -->
  <path d="M46 18
           C46 12, 41 10, 38 10
           C34 10, 33 13, 33 16
           C33 18, 37 21, 40 21
           C42 21, 44 20, 44 18" 
        fill="none" stroke="{BRAND_CYAN}" stroke-width="2.5" stroke-linecap="round" stroke-linejoin="round"/>
  
  <!-- Rising bars (Teal) -->
  <g fill="{BRAND_TEAL}">
    <rect x="44" y="36" width="3" height="12" rx="1"/>
    <rect x="48" y="32" width="3" height="16" rx="1"/>
    <rect x="52" y="28" width="3" height="20" rx="1"/>
    <rect x="56" y="22" width="3" height="26" rx="1"/>
  </g>
  
  <!-- Arrow (Orange) -->
  <path d="M44 42 Q48 38 52 34 Q55 30 57 28" 
        fill="none" stroke="{BRAND_ORANGE}" stroke-width="1.5" stroke-linecap="round"/>
  <polygon points="56,26 58,30 55,29" fill="{BRAND_ORANGE}"/>
</svg>"""

# Splash screen SVG (larger, with wordmark)
SPLASH_LOGO_SVG = f"""<?xml version="1.0" encoding="UTF-8"?>
<svg width="512" height="384" viewBox="0 0 512 384" xmlns="http://www.w3.org/2000/svg">
  <defs>
    <linearGradient id="splashBg" x1="0%" y1="0%" x2="100%" y2="100%">
      <stop offset="0%" stop-color="{BRAND_NAVY}"/>
      <stop offset="100%" stop-color="#111C2E"/>
    </linearGradient>
  </defs>
  <rect width="512" height="384" fill="url(#splashBg)"/>
  
  <!-- Large SS mark centered -->
  <g transform="translate(256, 160) scale(2.5)">
    <!-- Left S (Orange) -->
    <path d="M-20 -20
             C-20 -30, -10 -35, -2 -35
             C8 -35, -3 -28, -3 -18
             C-3 -10, -15 -4, -20 -4
             C-30 -4, -40 6, -40 16
             C-40 26, -30 36, -20 36
             C-10 36, 0 26, 0 16" 
          fill="none" stroke="{BRAND_ORANGE}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    
    <!-- Right S (Cyan) -->
    <path d="M20 -20
             C20 -30, 10 -35, 2 -35
             C-8 -35, 3 -28, 3 -18
             C3 -10, 15 -4, 20 -4
             C30 -4, 40 6, 40 16
             C40 26, 30 36, 20 36
             C10 36, 0 26, 0 16" 
          fill="none" stroke="{BRAND_CYAN}" stroke-width="3" stroke-linecap="round" stroke-linejoin="round"/>
    
    <!-- Rising bars (Teal) -->
    <g fill="{BRAND_TEAL}">
      <rect x="35" y="45" width="4" height="18" rx="1"/>
      <rect x="41" y="38" width="4" height="25" rx="1"/>
      <rect x="47" y="28" width="4" height="35" rx="1"/>
      <rect x="53" y="15" width="4" height="48" rx="1"/>
    </g>
    
    <!-- Arrow (Orange) -->
    <path d="M35 63 Q42 50 50 35 Q55 25 58 20" 
          fill="none" stroke="{BRAND_ORANGE}" stroke-width="2" stroke-linecap="round"/>
    <polygon points="57,18 61,24 56,22" fill="{BRAND_ORANGE}"/>
    
    <!-- Magnifying glass (Off-white) -->
    <circle cx="-40" cy="45" r="10" fill="none" stroke="{BRAND_WHITE}" stroke-width="2" stroke-linecap="round"/>
    <line x1="-32" y1="53" x2="-26" y2="59" stroke="{BRAND_WHITE}" stroke-width="2" stroke-linecap="round"/>
  </g>
  
  <!-- Wordmark -->
  <text x="256" y="280" text-anchor="middle" font-family="Segoe UI, Inter, sans-serif" 
        font-size="32" font-weight="700" fill="{BRAND_WHITE}" letter-spacing="4">
    STOCKSENSE
  </text>
  
  <!-- Tagline -->
  <text x="256" y="320" text-anchor="middle" font-family="Segoe UI, Inter, sans-serif" 
        font-size="14" font-weight="400" fill="{BRAND_CYAN}" letter-spacing="1">
    • RESEARCH.  ANALYZE.  INVEST WISELY. •
  </text>
  
  <!-- Loading indicator -->
  <circle cx="256" cy="360" r="12" fill="none" stroke="{BRAND_ORANGE}" stroke-width="3" stroke-linecap="round"
          stroke-dasharray="50 25">
    <animateTransform attributeName="transform" type="rotate" 
                      from="0 256 360" to="360 256 360" dur="1.5s" repeatCount="indefinite"/>
  </circle>
</svg>"""


def _svg_to_pixmap(svg_content: str, size: QSize) -> QPixmap:
    """Render SVG content to a QPixmap at the given size."""
    renderer = QSvgRenderer(svg_content.encode('utf-8'))
    pixmap = QPixmap(size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return pixmap


def get_window_icon() -> QIcon:
    """Get the StockSense window/taskbar icon (QIcon with multiple sizes)."""
    icon = QIcon()
    # Generate multiple sizes for crisp display at different DPIs
    for size in [16, 24, 32, 48, 64, 128, 256]:
        pixmap = _svg_to_pixmap(WINDOW_ICON_SVG, QSize(size, size))
        icon.addPixmap(pixmap)
    return icon


def get_splash_pixmap(width: int = 512, height: int = 384) -> QPixmap:
    """Get the splash screen logo pixmap."""
    return _svg_to_pixmap(SPLASH_LOGO_SVG, QSize(width, height))


def get_header_pixmap(height: int = 64) -> QPixmap:
    """Get the header/logo pixmap for the main window (aspect-preserved)."""
    # Use the window icon SVG but at header height
    width = int(height * (64 / 64))  # square aspect
    return _svg_to_pixmap(WINDOW_ICON_SVG, QSize(width, height))


def get_logo_svg() -> str:
    """Get the full brand logo SVG as string (for custom rendering)."""
    return STOCKSENSE_LOGO_SVG


def get_window_icon_svg() -> str:
    """Get the window icon SVG as string."""
    return WINDOW_ICON_SVG


def get_splash_svg() -> str:
    """Get the splash screen SVG as string."""
    return SPLASH_LOGO_SVG


# Pre-rendered pixmaps cache (lazy-loaded)
_cached_window_icon: QIcon | None = None
_cached_splash_pixmap: QPixmap | None = None


def window_icon() -> QIcon:
    """Get cached window icon."""
    global _cached_window_icon
    if _cached_window_icon is None:
        _cached_window_icon = get_window_icon()
    return _cached_window_icon


def splash_pixmap() -> QPixmap:
    """Get cached splash pixmap."""
    global _cached_splash_pixmap
    if _cached_splash_pixmap is None:
        _cached_splash_pixmap = get_splash_pixmap()
    return _cached_splash_pixmap