@echo off
rem G6 KF RGB Control Centre - Onedir Independent Build Script
rem Run from repository root or build\ folder:
rem   build\build.bat

cd /d "%~dp0..\src"
python -m pip install -r "..\requirements.txt" || exit /b 1
python "..\build\make_icon.py" || exit /b 1
python -m py_compile g6kf_rgb_tray.py modern_ui.py ui_shell.py ui_home.py ui_effects.py ui_library.py ui_library_dialogs.py ui_settings.py ui_dialogs.py ui_atmosphere.py ui_kit.py ui_inputs.py ui_stage.py keyboard_3d.py colorwheel.py icons.py theme.py preset_model.py schedules.py effect_library.py cycle_color.py device_manager.py reactive_input.py || exit /b 1
python -m compileall -q "..\engine" || exit /b 1

if exist "..\build_out\engine_docs" rmdir /s /q "..\build_out\engine_docs"
mkdir "..\build_out\engine_docs"
copy /y "..\engine\*.md" "..\build_out\engine_docs\" >nul

python -m PyInstaller --noconfirm --clean --onedir --windowed ^
  --name "G6 KF RGB Control Centre" ^
  --paths ".." ^
  --add-data "..\build_out\engine_docs;engine" ^
  --add-data "..\assets;assets" ^
  --add-data "..\LICENSE;." ^
  --add-data "..\THIRD_PARTY_NOTICES.md;." ^
  --add-data "..\DEVICE_COMPATIBILITY.md;." ^
  --icon "..\assets\g6kf_icon.ico" ^
  --copy-metadata pystray ^
  --collect-submodules engine ^
  --exclude-module engine.tests ^
  --exclude-module numpy --exclude-module matplotlib --exclude-module unittest ^
  --hidden-import pystray._win32 ^
  --hidden-import ui_shell --hidden-import ui_home --hidden-import ui_effects ^
  --hidden-import ui_library --hidden-import ui_library_dialogs ^
  --hidden-import ui_settings --hidden-import ui_inputs --hidden-import ui_dialogs ^
  --hidden-import ui_stage --hidden-import ui_atmosphere ^
  --hidden-import cycle_color --hidden-import device_manager --hidden-import reactive_input ^
  --distpath "..\dist" ^
  g6kf_rgb_tray.py || exit /b 1

echo.
echo Build complete (independent engine, zero proprietary binaries bundled): dist\G6 KF RGB Control Centre\G6 KF RGB Control Centre.exe
