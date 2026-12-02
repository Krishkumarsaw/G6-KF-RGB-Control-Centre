<div align="center">

<img src="assets/g6kf_icon_256.png" alt="G6 KF RGB Control Centre" width="104" />

# G6 KF RGB Control Centre

A Windows desktop app for controlling RGB keyboard lighting on compatible GIGABYTE G6 KF laptops.

[![Windows](https://img.shields.io/badge/Windows-10%2F11-blue)](DEVICE_COMPATIBILITY.md)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

</div>

## Download

**[Download G6KF_RGB_Setup.exe (Automatic Windows Installer)](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe)**

`G6KF_RGB_Setup.exe` is a tiny (< 350 KB) single-window automatic installer:
1. Opens one dark-themed installation window and connects automatically to GitHub Releases.
2. Downloads the verified application payload archive (`G6KF_RGB_AppPayload_v3.0.0.zip`) and `SHA256SUMS.txt`.
3. Verifies the SHA-256 hash before extracting or installing anything.
4. Installs the application, creates Start Menu & Desktop shortcuts, registers Add/Remove Programs (`Uninstall.exe`), preserves user profiles in `%APPDATA%\G6KF_RGB\`, and cleans up all temporary files.

- **Verification & Notes:** [`SHA256SUMS.txt`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/SHA256SUMS.txt) • [All Releases](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases) • [Installation Guide](INSTALLATION_GUIDE.md)

> Administrator permission is requested only at app launch when controlling internal ACPI-WMI hardware (`wmiacpi.sys`). See [Device Compatibility](DEVICE_COMPATIBILITY.md).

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
- **Keyboard device selector:** upward-opening sidebar device switcher powered by the self-contained Universal Independent RGB Engine (`engine/`).
- **Direct Active Lighting navigation:** jump straight from Home's **Effects** button to the currently running effect in Effects Studio.
- **3D keyboard preview:** smooth ~30 FPS live preview paired with a coalesced asynchronous hardware worker (`0.25 s` interval).
- **Colour controls:** HSV wheel, HEX input, RGB steppers, swatches, and master brightness.
- **Presets & scheduler:** save, edit, favourite, duplicate, and schedule lighting presets.
- **System tray:** dynamic Quick Presets, pause/resume/stop controls, and **Off Sleep Timer** synchronization.
- **Idle sleep timer:** dims lighting after configurable inactivity and restores it when input resumes.
- **Dark and light themes:** consistent `1px` borders, verified contrast, unified popup toggle/Escape dismissal, and category scroll reset.
- **Backup and restore:** validated JSON settings import/export.

## Requirements

- Windows 10 (1809 / build 17763+) or Windows 11 (64-bit).
- Compatible RGB keyboard hardware (verified on GIGABYTE G6 KF via Windows inbox `wmiacpi.sys`; see [engine/COMPATIBILITY.md](engine/COMPATIBILITY.md)).
- Administrator elevation when controlling internal ACPI-WMI keyboards.
- **Zero external or proprietary runtime binaries needed:** `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` have been completely removed and replaced by `engine/`.

## Install and use

1. Download and run [`G6KF_RGB_Setup.exe`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe).
2. The single-window installer automatically downloads, verifies (`SHA-256`), extracts, and installs the application cleanly into `%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre`.
3. Click **Launch application** (or open from Start Menu / Desktop) and approve the Windows UAC prompt for ACPI-WMI keyboard writes.

Settings and presets are stored locally in `%APPDATA%\G6KF_RGB\`.

## Build from source

See [BUILD.md](BUILD.md) for dependencies and build instructions (`build\build.bat` for `--onedir`, `build\build_installers.bat` for `G6KF_RGB_Setup.exe` + payload ZIP).

## Compatibility and limitations

- Verified on **GIGABYTE G6 KF** single-zone RGB laptops; extensible architecture in `engine/` supports additional adapters cleanly (`Protocol-supported` / `Experimental` tiers).
- Physical hardware LED state cannot be read back on write-only ACPI-WMI keyboards.

See [DEVICE_COMPATIBILITY.md](DEVICE_COMPATIBILITY.md) and [engine/COMPATIBILITY.md](engine/COMPATIBILITY.md) for details.

## Project information

- [Effects Upgrade Reference](docs/EFFECTS_UPGRADE.md)
- [License](LICENSE) — MIT for project code and original assets.
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Changelog](CHANGELOG.md)
