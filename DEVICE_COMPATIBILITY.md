# Device Compatibility

> **Disclaimer:** **G6 KF RGB Control Centre** uses the modular Universal Independent RGB Engine (`engine/`) with strict three-tier verification (`Verified` / `Protocol-supported` / `Experimental`). Only tested hardware claims `Verified` status; see [`engine/COMPATIBILITY.md`](engine/COMPATIBILITY.md) and **Settings -> Hardware Status -> Diagnostics & Matrix**.

---

## 1. Verified Primary Target Configuration (Gigabyte G6 KF)

| Component | Details |
| :--- | :--- |
| **Target Laptop** | **GIGABYTE G6 KF** (CLEVO-based chassis, BIOS FD12, PCI `A5531558`, single-zone RGB keyboard `*PNP0303`) |
| **Verification Tier** | **Verified** (physical hardware & elevated `--onefile` EXE acceptance passed `2026-12-02`) |
| **Operating System** | Windows 11 (64-bit) |
| **Active Control Engine** | **Universal Independent Engine** (`ClevoAcpiWmiDriver` -> Win32 `advapi32.dll` -> `wmiacpi.sys`; sole active backend) |
| **Hardware Bus** | Windows ACPI-WMI (`ACPI\PNP0C14\0`, GUID `ABBC0F6D-8EA1-11D1-00A0-C90629100000`, method `WMBB` -> `SCMD 0x67`, BRG color order) |
| **Observed Telemetry** | BIOS Features `0x52 = 0x04690025`; Keyboard Type `0x0D = 1-Zone RGB`; `40` HW commands, `0` errors |
| **Privilege Requirement** | **Windows Administrator** (required by Windows `wmiacpi.sys`; standard USB HID drivers run unprivileged) |

---

## 2. Other Compatible Devices (`Protocol-supported` / `Experimental`)

The Universal Independent Engine (`engine/`) uses modular hardware drivers with strict verification tiers (see [`engine/COMPATIBILITY.md`](engine/COMPATIBILITY.md)):

- **Protocol-supported (untested on live hardware here):** Other GIGABYTE G5/G7/Clevo/Tongfang WMBB chassis (`1-Zone` / `3-Zone` KBTP), Windows 11 Dynamic Lighting (`LampArray`), QMK/VIA RawHID (`0xFF60`), ASUS ROG/TUF Aura (`0x5D`), Lenovo Legion 4-Zone (`0xCC 0x16`), and Razer Chroma (`90-byte` HID).
- **Experimental (safe read-only stubs):** Gigabyte AORUS USB HID (`0x1044`), Corsair, Logitech, SteelSeries, MSI, HP OMEN, and Dell Alienware AlienFX.

---

## 3. Known Unsupported Hardware & Configurations

- **Standard non-RGB USB HID keyboards** (e.g., `VID_1A2C&PID_4224`): Automatically detected and excluded with an explicit explanation in UI Diagnostics (`Standard USB HID keyboard, no RGB interface`).
- **Linux / macOS:** Not supported (`winreg`, `ctypes.windll`, `advapi32.dll` ACPI-WMI, `hid.dll`, and `pystray._win32` require Windows 10/11).
- **Non-elevated sessions on internal ACPI-WMI keyboards:** Writing via Windows `wmiacpi.sys` requires Administrator privileges. USB HID devices run unprivileged.

---

## 4. Requirements & Dependencies

1. **Windows 10 / 11 (64-bit)**.
2. **Administrator privileges** for internal ACPI-WMI keyboard writes (`wmiacpi.sys` returns `Win32 Error 5` when unelevated).
3. **Standard Windows Inbox Drivers (`wmiacpi.sys`, `hid.dll`)** — zero proprietary `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll` binaries needed!

---

## 5. Hardware Limitations & Readback Behavior

- **No physical colour readback on G6 KF:** The `SCMD 0x67` ACPI-WMI interface is write-only for active colour; UI previews and status lines show the last transmitted software colour honestly.
- **Hardware write cadence:** Animations update the 3D preview at `~30 FPS` (`0.033 s`) while coalescing hardware writes in `HardwareWorker` at `0.25 s` intervals (`0.75 s` smoothstep static transitions).
- **Safety-limited strobe:** `strobe` caps flash frequency at `2 Hz` (`flash_limit_hz = 2`).

---

## 6. Troubleshooting

| Symptom | Likely Cause | Fix |
| :--- | :--- | :--- |
| **"Needs admin" status / Win32 Error 5** | Not running elevated | Right-click -> **Run as administrator** (or approve UAC prompt on startup). |
| **External keyboard listed under Unsupported** | Standard HID keyboard with no RGB interface (e.g., `1A2C:4224`) | Expected behavior; standard keyboards without RGB interfaces cannot be RGB-controlled. |
| **Hardware write fails or hardware unavailable** | Device lacks supported ACPI-WMI or HID protocol | Open **Settings -> Hardware Status -> Diagnostics & Matrix** to inspect detected interfaces. |
