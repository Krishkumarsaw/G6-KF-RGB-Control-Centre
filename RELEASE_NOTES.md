# GitHub Release Notes — `v3.0.0` (Universal Independent RGB Engine & Single Lightweight Installer)

Release reference for **G6 KF RGB Control Centre v3.0.0** ([`Krishkumarsaw/G6-KF-RGB-Control-Centre`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre)).

---

## Download (`v3.0.0`)

- **Primary Download:** **[Download `G6KF_RGB_Setup.exe`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe)** *(~280 KB lightweight automatic installer)*  
  Opens a single dark-themed window matching G6 KF RGB Control Centre, automatically connects to GitHub Releases, downloads `G6KF_RGB_AppPayload_v3.0.0.zip` and `SHA256SUMS.txt`, verifies SHA-256 integrity, installs cleanly without any second wizard, and cleans temporary files automatically.
- **Application Payload Archive:** [`G6KF_RGB_AppPayload_v3.0.0.zip`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_AppPayload_v3.0.0.zip) *(downloaded automatically by `G6KF_RGB_Setup.exe`)*
- **Checksums & Guide:** [`SHA256SUMS.txt`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/SHA256SUMS.txt) • [`INSTALLATION_GUIDE.md`](INSTALLATION_GUIDE.md)

---

## What's New in `v3.0.0`

### 1. Universal Independent RGB Hardware Engine
- **Zero Proprietary CLEVO/Insyde Binaries:** Completely removes runtime dependence on `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll`.
- **Direct Windows `wmiacpi.sys` Transport:** Native `WmiAcpiWin32Transport` interface communicating cleanly with Gigabyte G6 KF ACPI/WMI hardware (`WMBB` / `SCMD 0x67`, BIOS `0x04690025`).
- **Modular Driver & Compatibility Architecture:** `RgbDriver` contract, `DiscoveryPipeline`, `UniversalEffectRenderer` across all 60 curated effects & 11 categories, `HardwareWorker`, Win32 RawInput reactive lighting, and honest multi-vendor `CompatibilityMatrix` (`Verified` status on Gigabyte G6 KF).

### 2. Single Lightweight Automatic Windows Installer (`G6KF_RGB_Setup.exe`)
- **Ultra-Lightweight Native Executable (< 350 KB):** Contains ONLY the themed installer UI, HTTPS GitHub client, SHA-256 verifier, safe ZIP extractor (ZipSlip protected), shortcut/registry orchestrator, and built-in uninstaller (`Uninstall.exe`) — zero bundled Python/Tcl/Tk runtimes or application payload.
- **Zero-Click Automatic Progression:** Connects, downloads with live MB/speed/% progress, verifies SHA-256 against `SHA256SUMS.txt`, extracts safely, installs, creates Start Menu + Desktop shortcuts, registers Add/Remove Programs, and transitions cleanly to completion in one window.
- **Safe Upgrades & Data Preservation:** Closes running tray instances safely, blocks silent downgrades (unless `/ALLOWDOWNGRADE`), and preserves `%APPDATA%\G6KF_RGB\` profiles/schedules by default across upgrades and uninstalls.

---

## System & Security Notes

- **Windows 10 (1809 / build 17763+) or Windows 11 (64-bit)** required; UAC Administrator prompt is requested when launching the installed app for `wmiacpi.sys` hardware writes (`G6KF_RGB_Setup.exe` itself runs unelevated per-user by default).
- Binaries are unsigned (no Authenticode certificate attached); always verify SHA-256 checksums against `SHA256SUMS.txt`.
- See [`INSTALLATION_GUIDE.md`](INSTALLATION_GUIDE.md), [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md), and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for full details.
