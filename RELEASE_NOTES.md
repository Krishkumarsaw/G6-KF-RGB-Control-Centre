# GitHub Release Notes — `v3.0.0` (Universal Independent RGB Engine & Windows Installer System)

Release reference for **G6 KF RGB Control Centre v3.0.0** ([`Krishkumarsaw/G6-KF-RGB-Control-Centre`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre)).

---

## Download (`v3.0.0`)

- **Primary Download (Online Installer):** **[Download `G6KF_RGB_Setup.exe`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe)**  
  Automatically checks Windows 10/11 (64-bit) compatibility, downloads the latest stable `G6KF_RGB_Offline_Setup.exe`, verifies SHA-256 integrity against `SHA256SUMS.txt`, and launches installation.
- **Alternative — Full Offline Installer:** [`G6KF_RGB_Offline_Setup.exe`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Offline_Setup.exe) (complete offline installer, no internet required)
- **Alternative — Portable Archive:** [`G6KF_RGB_Portable.zip`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Portable.zip)
- **Checksums & Guide:** [`SHA256SUMS.txt`](https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/SHA256SUMS.txt) • [`INSTALLATION_GUIDE.md`](INSTALLATION_GUIDE.md)

---

## What's New in `v3.0.0`

### 1. Universal Independent RGB Hardware Engine
- **Zero Proprietary CLEVO/Insyde Binaries:** Completely removes runtime dependence on `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll`.
- **Direct Windows `wmiacpi.sys` Transport:** Native `WmiAcpiWin32Transport` interface communicating cleanly with Gigabyte G6 KF ACPI/WMI hardware (`WMBB` / `SCMD 0x67`, BIOS `0x04690025`).
- **Modular Driver & Compatibility Architecture:** `RgbDriver` contract, `DiscoveryPipeline`, `UniversalEffectRenderer` across all 60 curated effects & 11 categories, `HardwareWorker`, Win32 RawInput reactive lighting, and honest multi-vendor `CompatibilityMatrix` (`Verified` status on Gigabyte G6 KF).

### 2. Full Windows Installation & Distribution System
- **`G6KF_RGB_Setup.exe` (Online Bootstrapper):** Lightweight setup launcher that checks Windows 64-bit compatibility, queries GitHub Releases for the latest verified stable release, shows download speed/progress, verifies SHA-256 against `SHA256SUMS.txt`, and launches the offline setup cleanly.
- **`G6KF_RGB_Offline_Setup.exe` (Full Offline Installer):** Self-contained Inno Setup 6 Windows installer bundling the complete `--onedir` application, Tcl/Tk 9 runtime, Python 3.14 DLL, Pillow, `pystray`, assets, engine documentation, Start Menu & optional Desktop shortcuts, upgrade/repair detection, clean tray process shutdown, and Add/Remove Programs uninstaller preserving `%APPDATA%\G6KF_RGB\` by default.
- **`G6KF_RGB_Portable.zip`:** Standalone `--onefile` executable archive with license, notices, compatibility matrix, and installation guide.
- **`SHA256SUMS.txt`:** Machine-readable release manifest covering all downloadable binaries.

---

## Publishing Checklist (Maintainers)

All release artifacts are generated automatically into `release\v3.0.0\` by `build\build_installers.bat` or on Git tag push via `.github\workflows\build-windows.yml`:

```bat
gh release create v3.0.0 ^
  "release\v3.0.0\G6KF_RGB_Setup.exe#G6KF_RGB_Setup.exe" ^
  "release\v3.0.0\G6KF_RGB_Offline_Setup.exe#G6KF_RGB_Offline_Setup.exe" ^
  "release\v3.0.0\G6KF_RGB_Portable.zip#G6KF_RGB_Portable.zip" ^
  "release\v3.0.0\SHA256SUMS.txt#SHA256SUMS.txt" ^
  "release\v3.0.0\INSTALLATION_GUIDE.md#INSTALLATION_GUIDE.md" ^
  "release\v3.0.0\RELEASE_NOTES.md#RELEASE_NOTES.md" ^
  --title "G6 KF RGB Control Centre v3.0.0" ^
  --notes-file RELEASE_NOTES.md
```

---

## System & Security Notes

- **Windows 10 (1809+) / Windows 11 (64-bit)** required; UAC Administrator prompt is requested at app runtime for hardware `wmiacpi.sys` writes.
- Binaries are unsigned (no Authenticode certificate attached); always verify SHA-256 checksums against `SHA256SUMS.txt`.
- See [`INSTALLATION_GUIDE.md`](INSTALLATION_GUIDE.md), [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md), and [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md) for full details.
