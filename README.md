<div align="center">

<img src="assets/g6kf_icon_256.png" alt="G6 KF RGB Control Centre" width="104" />

# G6 KF RGB Control Centre

A Windows desktop app for controlling RGB keyboard lighting on compatible GIGABYTE G6 KF laptops.

[![Windows](https://img.shields.io/badge/Windows-10%2F11-blue)](DEVICE_COMPATIBILITY.md)
[![License](https://img.shields.io/badge/License-MIT-green)](LICENSE)

</div>

## Download

**[Download G6 KF RGB Control Centre (EXE)](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/tag/v1.0.0)**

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

- **55 lighting effects** across 9 categories, including Single-Colour effects.
- **3D keyboard preview** showing the current software lighting state.
- **Colour controls:** colour wheel, HEX, RGB and brightness.
- **Presets:** save, edit, favourite and quickly apply lighting presets.
- **Scheduler:** automate lighting actions.
- **System tray:** quick presets and sleep timer controls.
- **Idle sleep timer:** dim lighting after inactivity.
- **Dark and light themes.**
- **Backup and restore** settings and presets.

## Requirements

- Windows 10/11 (64-bit).
- Compatible single-zone keyboard hardware and OEM drivers.
- External CLEVO hardware engine files: `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll`.

The external engine files are not included. See [engine setup](engine/README.md).

## Install and use

1. Download the [standalone EXE](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/tag/v1.0.0).
2. Run it and approve the administrator prompt.
3. Ensure the required OEM driver and hardware engine are installed.

Settings and presets are stored locally in `%APPDATA%\\G6KF_RGB\\`.

## Build from source

See [BUILD.md](BUILD.md) for dependencies and build instructions.

## Compatibility and limitations

- Designed for compatible GIGABYTE G6 KF / CLEVO single-zone keyboards.
- Not a per-key or multi-zone lighting controller.
- Hardware compatibility varies; untested systems are not guaranteed to work.
- The app cannot read back the physical LED state.

See [DEVICE_COMPATIBILITY.md](DEVICE_COMPATIBILITY.md) for details.

## Project information

- [License](LICENSE) — MIT for project code and original assets.
- [Third-party notices](THIRD_PARTY_NOTICES.md)
- [Contributing](CONTRIBUTING.md)
- [Security](SECURITY.md)
- [Changelog](CHANGELOG.md)

