<div align="center">

<img src="assets/g6kf_icon_256.png" alt="G6 KF RGB Control Centre" width="104" />

# G6 KF RGB Control Centre

A Windows desktop app for controlling RGB keyboard lighting on compatible GIGABYTE G6 KF laptops.

[![Windows](https://img.shields.io/badge/Windows-10%2F11-blue)](DEVICE_COMPATIBILITY.md)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

</div>

## Download

**[Download G6 KF RGB Control Centre (EXE)](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/tag/v2.0.0)**

Download and run the executable. Administrator permission is required for hardware control.

> Compatibility is limited to supported single-zone CLEVO/GIGABYTE keyboard hardware. See [Device Compatibility](DEVICE_COMPATIBILITY.md).

## Screenshots

| Dark Mode | Light Mode |
|---|---|
| ![Dark Mode](docs/screenshots/home-dark.png) | ![Light Mode](docs/screenshots/home-light.png) |

| Effects | Presets & Scheduler |
|---|---|
| ![Effects](docs/screenshots/effects-dark.png) | ![Presets](docs/screenshots/presets-dark.png) |

<details>
<summary>Settings screenshot</summary>

![Settings](docs/screenshots/settings-dark.png)

</details>

## Features

- **60 lighting effects** across **11 categories** (`Static`, `Breathing`, `Pulse`, `Wave`, `Rainbow`, `Gradient`, `Reactive`, `Animation`, `Single Colour`, `Atmosphere`, and `Native CLEVO`) — see [Effects Reference](docs/EFFECTS_UPGRADE.md).
- **Cycle-synced Random Colour:** smooth or instant random colour cycling on completed cycles across spectrum, presets, or custom palettes.
- **Typing-reactive effects:** zone-wide keystroke glow, pulse, cadence heat, and activity fade via Win32 RawInput.
- **Keyboard device selector:** upward-opening sidebar device switcher with automatic CLEVO/GIGABYTE detection and engine/DLL resolution.
- **Direct Active Lighting navigation:** jump straight from Home's **Effects** button to the currently running effect in Effects Studio.
- **3D keyboard preview:** smooth ~30 FPS live preview paired with a coalesced asynchronous hardware worker (`0.25 s` interval).
- **Colour controls:** HSV wheel, HEX input, RGB steppers, swatches, and master brightness.
- **Presets & scheduler:** save, edit, favourite, duplicate, and schedule lighting presets.
- **System tray:** dynamic Quick Presets, pause/resume/stop controls, and **Off Sleep Timer** synchronization.
- **Idle sleep timer:** dims lighting after configurable inactivity and restores it when input resumes.
- **Dark and light themes:** consistent `1px` borders, verified contrast, unified popup toggle/Escape dismissal, and category scroll reset.
- **Backup and restore:** validated JSON settings import/export.

## Requirements

- Windows 10/11 (64-bit).
- Compatible single-zone keyboard hardware and OEM drivers.
- External CLEVO hardware engine files: `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll`.

The external engine files are not included in GitHub source control or CI builds. See [engine setup](engine/README.md).

## Install and use

1. Download the [standalone EXE](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/tag/v2.0.0) (or build locally with your `engine\` binaries via [`BUILD.md`](BUILD.md)).
2. Run it and approve the administrator prompt.
3. Ensure the required OEM driver and hardware engine are installed or bundled.

Settings and presets are stored locally in `%APPDATA%\G6KF_RGB\`.

## Build from source

See [BUILD.md](BUILD.md) for dependencies and build instructions (`build\build.bat` for `--onedir`, `build\build_onefile.bat` for `--onefile`).

## Compatibility and limitations

- Designed for compatible GIGABYTE G6 KF / CLEVO single-zone keyboards.
- Not a per-key or multi-zone lighting controller.
- Hardware compatibility varies; untested systems are not guaranteed to work.
- The app cannot read back the physical LED state.

See [DEVICE_COMPATIBILITY.md](DEVICE_COMPATIBILITY.md) for details.

## Project information

- [Effects Upgrade Reference](docs/EFFECTS_UPGRADE.md)
- [License](LICENSE) — MIT for project code and original assets.
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Changelog](CHANGELOG.md)
