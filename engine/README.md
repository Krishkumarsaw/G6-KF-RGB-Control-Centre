# Independent Universal Windows RGB Engine (`engine/`)

## Overview

The `engine` package replaces the external proprietary binaries (`CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll`) with a 100% self-owned, open, modular Python + Win32 hardware engine for the **G6 KF RGB Control Centre** and compatible Windows RGB hardware.

### Core Design Goals
- **Zero proprietary runtime dependency:** Directly drives Gigabyte G6 KF / Clevo-ODM firmware via Microsoft's inbox `wmiacpi.sys` WMI data block (`ABBC0F6D-8EA1-11D1-00A0-C90629100000`, method `WMBB`) using standard Win32 `advapi32.dll` APIs.
- **Universal multi-bus driver architecture:** Supports ACPI-WMI, USB HID (`setupapi.dll` + `hid.dll`, no `hidapi` C dependency), and Windows 11 Dynamic Lighting (`LampArray`, HID UsagePage `0x0059`).
- **Strictly honest compatibility reporting:** Never marks untested drivers as verified and never guesses undocumented hardware writes.
- **Standalone PyInstaller packaging:** Bundles cleanly inside the single-file `.exe` without including `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll`.

## Directory Layout

- `core/`: Immutable types (`DeviceCapabilities`, `DriverMatch`, `RgbColor`, `CompatibilityStatus`), colour helpers, configuration, and typed errors.
- `protocols/`: Documented low-level protocol encoders & safety allowlists (`clevo_ec.py`, `acpi_wmi.py`, `hid_packets.py`).
- `hardware/`: Concrete OS/mock transports (`wmi_acpi_win32.py`, `hid_win32.py`, `winrt_lamparray.py`, `mock_transport.py`, `legacy_cli.py`).
- `discovery/`: Read-only multi-bus hardware enumeration (`smbios.py`, `acpi_wmi_enum.py`, `hid_enum.py`, `usb_ids.py`, `pipeline.py`).
- `drivers/`: `RgbDriver` ABC, contract validator (`validation.py`), fault-isolated `DriverRegistry`, and manufacturer/protocol drivers (`clevo/`, `gigabyte/`, `asus/`, `lenovo/`, `razer/`, `generic/`, `windows_native/`, `corsair/`, `logitech/`, `steelseries/`, `msi/`, `hp/`, `dell/`, `example_driver.py`).
- `effects/`: Capability-adaptive rendering across all 60 effects & 11 categories (including all 9 `Native CLEVO` modes).
- `profiles/`: Isolated per-device lighting profiles and optional synchronized device groups.
- `workers/`: Single-owner `HardwareWorker` threads with bounded 1-slot coalescing, `MultiDeviceCoordinator`, and `AnimationController`.
- `communication/`: High-level `UniversalRgbFacade` supporting runtime switching between `independent` and `legacy` modes.
- `compatibility/`: Live compatibility matrix (`Verified` / `Protocol-supported` / `Experimental`).
- `diagnostics/`: Structured diagnostics (`probe.py`), physical PoC (`poc_hardware.py`), and physical acceptance suite (`run_physical_acceptance.py`).
- `tests/`: Automated unit & mock integration suite (`python -m unittest discover -s engine\tests -v`).

## Quick Start

```powershell
# Run automated unit and mock integration suite
python -m unittest discover -s engine\tests -v

# Run live non-elevated detection diagnostics
python engine\diagnostics\poc_hardware.py --mock

# Run physical acceptance verification on Gigabyte G6 KF (requires Administrator)
engine\diagnostics\run_acceptance_admin.bat
```
