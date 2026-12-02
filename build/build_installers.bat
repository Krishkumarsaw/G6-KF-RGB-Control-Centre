@echo off
setlocal enabledelayedexpansion
rem Build Windows distribution & two-stage installer system for G6 KF RGB Control Centre
rem Local default keeps G6KF_RGB_Setup.exe + G6KF_RGB_Portable.zip + SHA256SUMS.txt in release\v3.0.0\
rem without permanently storing generated G6KF_RGB_Offline_Setup.exe locally.
rem In CI (--include-offline or GITHUB_ACTIONS=true), G6KF_RGB_Offline_Setup.exe is kept in release\v3.0.0\
rem so GitHub Actions uploads it as a GitHub Release asset for G6KF_RGB_Setup.exe to download.

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if "%APP_VERSION%"=="" set "APP_VERSION=3.0.0"
set "REL_DIR=%ROOT%\release\v%APP_VERSION%"
set "STAGE_DIR=%ROOT%\build_out\installer_stage"
set "KEEP_OFFLINE=0"
if /I "%GITHUB_ACTIONS%"=="true" set "KEEP_OFFLINE=1"
if /I "%~1"=="--include-offline" set "KEEP_OFFLINE=1"

call "%ROOT%\build\build.bat" || exit /b 1
call "%ROOT%\build\build_onefile.bat" || exit /b 1

if not exist "%REL_DIR%" mkdir "%REL_DIR%"
if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"
mkdir "%STAGE_DIR%"

rem Locate Inno Setup 6 compiler (ISCC.exe)
set "ISCC_EXE="
for %%P in (
    "%LOCALAPPDATA%\Programs\Inno Setup 6\ISCC.exe"
    "%ProgramFiles(x86)%\Inno Setup 6\ISCC.exe"
    "%ProgramFiles%\Inno Setup 6\ISCC.exe"
) do (
    if exist "%%~P" (
        set "ISCC_EXE=%%~P"
        goto :found_iscc
    )
)
where iscc >nul 2>&1
if %errorlevel%==0 (
    for /f "delims=" %%P in ('where iscc') do (
        set "ISCC_EXE=%%P"
        goto :found_iscc
    )
)
echo ERROR: Inno Setup 6 ISCC.exe not found. Install JRSoftware.InnoSetup first.
exit /b 1

:found_iscc
echo Using Inno Setup compiler: "%ISCC_EXE%"
"%ISCC_EXE%" /Q /DAppVersion="%APP_VERSION%" /O"%STAGE_DIR%" "%ROOT%\build\installer\G6KF_RGB_Offline.iss" || exit /b 1

rem Build Online Bootstrapper (G6KF_RGB_Setup.exe)
python -m py_compile "%ROOT%\build\installer\online_bootstrapper.py" || exit /b 1
python -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name "G6KF_RGB_Setup" ^
  --icon "%ROOT%\assets\g6kf_icon.ico" ^
  --add-data "%ROOT%\assets\g6kf_icon.ico;assets" ^
  --exclude-module PIL --exclude-module numpy --exclude-module matplotlib --exclude-module unittest ^
  --distpath "%REL_DIR%" ^
  --workpath "%ROOT%\build_out\bootstrapper_work" ^
  --specpath "%ROOT%\build_out" ^
  "%ROOT%\build\installer\online_bootstrapper.py" || exit /b 1

if exist "%ROOT%\INSTALLATION_GUIDE.md" copy /y "%ROOT%\INSTALLATION_GUIDE.md" "%REL_DIR%\INSTALLATION_GUIDE.md" >nul
if exist "%ROOT%\RELEASE_NOTES.md" copy /y "%ROOT%\RELEASE_NOTES.md" "%REL_DIR%\RELEASE_NOTES.md" >nul

python "%ROOT%\build\installer\generate_release_manifest.py" ^
  --repo-root "%ROOT%" ^
  --release-dir "%REL_DIR%" ^
  --offline-installer "%STAGE_DIR%\G6KF_RGB_Offline_Setup.exe" || exit /b 1

if "%KEEP_OFFLINE%"=="1" (
    move /y "%STAGE_DIR%\G6KF_RGB_Offline_Setup.exe" "%REL_DIR%\G6KF_RGB_Offline_Setup.exe" >nul
) else (
    if exist "%REL_DIR%\G6KF_RGB_Offline_Setup.exe" del /f /q "%REL_DIR%\G6KF_RGB_Offline_Setup.exe"
)
if exist "%STAGE_DIR%" rmdir /s /q "%STAGE_DIR%"

echo.
echo Installer build complete in: %REL_DIR%
dir "%REL_DIR%"
