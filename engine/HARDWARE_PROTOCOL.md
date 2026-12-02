# Gigabyte G6 KF Keyboard RGB Hardware Protocol

This document records the hardware communication protocol for the **GIGABYTE G6 KF** single-zone RGB keyboard, strictly separating **verified findings** from **assumptions / unverified behaviour** and noting the exact provenance of every command.

---

## 1. Target Hardware Identification (Verified on Local Host)

Verified read-only on this machine via Windows Registry, PnP enumeration, and ACPI tables:

| Property | Observed Value | Source |
| :--- | :--- | :--- |
| **System Manufacturer** | `GIGABYTE` | `HKLM\HARDWARE\DESCRIPTION\System\BIOS` (`SystemManufacturer`), `Win32_ComputerSystem` |
| **System Product Name** | `G6 KF` | `HKLM\HARDWARE\DESCRIPTION\System\BIOS` (`SystemProductName`), `Win32_ComputerSystem` |
| **BIOS Version / Date** | `FD12` (`06/25/2025`, Insyde Corp.) | `Win32_BIOS`, Registry BIOS |
| **PCI Subsystem ID** | `SUBSYS_A5531558` (`VEN=0x1558` CLEVO, `MODEL=0xA553`) | `Win32_PnPEntity` (`PCI\VEN_8086&DEV_519D&SUBSYS_A5531558...`) |
| **Internal Keyboard PnP** | `Standard PS/2 Keyboard` (`ACPI\MSFT0001\4&1CCD93B6&0`) | `Get-PnpDevice`, Class `{4D36E96B-E325-11CE-BFC1-08002BE10318}` |
| **ACPI WMI Device** | `ACPI\PNP0C14\0` (`WMI_`, `_WDG` method `BB`) | `Get-PnpDevice`, DSDT `HKLM\HARDWARE\ACPI\DSDT\INSYDE\ADL-P-M\00000002` |
| **ACPI DCHU Device** | `ACPI\CLV0001\1` (`AcpiBridge.sys` v1.0.0.8) & `ACPI\CLV0002\1` | `Get-PnpDevice`, `AcpiBridge.inf` |
| **ACPI Embedded Controller** | `ACPI\PNP0C09\4&1CCD93B6&0` | `Get-PnpDevice`, DSDT (`\_SB.PC00.LPCB.EC__`) |
| **External USB HID Keyboards** | Filtered out cleanly (no CLEVO RGB interface) | PnP / Registry scan |

---

## 2. Firmware Architecture (Verified in G6 KF BIOS `FD12` DSDT)

Inspection of this laptop's live ACPI DSDT (`HKLM\HARDWARE\ACPI\DSDT\INSYDE\ADL-P-M\00000002`) confirms that **both** firmware entry points converge onto the exact same `PATM`-synchronized ACPI methods (`CPKG`, `OCWR`, `CC20`/`CC30`, `GCMD`, `SCMD`):

```text
Path 1 (Windows Inbox ACPI-WMI — Independent Engine Primary Path):
  User Space (Administrator)
    -> advapi32.dll: WmiOpenBlock / WmiExecuteMethodW / WmiQueryAllDataW
      -> wmiacpi.sys (Microsoft inbox ACPI-WMI mapper for ACPI\PNP0C14\0)
        -> DSDT \_SB.WMI_.WMBB(Arg0=0, Arg1=MethodId, Arg2=UInt32/Buffer)
          -> Acquire(EC__.PATM) -> GCMD / SCMD / CC20 -> EC__.ECMD(...) -> EC Mailbox

Path 2 (OEM DCHU Bridge — Original Engine Path):
  CLEVO_KeyboardColour.exe -> InsydeDCHU.dll -> DeviceIoControl(0x322400)
    -> AcpiBridge.sys (ACPI\CLV0001\1, GUID {86994c74-ad43-4812-b7e7-0c420b5c5fd7})
      -> DSDT \_SB.DCHU._DSM(UUID=93f224e4-fbdc-4bbf-add6-db71bdc0afad, Rev=0, Func=cmd, Pkg)
        -> Acquire(EC__.PATM) -> GCMD / SCMD / CC30 -> EC__.ECMD(...) -> EC Mailbox

Path 3 (Linux Direct EC Reference — smairio/gigactl):
  EC ports 0x62/0x66 (or ec_sys) -> Mailbox offsets 0xF8..0xFD (FCMD, FDAT, FBUF, FBF1..3)
```

