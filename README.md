<div align="center">

<img src="assets/g6kf_icon_256.png" alt="G6 KF RGB Control Centre Icon" width="104" />

# G6 KF RGB Control Centre

**A modern desktop RGB keyboard control centre for compatible GIGABYTE G6 KF laptops, featuring lighting effects, colour controls, presets, scheduling and system tray automation.**

[![Platform: Windows 10/11](https://img.shields.io/badge/Platform-Windows%2010%2F11%20x64-0078D4?style=flat-square)](DEVICE_COMPATIBILITY.md)
[![Python: 3.12+](https://img.shields.io/badge/Python-3.12%2B-3776AB?style=flat-square)](BUILD.md)
[![License: MIT](https://img.shields.io/badge/License-MIT-green?style=flat-square)](LICENSE)

</div>

---

## Overview

**G6 KF RGB Control Centre** is a lightweight, offline Windows desktop frontend designed for **single-zone backlit keyboards** on compatible **GIGABYTE G6 KF** (CLEVO-based) laptops. It pairs a custom 3D keyboard stage preview and a modern Dark / Light canvas UI with `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` hardware integration.

> ⚠️ **Hardware Compatibility Notice:**  
> This application is built specifically for compatible single-zone CLEVO/GIGABYTE keyboard hardware (`ROOT\WMI\CLEVO_GET` / `ACPI\PNP0C14\0_0` + `InsydeDCHU.dll`). Compatibility with other laptop brands or untested CLEVO configurations is **not guaranteed**. See [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md) for verified details and limitations.

---

## Screenshots

### Command Home (Dark Mode & Light Mode)

| Dark Mode | Light Mode |
| :---: | :---: |
| ![Command Home — Dark Mode](docs/screenshots/home-dark.png) | ![Command Home — Light Mode](docs/screenshots/home-light.png) |

### Effects Studio, Presets & Scheduler, and Settings

| Effects Studio (`Single-Colour` & 55 Effects) | Presets & Automated Scheduler |
| :---: | :---: |
| ![Effects Studio](docs/screenshots/effects-dark.png) | ![Presets & Scheduler](docs/screenshots/presets-dark.png) |

<details>
<summary>View Settings & Hardware Diagnostics screenshot</summary>

![Settings](docs/screenshots/settings-dark.png)

</details>

---

## Key Features

- **Real-Time 3D Keyboard Stage** — Software-rendered keyboard preview (`keyboard_3d.py`) reflecting the active colour and lighting state with async geometry construction.
- **55 Single-Zone Lighting Effects** across 9 categories:
  - **Single-Colour** (`7` effects): *Single Colour Breathing, Pulse, Fade, Wave, Slow Glow, Heartbeat, Shimmer* — animate smoothly while strictly preserving your chosen solid hue.
  - **Native CLEVO** (`9` hardware modes): *Breathe, Fresh Breathe, Colour Transform, Pulsating Blink, Heartbeat, Sakura Transform, Pink Breathe, Sunset Breathe, Sakura Sunset*.
  - **Breathing, Pulse, Rhythm, Spectrum, Transitions, Random & Atmosphere** (`39` software RGB modes including BPM metronomes, colour fades, candlelight, aurora, eclipse, and auto colour-cycle support).
- **Precision Colour Studio** — HSV colour wheel, HEX input, RGB steppers, quick swatches, and master brightness control.
- **Presets & Lighting Scheduler** — Create, edit, favourite, duplicate, and apply named colour presets; schedule automated weekly or one-time lighting actions with conflict detection.
- **System Tray Quick Controls** — Launch minimized, close/minimize to tray, switch lighting or effects, pick directly from dynamic **Quick Presets**, and disable timers anytime via **Off Sleep Timer**.
- **Idle Sleep Timer** — Automatically dims keyboard lighting after configurable user inactivity (`1 min` to `24 h`) via `GetLastInputInfo` and restores lighting when input resumes.
- **Atomic Dark & Light Modes** — Clean theme switching across every page, card, control, dialog, and stationary luminous-wave background layer.
- **Backup & Restore** — Export preferences to JSON and preview/validate imports cleanly before applying.

---

## System Requirements & Drivers

- **OS:** Windows 10 or Windows 11 (64-bit)
- **Permissions:** Administrator privileges (the application auto-requests UAC elevation on launch because ACPI/WMI register writes fail in standard user mode)
- **OEM Driver:** Official GIGABYTE / CLEVO Hotkey & Insyde DCHU keyboard driver installed on compatible hardware
- **External Hardware Engine (`engine/`):** `CLEVO_KeyboardColour.exe` + `InsydeDCHU.dll` placed locally inside `engine/` (see [`engine/README.md`](engine/README.md))

---

## Running & Building

### Option 1 — Run from Source

1. Clone this repository:
   ```bat
   git clone https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre.git
   cd G6-KF-RGB-Control-Centre
   ```
2. Install Python dependencies (Python 3.12+ with Tkinter):
   ```bat
   python -m pip install -r requirements.txt
   ```
3. Place `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` inside `engine\` following [`engine/README.md`](engine/README.md).
4. Launch the application:
   ```bat
   python src\g6kf_rgb_tray.py
   ```

### Option 2 — Build Standalone Windows EXE

Follow [`BUILD.md`](BUILD.md) or run the included PyInstaller script from the repository root:

```bat
build\build.bat
```

Then run the generated executable:

```bat
dist\G6 KF RGB Control Centre\G6 KF RGB Control Centre.exe
```

Preferences and presets are saved locally in `%APPDATA%\G6KF_RGB\` (`effects.json`, `presets.json`).

---

## Project Structure

```text
G6-KF-RGB-Control-Centre/
├── src/                        Core Python application & Tkinter/Canvas UI (20 modules)
│   ├── g6kf_rgb_tray.py        Entrypoint, hardware engine bridge, scheduler, tray, sleep timer
│   ├── effect_library.py       55 effect definitions & RGB frame algorithms
│   ├── ui_shell.py             Main window shell, navigation bar, page transitions
│   ├── ui_atmosphere.py        Fixed single-root luminous wave background layer
│   ├── ui_home.py              Command Home page
│   ├── ui_effects.py           Effects Studio & dynamic parameter inspector
│   ├── ui_library.py           Presets & Scheduler page (+ ui_library_dialogs.py)
│   ├── ui_settings.py          Settings, sleep timer & JSON backup/restore page
│   ├── ui_kit.py / ui_inputs.py / ui_dialogs.py  Custom themed widgets & dialogs
│   ├── keyboard_3d.py / ui_stage.py              3D keyboard preview renderer & stage
│   └── theme.py / icons.py / colorwheel.py / preset_model.py / schedules.py / modern_ui.py
├── assets/                     App icons (.ico/.png) and luminous wave wallpaper
├── engine/                     User-provided hardware engine binaries (gitignored) & setup README
├── build/                      PyInstaller build scripts and icon generator
├── docs/screenshots/           Verified application screenshots
├── BUILD.md                    Detailed reproducible build guide
├── DEVICE_COMPATIBILITY.md     Supported/untested/unsupported hardware matrix & troubleshooting
├── THIRD_PARTY_NOTICES.md      Dependency & external component licensing notices
├── CONTRIBUTING.md             Contribution guidelines
├── SECURITY.md                 Security policy & offline data handling
├── CHANGELOG.md                Verified version history
└── LICENSE                     MIT License (source, docs, and original assets)
```

---

## Troubleshooting & Limitations

- **Single-zone hardware only:** All software effects modulate one global RGB colour (`colour <HEX6>`). Per-key or multi-zone LED addressing is not supported on this hardware interface.
- **No hardware readback:** The CLEVO WMI/DCHU controller does not return the physical LED state; displayed colour and state pills reflect the last commanded software state.
- **Native theme warnings:** Some CLEVO BIOS/EC versions only accept static `colour` commands and reject native firmware `theme` modes — use software-rendered categories (**Single-Colour**, **Breathing**, **Atmosphere**, etc.) instead.

See [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md) for the full troubleshooting table.

---

## Contributing & License

- **License:** Original source code, build scripts, documentation, and bundled original artwork are released under the **MIT License** — see [`LICENSE`](LICENSE). Third-party Python packages and non-redistributable external hardware binaries (`CLEVO_KeyboardColour.exe`, `InsydeDCHU.dll`) are documented in [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md).
- **Contributing:** See [`CONTRIBUTING.md`](CONTRIBUTING.md).
- **Security:** See [`SECURITY.md`](SECURITY.md).

## Credits

- **Author:** Krish Kumar Saw (`@krishkumarsaw`)
- **Backend CLI Attribution:** Uses the external [`DeviceIoControl/CppKeyboardColour`](https://github.com/DeviceIoControl/CppKeyboardColour) command-line interface when installed locally.
