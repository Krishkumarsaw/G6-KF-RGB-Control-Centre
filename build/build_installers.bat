@echo off
setlocal enabledelayedexpansion
rem Build single lightweight automatic Windows installer (G6KF_RGB_Setup.exe)
rem and complete self-contained application payload ZIP into release\v3.0.0\

for %%I in ("%~dp0..") do set "ROOT=%%~fI"
if "%APP_VERSION%"=="" set "APP_VERSION=3.0.0"
set "REL_DIR=%ROOT%\release\v%APP_VERSION%"

call "%ROOT%\build\build.bat" || exit /b 1

if not exist "%REL_DIR%" mkdir "%REL_DIR%"

rem Remove obsolete release artifacts if present
if exist "%REL_DIR%\G6KF_RGB_Offline_Setup.exe" del /f /q "%REL_DIR%\G6KF_RGB_Offline_Setup.exe"
if exist "%REL_DIR%\G6KF_RGB_Portable.zip" del /f /q "%REL_DIR%\G6KF_RGB_Portable.zip"

rem Locate 64-bit Windows .NET Framework C# compiler (csc.exe)
set "CSC_EXE=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
set "FX_DIR=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319"
if not exist "%CSC_EXE%" (
    echo ERROR: 64-bit csc.exe not found at %CSC_EXE%
    exit /b 1
)

echo Compiling lightweight single-window G6KF_RGB_Setup.exe...
"%CSC_EXE%" /nologo /optimize+ /platform:x64 /target:winexe ^
  "/win32icon:%ROOT%\assets\g6kf_icon.ico" ^
  "/out:%REL_DIR%\G6KF_RGB_Setup.exe" ^
  /r:System.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll ^
  /r:"%FX_DIR%\System.IO.Compression.dll" /r:"%FX_DIR%\System.IO.Compression.FileSystem.dll" ^
  /r:"%FX_DIR%\System.Web.Extensions.dll" ^
  "%ROOT%\build\installer\SetupBootstrapper.cs" || exit /b 1

copy /y "%REL_DIR%\G6KF_RGB_Setup.exe" "%ROOT%\release\G6KF_RGB_Setup.exe" >nul || exit /b 1

if exist "%ROOT%\INSTALLATION_GUIDE.md" copy /y "%ROOT%\INSTALLATION_GUIDE.md" "%REL_DIR%\INSTALLATION_GUIDE.md" >nul
if exist "%ROOT%\RELEASE_NOTES.md" copy /y "%ROOT%\RELEASE_NOTES.md" "%REL_DIR%\RELEASE_NOTES.md" >nul

python "%ROOT%\build\installer\generate_release_manifest.py" ^
  --repo-root "%ROOT%" ^
  --release-dir "%REL_DIR%" ^
  --version "%APP_VERSION%" || exit /b 1

echo.
echo Release build complete in: %REL_DIR%
dir "%REL_DIR%"
