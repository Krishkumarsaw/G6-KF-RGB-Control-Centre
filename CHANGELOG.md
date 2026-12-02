# Changelog

All notable verified changes documented for **G6 KF RGB Control Centre** are recorded here.

---

## [2.0.0] — Effects Upgrade & v2.0.0 Release

### Added
- **Expanded 60-Effect Library across 11 Categories** (`src/effect_library.py`, [`docs/EFFECTS_UPGRADE.md`](docs/EFFECTS_UPGRADE.md)):
  - `Static` (`2`), `Breathing` (`4`), `Pulse` (`7`), `Wave` (`4`), `Rainbow` (`5`), `Gradient` (`6`), `Reactive` (`4`), `Animation` (`8`), `Single Colour` (`2`), `Atmosphere` (`9`), and `Native CLEVO` (`9`).
- **Cycle-Synchronized Random Colour Engine** (`src/cycle_color.py`): Smooth or instant cycle-synced random colour transitions across curated spectra, built-in palettes, or user palette colours strictly on completed cycles.
- **Win32 RawInput Reactive Effects** (`src/reactive_input.py`): Zone-wide keyboard activity monitor powering `Typing Glow`, `Typing Pulse`, `Typing Cadence Heat`, and `Activity Fade` without keystroke logging or per-key hardware requirements.
- **Keyboard Device Selector & Auto Engine/DLL Discovery** (`src/device_manager.py`): Sidebar device switcher with automatic SMBIOS/PnP filtering (HID/USB clutter excluded) and automatic fallback lookup for bundled, OEM Control Center, and Windows DriverStore `InsydeDCHU.dll`.
- **Active Lighting Direct Navigation**: Clicking the **Effects** button inside Command Home's **Active Lighting** card switches to **Effects Studio**, clears conflicting search/view filters if needed, scrolls directly to the running effect, and highlights it as `ACTIVE`.
- **Single-File Release Packaging (`build\build_onefile.bat`)**: Produces standalone `dist\G6 KF RGB Control Centre.exe` bundling assets and optional local `engine/` binaries cleanly while keeping source control free of proprietary drivers.
- **Tray Quick Presets & Off Sleep Timer**: Dynamic **Quick Presets** synced with `presets.json`, active checkmarks, and **Off Sleep Timer** synchronization with Settings.
- **Official RGB Wave Application Icon & Stationary Luminous Waves Canvas**: Multi-resolution `g6kf_icon.ico` + fixed single-root `ui_atmosphere.py` background supporting Dark & Light modes cleanly.

### Changed & Improved
- **Decoupled 30 FPS Preview & Async Coalesced Hardware Worker** (`src/g6kf_rgb_tray.py`): Renders the 3D keyboard stage smoothly at `~30 FPS` (`PREVIEW_FRAME_INTERVAL = 0.033`) while coalescing `CLEVO_KeyboardColour.exe` writes onto an asynchronous worker thread (`HARDWARE_FRAME_INTERVAL = 0.25`, `SOFTWARE_TRANSITION_SECONDS = 0.75`).
- **Consolidated Legacy Effect Library**: Replaced redundant/duplicate patterns with the streamlined `60`-effect catalogue and added automatic schema migration (`resolve_legacy_effect`) for older saved settings, favourites, and schedules.

### Fixed
- **Dark & Light Theme Contrast & `1px` Structural Borders**: Audited all cards, inputs, switches, dropdowns, dialogs, scrollbars, and hover states across both themes for crisp contrast and uniform `1px` divider/border weight.
- **Consistent Dropdown & Popup Toggle Behaviour**: Clicking an open trigger closes it cleanly; clicking another trigger switches popups; Escape, click-outside, item selection, and page changes dismiss active popups reliably.
- **Upward Device Selector Popup**: Anchors cleanly above the bottom sidebar device selector trigger so it never clips off the bottom window edge.
- **Effect Category & Filter Scrolling**: Switching categories or search filters resets list scroll cleanly to the top, eliminating empty scroll offsets.
- **Window Minimize/Restore & Lifecycle Safety**: Eliminated startup/restore flash frames via initial alpha choreography, guarded `log_line` shutdown paths, and cancelled pending timers cleanly in `quit_app()`.
