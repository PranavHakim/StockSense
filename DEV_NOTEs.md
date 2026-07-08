## 2026-07-07

Problem:
PyInstaller EXE couldn't find companies.csv.

Cause:
CSV wasn't bundled into the executable.

Fix:
Used resource_path() and updated the build configuration to include the data files.

Lesson:
Programs can access files differently when packaged versus when run from source.