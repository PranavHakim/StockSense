@echo off
title StockSense Builder

cd /d "%~dp0"

echo ===============================
echo     StockSense Build Tool
echo ===============================
echo.

python --version
echo.

python -m pip --version
echo.

python -m pip install -r requirements.txt

echo.
python -m pip install pyinstaller

echo.
python -m PyInstaller ^
--clean ^
--onedir ^
--name StockSense ^
--add-data "data;data" ^
main.py

echo.
echo ===============================
echo Build Finished
echo ===============================
pause