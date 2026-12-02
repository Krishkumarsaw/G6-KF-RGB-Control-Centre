@echo off
cd /d "%~dp0\..\.."
echo ============================================================
echo G6 KF Independent RGB Engine - Physical Acceptance Test
echo Run this script AS ADMINISTRATOR to execute live hardware
echo verification + standalone EXE check on Gigabyte G6 KF.
echo ============================================================
echo.
if exist "C:\Users\sawas\AppData\Local\Python\pythoncore-3.14-64\python.exe" (
    "C:\Users\sawas\AppData\Local\Python\pythoncore-3.14-64\python.exe" engine\diagnostics\run_physical_acceptance.py
) else (
    python engine\diagnostics\run_physical_acceptance.py
)
echo.
echo Report saved to: engine\diagnostics\last_physical_acceptance.json
pause
