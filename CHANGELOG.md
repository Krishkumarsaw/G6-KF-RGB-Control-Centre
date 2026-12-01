# Changelog

All notable verified changes documented for **G6 KF RGB Control Centre** are recorded here.

---

## [2.0.0] — Open-Source Release Preparation

### Added
- **Single-Colour Effects category** (`7` dedicated effects in `Effects Studio` while keeping hue fixed):
  - `Single Colour Breathing` (`sc_breathing`)
  - `Single Colour Pulse` (`sc_pulse`)
  - `Single Colour Fade` (`sc_fade`)
  - `Single Colour Wave` (`sc_wave`)
  - `Single Colour Slow Glow` (`sc_slow_glow`)
  - `Single Colour Heartbeat` (`sc_heartbeat`)
  - `Single Colour Shimmer` (`sc_shimmer`)
  - Expanded total effect library to **55 effects** (`9` Native CLEVO + `39` multi/dynamic software + `7` Single-Colour).
- **Tray Quick Presets**: Replaced hardcoded Quick Colours in the system tray menu with dynamic **Quick Presets** backed by `presets.json`, supporting instant selection, active checkmark state, live refresh when creating/editing/deleting presets, and empty-state feedback.
- **Tray Off Sleep Timer**: Replaced `Cancel timer` in the tray **Sleep timer** submenu with **Off Sleep Timer**, cancelling the timer cleanly, disabling `sleepTimerEnabled`, syncing the Settings toggle, and persisting across restarts.
- **Official RGB Wave Application Icon & Luminous Waves Background**:
  - Multi-resolution `g6kf_icon.ico` (16, 20, 24, 32, 40, 48, 64, 128 px 32-bit DIB + 256 px PNG) applied to the EXE, title bar, taskbar (`AppUserModelID` + Win32 `WM_SETICON`), and tray icon.
  - Permanent single-root fixed wallpaper architecture (`ui_atmosphere.py` + `ui_shell.py`) supporting Dark mode and ~30%-wave Light mode with smooth content-only `ScrollArea(flow=True)` scrolling.
- **Open-source documentation & build suite**: Added `README.md`, `LICENSE` (MIT), `BUILD.md`, `DEVICE_COMPATIBILITY.md`, `CONTRIBUTING.md`, `SECURITY.md`, `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md`, `RELEASE_NOTES.md`, `.gitignore`, and clean `engine/README.md` separation.

### Fixed
- **Window minimize/restore & startup flash**: Eliminated white/black flash frames via zero-alpha initialization until initial UI & wallpaper render completes and stable viewport repainting on restore.
- **Settings UI layout polish**: Fixed Sleep Timer status box initial sizing (`Inactive · 00:00:00`) and Backup & Restore button spacing (`Import…`, `Export…`, `Restore defaults`).
- **Dynamic Effects Studio subtitle**: Updated header subtitle from static `48` to dynamic `%d lighting effects` (`55`).
- **Lifecycle & shutdown safety**: Guarded `log_line` against `RuntimeError` when the Tk main loop is inactive and cancelled pending debounced save/effect/schedule timers cleanly in `quit_app()`.
- **Portable asset/engine resolution**: Updated `base_dir()`, `ui_atmosphere._asset_path()`, and `build\make_icon.py` to work cleanly from organized `src/` / `build/` subdirectories as well as frozen PyInstaller `_MEIPASS` bundles.
- **Code cleanup**: Removed unused imports and dead helper functions (`hex_colour`, `theme_color`, `ctypes_atan`) and redundant unreachable `return` statements.