### Why `CLEVO_GET` Is Absent in `ROOT\WMI` on This System
- `CLEVO_GET` only appears under `ROOT\WMI` when `clevomof.dll` is registered in `HKLM\SYSTEM\CurrentControlSet\Services\WmiAcpi\MofImagePath`.
- On this Gigabyte G6 KF (`Control Center Package v6.085`), `WmiAcpi` has no `MofImagePath`.
- However, `wmiacpi.sys` **still** exposes the underlying ACPI WMI GUID **`ABBC0F6D-8EA1-11D1-00A0-C90629100000`** (proven by `WmiOpenBlock` returning `ERROR_ACCESS_DENIED (5)` rather than `ERROR_WMI_GUID_NOT_FOUND (4200)` in a non-admin shell, and verified in DSDT `_WDG` mapping GUID `ABBC0F6D-8EA1-11D1-00A0-C90629100000` to method `BB` -> `WMBB`).
- Calling `WmiOpenBlock` + `WmiExecuteMethodW` directly by GUID requires **zero proprietary DLLs** (`InsydeDCHU.dll` and `clevomof.dll` are not needed) and uses only Microsoft's built-in `advapi32.dll` and `wmiacpi.sys`.

---

## 3. Verified Commands (`WMBB` / `SCMD` / `GCMD` / `CC20`)

All commands below were cross-verified between:
1. Live Gigabyte G6 KF (`FD12`) DSDT AML (`WMBB`, `GCMD`, `SCMD`, `CC20`, `PK0D`)
2. `smairio/gigactl` (`docs/PROTOCOL.md`, `daemon/gigactld/keyboard.py`, verified on Gigabyte G6 KF)
3. `DeviceIoControl/CppKeyboardColour` (`InsydeDeviceChannel.cpp`, `KeyboardDevice.cpp`, `ColourFactory.cpp`)
4. `chiragkoyande/luma-alg_rgb` (`docs/PROTOCOL.md`, `kernel/alg_rgb.c`)
5. `silent-ram/ClevoLEDKeyboardControl` (`docs/reverse-engineering/SCMD-WMI.asl`, `SCMD-DCHU.asl`)

### 3.1 Read / Query Commands (`GCMD` & `CC20`)

| Method ID (`Arg1`) | `Arg2` | DSDT Path | Meaning | Risk / Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| `0x52` (`82`) | `0` | `GCMD` -> `Return(PSF1)` | BIOS Features 1 integer bitmask (`0x00400000` = 3-zone, `0x40000000` = white-only) | Passive ACPI read (zero EC writes); verified in DSDT & `gigactl` |
| `0x60` (`96`) | `0` | `GCMD` -> `PSF4 \| ((EC.RINF & 0x10) << 16)` | Extended platform feature flags | Passive ACPI/EC field read; verified in DSDT |
| `0x0D` (`13`) | `0` | `CC20` -> `PK0D` | 256-byte specs buffer; byte `0x0F` = `EC.KBTP` (`0x06` = 1-zone RGB); bytes `0x02..0x0B` = `KLCR/G/B`, `KBBH` | Executes `ECMD([2, 0x80, 0xD7])` + reads EC RAM3; note `gigactl` reports `0xFE0B0380` mirror colour bytes read back stale after boot |

### 3.2 Keyboard RGB Control Commands (`SCMD`, Method ID `0x67` / `103`)

`WMBB(0, 0x67, uint32_payload)` dispatches `SCMD(0x67, ARGS)` with 32-bit unsigned integer `ARGS` (little-endian 4-byte layout `[b0, b1, b2, b3]`):

Let `Local7 = (ARGS >> 28) & 0x0F`, `Local4 = (ARGS >> 24) & 0x0F`, `Local3 = (ARGS >> 16) & 0xFF`.

