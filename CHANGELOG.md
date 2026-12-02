# Changelog

All notable verified changes documented for **G6 KF RGB Control Centre** are recorded here.

---

## [3.0.0] — Universal Independent RGB Hardware Engine & Single Lightweight Installer

### Added
- **Single Lightweight Automatic Windows Installer (`G6KF_RGB_Setup.exe`, ~280 KB)**: Replaces the two-installer workflow (`G6KF_RGB_Offline_Setup.exe` + Python bootstrapper) with a native `.NET Framework x64` dark-themed installer (`build/installer/SetupBootstrapper.cs`) matching [theme tokens](src/theme.py). Opens one window, connects automatically to GitHub Releases (`Krishkumarsaw/G6-KF-RGB-Control-Centre`), streams `G6KF_RGB_AppPayload_v3.0.0.zip` and `SHA256SUMS.txt` over HTTPS with TLS 1.2+ & domain allowlisting, verifies SHA-256 and archive paths (ZipSlip-safe), installs cleanly into `%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre` (or `/ALLUSERS`), registers Start Menu/Desktop shortcuts & built-in `Uninstall.exe`, preserves `%APPDATA%\G6KF_RGB\`, and cleans up temporary files automatically.
- **Versioned Application Payload Distribution (`G6KF_RGB_AppPayload_v3.0.0.zip` + `SHA256SUMS.txt`)**: Bundles the self-contained `--onedir` app, Universal Engine, Tcl/Tk 9 runtime, Python 3.14 DLL, Pillow, `pystray`, assets, licenses, and docs cleanly via `build/installer/generate_release_manifest.py` without bloating `G6KF_RGB_Setup.exe`.
- **Independent Self-Owned Windows Hardware Engine (`engine/`)**: Replaces runtime reliance on `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` via direct `WmiAcpiWin32Transport` communication with Windows inbox `wmiacpi.sys` (`ACPI\PNP0C14\0`, GUID `ABBC0F6D-8EA1-11D1-00A0-C90629100000`, `WMBB / SCMD 0x67`).
- **Modular Multi-Vendor Architecture**: Added `RgbDriver` contract, validation (`engine/drivers/validation.py`), fault-isolated `DriverRegistry`, pure Win32 HID transport (`engine/hardware/hid_win32.py` via `setupapi.dll` + `hid.dll`), Windows 11 Dynamic Lighting probe (`engine/hardware/winrt_lamparray.py`), multi-bus `DiscoveryPipeline`, `UniversalEffectRenderer` across all `60` effects & `11` categories (including pure-Python execution of all `9` `Native CLEVO` modes), `ProfileStore`, coalescing `HardwareWorker`, `MultiDeviceCoordinator`, and `UniversalRgbFacade`.
- **Honest Multi-Vendor Compatibility Matrix (`engine/compatibility/matrix.py`)**: Strict three-tier classification (`Verified` for physically verified Gigabyte G6 KF; `Protocol-supported` / `Experimental` for other models) accessible via **Settings -> Hardware Status -> Diagnostics & Matrix**, plus non-RGB USB HID keyboard filtering (e.g., `VID_1A2C&PID_4224`).
- **Physical Acceptance Verified (`2026-12-02`)**: Verified live Gigabyte G6 KF keyboard colour writes (`#FF0000`, `#00FF00`, `#0000FF`, `#FF6600`, `#815CFF`), hardware brightness (`25%`, `60%`, `100%`), power OFF/ON recovery, 6.0s animation benchmark (`40` commands, `0` errors, `3.91%` avg CPU, BIOS `0x04690025`, `1-Zone RGB`), and elevated isolated `--onefile` EXE launch without proprietary binaries.
- **Engine Documentation & Diagnostics**: Added `engine/README.md`, `ARCHITECTURE.md`, `HARDWARE_PROTOCOL.md`, `COMPATIBILITY.md`, `SAFETY.md`, `TESTING.md`, `DRIVER_DEVELOPMENT.md`, `docs/ORIGINAL_ENGINE_ANALYSIS.md`, and `engine/diagnostics/run_physical_acceptance.py`.

### Changed & Improved
- **Single Active Hardware Engine Architecture**: Retired the legacy `CLEVO_KeyboardColour.exe` / `InsydeDCHU.dll` execution path, `engine/hardware/legacy_cli.py`, `src/device_manager.locate_engine_assets()`, and the dual-backend switcher in Settings so the Universal Independent RGB Engine is the sole active hardware backend across all UI controls, presets, sleep timers, and animations.
- **Proprietary-Free Standalone Builds (`build/build.bat`, `build/build_onefile.bat`)**: Packages `engine` submodules cleanly into PYZ without bundling `CLEVO_KeyboardColour.exe`, `InsydeDCHU.dll`, or `engine/tests`.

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
