# Device Compatibility

> **Disclaimer:** This project is built specifically for compatible **single-zone CLEVO/GIGABYTE** laptop keyboard hardware controlled through `CLEVO_KeyboardColour.exe` (`CppKeyboardColour`) and `InsydeDCHU.dll`. Hardware behavior varies across BIOS revisions, EC firmware, and keyboard hardware types. Compatibility on untested laptop models is **not guaranteed**.

---

## 1. Confirmed / Primary Target Configuration

| Component | Details |
| :--- | :--- |
| **Target Laptop** | **GIGABYTE G6 KF** (CLEVO-based chassis, single-zone backlit keyboard) |
| **Operating System** | Windows 11 (64-bit, tested environment) |
| **Control Interface** | `CLEVO_KeyboardColour.exe` (`1.26.0905`) + `InsydeDCHU.dll` (`1.0.0.1`) |
| **Hardware Bus** | Windows WMI `ROOT\WMI` (`CLEVO_GET`, instance `ACPI\PNP0C14\0_0`, method `SetKBLED`) & Insyde DCHU (`SetDCHU_Data`) |
| **Privilege Requirement** | **Windows Administrator** (auto-requests UAC elevation at launch) |

---

## 2. Potentially Compatible Devices (**Untested**)

The underlying backend (`CLEVO_KeyboardColour.exe` + `InsydeDCHU.dll`) targets CLEVO OEM WMI/ACPI keyboard controllers. The following may work partially or fully, **but have NOT been tested by this project**:

- Other GIGABYTE **G5 / G6 / G7** series models built on CLEVO barebones with single-zone RGB or solid backlight.
- Other CLEVO / Tongfang OEM laptops using `ACPI\PNP0C14\0_0` (`CLEVO_GET` / `SetKBLED`) and `InsydeDCHU.dll`.

> ⚠️ Some CLEVO BIOS versions support static `colour <HEX6>` and `backlight on|off`, while rejecting certain hardware `theme <mode>` commands (`"<mode> animation is not supported on this system."` or `"This operation is not supported on this keyboard type."`). Software-rendered effects in **Effects Studio** bypass firmware theme support by sending coalesced `colour <HEX6>` updates at `0.25 s` intervals.

---

## 3. Known Unsupported Hardware & Configurations

- **Non-CLEVO / non-Insyde laptops** (e.g., ASUS Armoury Crate / Aura, Lenovo Legion / Vantage, MSI SteelSeries / Mystic Light, Razer Synapse, HP Omen, Dell AlienwareFX, Apple MacBooks).
- **Per-key RGB / 4-zone hardware control**: While `CLEVO_KeyboardColour.exe` exposes internal CLI hooks (`colours`, `lightbar`), **G6 KF RGB Control Centre** targets **single-zone global keyboard colour** on confirmed GIGABYTE G6 KF hardware (`ACPI\*PNP0303` + `InsydeDCHU.dll`). Generic USB HID keyboards detected in PnP are filtered out from controllable device selection cleanly. Per-key addressing is not implemented.
- **Linux / macOS**: Not supported (`winreg`, `ctypes.windll`, WMI/DCHU, and `pystray._win32` depend on Windows 10/11).
- **Standard (non-Administrator) Windows sessions without UAC approval**: WMI/DCHU register writes fail without elevated privileges.

---

## 4. Requirements & Dependencies

1. **Windows 10 / 11 (64-bit)**.
2. **Administrator privileges** — the app checks `IsUserAnAdmin()` and invokes UAC elevation on startup because `CLEVO_KeyboardColour.exe` requires elevated WMI/DCHU access.
3. **OEM Hotkey / Control Center / Insyde DCHU Driver** — if GIGABYTE/CLEVO ACPI & DCHU drivers are missing or disabled in BIOS/Device Manager, the engine will exit with `"This system is not supported."`.
4. **Local `engine/` binaries** — `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` must sit beside the app (see [`engine/README.md`](engine/README.md)).

---

## 5. Hardware Limitations & Readback Behavior

- **No hardware colour readback**: The CLEVO WMI/DCHU keyboard interface is write-only; software effects, the topbar pill, and the 3D keyboard preview reflect the active software state, not hardware sensor readback (as noted in the UI status: *"CLEVO accepted global colour output; physical result has no readback."*).
- **Hardware write cadence**: Software animations update the 3D preview at ~30 FPS (`0.033 s`) while coalescing asynchronous `CLEVO_KeyboardColour.exe` writes at `0.25 s` intervals with `0.75 s` smoothstep static transitions to avoid saturating the EC/WMI bus.
- **Safety-limited strobe**: The `strobe` effect caps flash rate at `2 Hz` (`ENGINE_DEFAULTS['flash_limit_hz'] = 2`).

---

## 6. Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| **"Engine missing" / "DLL missing"** | `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll` not in `engine/` | Follow [`engine/README.md`](engine/README.md) to place both files in `engine/`. |
| **"Needs admin" / UAC prompt on startup** | Not running elevated | Approve the UAC elevation prompt so the engine can write ACPI/WMI registers. |
| **Native theme shows "Unsupported" alert** | BIOS/EC does not implement that native `theme` mode | Switch to any software effect (**Single-Colour**, **Breathing**, **Atmosphere**, etc.), which use `colour <HEX6>` instead of firmware themes. |
| **"This system is not supported."** | Missing CLEVO WMI `ACPI\PNP0C14\0_0` device or unsupported hardware | Verify GIGABYTE Control Center / OEM ACPI hotkey driver is installed; otherwise hardware is incompatible. |
| **Windows Defender flags unsigned engine binary** | Neither `CLEVO_KeyboardColour.exe` nor PyInstaller EXE is Authenticode-signed | Review source and build locally from [`BUILD.md`](BUILD.md). |
