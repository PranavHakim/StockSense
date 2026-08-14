# Changelog

All notable changes to StockSense are documented in this file.

---

# v0.2.1 Stabilization
## Fixed
- Removed committed secrets and moved NewsAPI configuration to `.env`.
- Centralized source and PyInstaller path handling.
- Fixed report output path handling.
- Cleaned corrupted terminal encoding strings.
- Standardized application version display.
- Removed duplicate imports and cleaned runtime modules.

---

# v0.2.0 Stable
## Added
- Exchange selection (NSE / BSE)
- Intelligent search ranking
- Search history (last 10 successful searches)
- Random company examples before every search
- Search suggestions for incorrect company names
- Improved "No results found" screen
- Session statistics with search history
- Better terminal messages and success indicators

## Improved
- Much faster company lookup
- Better partial company matching
- Better ticker searching
- Cleaner search workflow
- Improved overall terminal experience
- More beginner-friendly error messages

## Fixed
- Search ranking inconsistencies
- Search selection workflow
- Various UI alignment issues
- Multiple runtime bugs
- Improved application stability

---

# v0.1.0 Stable

## Initial Release

### Features
- Company search using local database
- Yahoo Finance integration
- Live stock information
- Latest company news
- Excel export
- Session statistics
- Rich terminal interface
- Logging system
- About page
- Dashboard
- Market status
