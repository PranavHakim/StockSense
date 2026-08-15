# StockSense Dev Notes

## v0.2.1 Freeze

- Architecture is considered stable.
- UI is considered feature complete for v0.2.
- Future work should prioritize functionality over presentation.
- Current package layout:

```text
api/
core/
ui/
utils/
```

Source root is `Code/`. Run the application from `Code/` so package imports resolve. Imports rely on the working directory being `Code/`; there are no `__init__.py` files.

Import and runtime verification at freeze:

- All Python modules import successfully.
- `python main.py` starts, renders the header, market overview, and main menu without runtime errors.

Build and configuration notes:

- `.env.example` contains `NEWS_API_KEY=your_newsapi_key_here`. Users must set their own real key in a local `.env`.
- `core/config.py` reads `os.getenv("NEWS_API_KEY", "")` via `python-dotenv`.
- `Install.bat` and `build.bat` both bundle `data/companies.csv` via `--add-data "data;data"`. `Install.bat` produces a one-file executable; `build.bat` produces a one-directory build.
- `requirements.txt` is pinned to lower bounds and no longer lists the unused `tabulate` dependency.
- `core/metadata.APP_VERSION` is `v0.2.1`; README, CHANGELOG, RELEASE_NOTES, and Project_audit all reference v0.2.1.

## 2026-07-07

Problem:
PyInstaller EXE couldn't find companies.csv.

Cause:
CSV wasn't bundled into the executable.

Fix:
Used resource_path() and updated the build configuration to include the data files.

Lesson:
Programs can access files differently when packaged versus when run from source.
