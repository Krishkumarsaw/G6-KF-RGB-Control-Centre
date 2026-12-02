@echo off
cd /d "%~dp0\..\.."
echo ============================================================
echo G6 KF Independent Engine - Physical Hardware PoC
echo Run this script as Administrator to test WMI-ACPI hardware.
echo ============================================================
echo.
if exist "C:\Users\sawas\AppData\Local\Python\pythoncore-3.14-64\python.exe" (
    "C:\Users\sawas\AppData\Local\Python\pythoncore-3.14-64\python.exe" engine\diagnostics\poc_hardware.py
) else (
    python engine\diagnostics\poc_hardware.py
)
echo.
echo Output written to: engine\diagnostics\last_hardware_poc.json
pause
