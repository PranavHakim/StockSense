@echo off
title StockSense Builder (one-file)

cd /d "%~dp0"

echo ===============================
echo   StockSense Build Tool
echo   (one-file build)
echo ===============================
echo.

py -m pip install -r requirements.txt

echo.
py -m pip install pyinstaller

echo.
py -m PyInstaller ^
--onefile ^
--name StockSense ^
--add-data "data;data" ^
main.py

echo.
echo ===============================
echo Build Finished
echo ===============================
pause