| Operation | `uint32` Payload Formula | DSDT AML Execution | EC Mailbox Equivalent (`gigactl`) | Verification Status |
| :--- | :--- | :--- | :--- | :--- |
| **Master Enable** | `0xE007F001` | `Local7=0xE` -> `Local1=0x3F` -> `ECMD([3,0,0xC4,0x0C,0x3F])` | `FDAT=0x0C, FBUF=0x3F, FCMD=0xC4` | Verified in DSDT & `gigactl` (required after boot/resume; EC ignores LED writes without it); physical Windows test pending |
| **Master Disable** | `0xE0003001` | `Local7=0xE` -> `Local1=0x20` -> `ECMD([3,0,0xC4,0x0C,0x20])` | `FDAT=0x0C, FBUF=0x20, FCMD=0xC4` | Verified in DSDT & `gigactl`; physical Windows test pending |
| **Set Single-Zone RGB** | `0xF0000000 \| ((B & 0xFF) << 16) \| ((R & 0xFF) << 8) \| (G & 0xFF)` | `Local7=0xF, Local4=0` -> `ECMD([5,0,0xCA,0x03,B,R,G])` | `FDAT=0x03, FBUF=B, FBF1=R, FBF2=G, FCMD=0xCA` | Verified in DSDT, `gigactl`, `CppKeyboardColour`; physical Windows test pending |
| **Set Hardware Brightness** | `0xF4000000 \| (level & 0xFF)` (`0..255`) | `Local7=0xF, Local4=4` -> `ECMD([5,0,0xCA,0x06,level,...])` | `FDAT=0x06, FBUF=level, FCMD=0xCA` | Verified in DSDT & `gigactl`; physical Windows test pending |
| **Hardware Brightness Step (Alt)** | `0xD0000000 \| ((step & 0x0F) << 12)` (`step` 0=255..9=30) | `Local7=0xD` -> `ECMD([3,0,0xC4,0x02,255 - step*25])` | `FDAT=0x02, FBUF=val, FCMD=0xC4` | Verified in DSDT; untested on G6 KF (prefer `0xF4`) |
| **Hardware Power ON** | `0x40010000` | `Local7=4, Local3=1` -> `ECMD([2,0,0xC4,0x0D])` | `FDAT=0x0D, FCMD=0xC4` | Verified in DSDT; physical test needed to compare against `0xE007F001` |
| **Hardware Power OFF** | `0x40000000` | `Local7=4, Local3=0` -> `ECMD([2,0,0xC4,0x0E])` | `FDAT=0x0E, FCMD=0xC4` | Verified in DSDT; physical test needed to compare against `0xE0003001` + `0xF0000000` |

### 3.3 Crucial Protocol Quirks & Safety Rules

1. **BRG Byte Packing Order:** The 24-bit colour field inside `0xF0xxxxxx` is **NOT** `RRGGBB`. In `uint32`, bits `23..16 = Blue`, `15..8 = Red`, `7..0 = Green` (`0xF0BBRRGG`), which in little-endian memory is `[G, R, B, 0xF0]`. Sending `RRGGBB` swaps channels.
2. **Master Enable Requirement (`0xE007F001`):** `gigactl` proved on a Gigabyte G6 KF that after cold boot or suspend/resume, the EC silently ignores `0xCA` colour/brightness writes until `0xC4` subcommand `0x0C` = `0x3F` (`0xE007F001`) is sent.
3. **`wmiacpi.sys` Double-Evaluation Quirk:** Passing a too-small `OutputBufferSize` to `WmiExecuteMethodW` causes `wmiacpi.sys` to evaluate the AML method twice. Always pass at least a `256`-byte (or `512`-byte) output buffer on every call.
4. **No Reliable Hardware Colour Readback:** Per `gigactl`, EC mirror bytes (`0xFE0B0380` returned by `PK0D`) stay stale after boot and do not track runtime `0xCA` commands.
5. **Single-Zone Hardware Only:** All EC keyboard colour writes target the global single-zone backlight (`FDAT=0x03`). Multi-zone (`0xF1`/`0xF2`), lightbar (`0xF3`), logo (`0xF6`), and per-key LED control do not exist on G6 KF hardware.
6. **Command Allowlist Only:** Only verified method IDs (`0x0D`, `0x52`, `0x60`, `0x67`) are permitted. Do not invoke speculative ACPI/EC commands (`0x68`/`0x69` control fans; `_DSM` `0x68`–`0x6A` were reported in `luma-alg_rgb` to lock up some chassis).
