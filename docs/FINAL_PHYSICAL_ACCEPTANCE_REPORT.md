# Final Physical Acceptance Verification Report — Gigabyte G6 KF Independent RGB Engine

- **Date & Time:** `2026-12-02 13:08:17`
- **Target Hardware:** `GIGABYTE G6 KF` (BIOS `FD12`, PCI Subsystem `A5531558`, Keyboard `*PNP0303`, Windows 11)
- **Telemetry Artifact:** [`engine/diagnostics/last_physical_acceptance.json`](../engine/diagnostics/last_physical_acceptance.json)
- **Final Compatibility Classification:** **`Verified`** (promoted from `Protocol-supported` strictly for Gigabyte G6 KF; all untested models remain `Protocol-supported` or `Experimental`)
- **Release Status:** Staging complete in development copy; **no GitHub push or public release published** (awaiting user approval).

---

## 1. Required Physical Acceptance Checklist Validation

| # | Check | Observed JSON Step / Telemetry | User Visual Confirmation | Status |
| :- | :--- | :--- | :--- | :--- |
| 1 | **Hardware Discovery & Non-RGB Rejection** | Detected `clevo_internal_kb` (`GIGABYTE G6 KF Keyboard`, `Windows ACPI-WMI (WMBB)`, `*PNP0303`); rejected standard HID `1A2C:4224` cleanly | Confirmed | **PASS** |
| 2 | **Driver Initialization & Firmware Queries** | `initialize_device` -> `ok: true`; `bios_features_1 = 0x04690025`; `keyboard_type = 1-Zone RGB` (`CC20` `0x0D` / `PK0D[0x0F]=0x06`); Master Enable `0xE007F001` | Confirmed | **PASS** |
| 3 | **Direct RGB Colour Changes** | `static_Red` (`#FF0000`), `static_Green` (`#00FF00`), `static_Blue` (`#0000FF`), `static_Orange` (`#FF6600`), `restore_#815CFF` -> all `ok: true` | All keyboard colours worked correctly | **PASS** |
| 4 | **Hardware Brightness Scaling** | `brightness_25` (`25%`), `brightness_60` (`60%`), `brightness_100` (`100%`) -> all `ok: true` | Brightness changes worked correctly | **PASS** |
| 5 | **Power OFF -> ON Recovery** | `power_off_on_recovery` (`0x40000000` -> `0x40010000` + master enable & restore) -> `ok: true` | Keyboard OFF/ON worked correctly | **PASS** |
| 6 | **Continuous Multi-Effect Animations** | `sustained_animation_benchmark` (`6.0s` across `breathe`, `colourtransform`, `rainbow_wave`) -> `ok: true`, `40` commands sent, `0` failed, `1` coalesced frame, `cpu_time_s = 0.234s` (`3.91%` avg CPU) | Animations worked smoothly without lag | **PASS** |
| 7 | **Elevated Standalone `--onefile` EXE** | Tested `dist\G6 KF RGB Control Centre.exe` (`21,831,039` bytes) copied into isolated temp folder (`g6kf_standalone_verify_qsu8xt7j`) with `companion_proprietary_files_present: false` under Admin context -> `stayed_alive_3_5s: true` (`elapsed_s = 3.61`, `early_exit_code = null`) | Passed elevated launch & independent execution | **PASS** |
| 8 | **Proprietary Binary Exclusion Audit** | PyInstaller PKG TOC check confirmed `[]` entries for `CLEVO_KeyboardColour.exe`, `InsydeDCHU.dll`, or `AcpiBridge.sys`; `67` independent `engine.*` modules bundled | Confirmed | **PASS** |
| 9 | **Original Project Untouched** | Original Downloads folder verified intact (`54` files, all sentinel SHA-256 hashes unchanged) | Confirmed | **PASS** |

---

## 2. Observed Telemetry Caveats (Recorded Literally)

1. **`last_physical_acceptance.json` trailing line 93 truncation:** All `11` acceptance `steps`, `metrics`, `exe_test`, and `"success": true` serialized completely before `json.dump` encountered the unserialized `DeviceCapabilities` dataclass inside `"detection.devices[0].capabilities"` at line 93. The file was left unmodified as evidence and was **not** altered after the physical run.
2. **`memory_start_mb` / `memory_end_mb` reading `0.0`:** Because `psapi.GetProcessMemoryInfo` in the one-off acceptance helper omitted 64-bit `argtypes` for `(HANDLE)-1`, Windows returned `0.0` MB in JSON for that metric field. Bounded memory usage was validated separately by `tracemalloc` in `test_effects_and_workers.py` (`< 25 MB` peak allocation across sustained animation loop).
3. **Note on Rebuilding Local EXE after Status Promotion:** The tested `--onefile` binary (`21,831,039` bytes) remains untouched in `dist\G6 KF RGB Control Centre.exe`. Source files (`engine/compatibility/matrix.py`, `engine/discovery/pipeline.py`, `engine/communication/facade.py`, `engine/discovery/usb_ids.py`, `src/g6kf_rgb_tray.py`, tests, and docs) now promote Gigabyte G6 KF to `Verified`; re-run `build\build_onefile.bat` only when you approve building a release executable with the updated `Verified` label.

---

## 3. Scope Boundaries Maintained

- Hardware protocol (`engine/protocols/clevo_ec.py`, `acpi_wmi.py`) and core transports (`wmi_acpi_win32.py`, `hid_win32.py`) were **not** altered after physical acceptance passed.
- Non-G6 KF devices (`Gigabyte G5/G7/Clevo`, `QMK/VIA`, `ASUS Aura`, `Lenovo Legion`, `Razer Chroma`, `Windows LampArray`) remain conservatively marked **`Protocol-supported`**, and unverified HID/WMI stubs (`Corsair`, `Logitech`, `SteelSeries`, `MSI`, `HP OMEN`, `Dell AlienFX`, `Gigabyte AORUS HID`) remain **`Experimental`**.
- **No release has been published and no Git remote push has occurred.**
