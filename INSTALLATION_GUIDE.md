# Installation Guide — G6 KF RGB Control Centre

This guide covers installing, updating, verifying, and uninstalling **G6 KF RGB Control Centre v3.0.0** on Windows 10 / 11 (64-bit).

---

## System Requirements

- **Operating System:** Windows 10 (version 1809 / build 17763 or newer) or Windows 11, 64-bit (`x64`)
- **Runtime:** Fully self-contained (Python 3.14, Tcl/Tk 9, Pillow, `pystray`, and Universal Independent RGB Engine are bundled — no external Python installation required)
- **Hardware Privileges:** Administrator (UAC) rights when launching the app so the Universal Engine can communicate with Windows inbox `wmiacpi.sys` for ACPI/WMI keyboard lighting control
- **Supported / Verified Hardware:** See [DEVICE_COMPATIBILITY.md](DEVICE_COMPATIBILITY.md) (Gigabyte G6 KF physically verified)

---

## Which Installer Should I Choose?

| Package | Best For | Internet Required? |
|---|---|---|
| `G6KF_RGB_Setup.exe` | Online bootstrapper — automatically fetches the latest verified stable release from GitHub Releases and checks its SHA-256 hash | Yes (during setup) |
| `G6KF_RGB_Offline_Setup.exe` | Full offline Windows installer — installs completely without internet access | No |
| `G6KF_RGB_Portable.zip` | Portable single-file executable + docs (no Windows Start Menu / Uninstall registration) | No |

---

## Option A — Primary Download: Online Two-Stage Installer (`G6KF_RGB_Setup.exe`)

1. Download **`G6KF_RGB_Setup.exe`** directly from:  
   `https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe`
2. Double-click `G6KF_RGB_Setup.exe`.
3. **Stage 1 (Download & Verify):** Setup automatically checks Windows 10/11 (64-bit) compatibility, finds the latest stable non-prerelease version on GitHub Releases, downloads `G6KF_RGB_Offline_Setup.exe` and `SHA256SUMS.txt` into a temporary folder while showing live progress, and verifies SHA-256 integrity.
4. **Stage 2 (Install & Clean Up):** Once verified, Setup automatically launches `G6KF_RGB_Offline_Setup.exe`, forwards any supported installation flags, waits for completion, reports success/cancellation/failure, and removes temporary downloaded files without touching user settings.

### Headless / CLI Options for `G6KF_RGB_Setup.exe`

- Check latest stable release only: `G6KF_RGB_Setup.exe --check-only --json`
- Download, verify, and install silently: `G6KF_RGB_Setup.exe --silent`
- Install to a custom directory silently: `G6KF_RGB_Setup.exe --silent --install-dir "D:\Apps\G6KF RGB"`

---

## Option B — Full Offline Installer (`G6KF_RGB_Offline_Setup.exe`)

1. Double-click `G6KF_RGB_Offline_Setup.exe` (no internet connection required).
2. Choose **Current User** (`%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre`, no admin prompt needed to install files) or **All Users** (`C:\Program Files\G6 KF RGB Control Centre`, prompts UAC).
3. Accept the MIT License, select shortcuts (Start Menu / optional Desktop shortcut), and click **Install**.
4. Leave **Launch G6 KF RGB Control Centre** checked to open the app (approve the UAC prompt so hardware control initializes cleanly).

### Silent CLI Deployment (`G6KF_RGB_Offline_Setup.exe`)

- Per-user silent install:
  ```bat
  G6KF_RGB_Offline_Setup.exe /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
  ```
- Custom directory:
  ```bat
  G6KF_RGB_Offline_Setup.exe /VERYSILENT /DIR="D:\Apps\G6KF RGB"
  ```
- Machine-wide (All Users, requires Admin shell):
  ```bat
  G6KF_RGB_Offline_Setup.exe /ALLUSERS /VERYSILENT /SUPPRESSMSGBOXES /NORESTART
  ```

---

## Verifying Download Integrity (`SHA256SUMS.txt`)

Compare downloaded files against the official `SHA256SUMS.txt` attached to each GitHub Release:

```powershell
Get-FileHash .\G6KF_RGB_Offline_Setup.exe -Algorithm SHA256
Get-FileHash .\G6KF_RGB_Setup.exe -Algorithm SHA256
Get-FileHash .\G6KF_RGB_Portable.zip -Algorithm SHA256
```

> **Note on Authenticode & SmartScreen:** Release binaries are currently unsigned (no commercial EV/OV code-signing certificate is bundled). Always verify the SHA-256 digest against `SHA256SUMS.txt` from the official repository releases page if Windows SmartScreen prompts **More info -> Run anyway**.

---

## Upgrades & User Data Preservation

- Upgrades install cleanly over previous installations while stopping any running tray instance cleanly.
- Your saved colour presets (`presets.json`), lighting settings (`effects.json`), schedules, and logs in `%APPDATA%\G6KF_RGB\` are **always preserved** during upgrades and default uninstalls.

---

## Uninstalling

- Open **Windows Settings -> Apps -> Installed apps -> G6 KF RGB Control Centre -> Uninstall**, or run the Start Menu **Uninstall G6 KF RGB Control Centre** shortcut.
- During interactive uninstall, you are asked whether to remove `%APPDATA%\G6KF_RGB\` (**No** is selected by default so your presets and schedules remain safe).
- Silent uninstall preserving user data:
  ```bat
  "%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre\unins000.exe" /VERYSILENT /NORESTART
  ```
- Silent uninstall deleting saved user data in `%APPDATA%\G6KF_RGB\`:
  ```bat
  "%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre\unins000.exe" /VERYSILENT /NORESTART /PURGEUSERDATA
  ```

---

## Troubleshooting

- **Hardware shows UAC / Permission denied:** Close the app and relaunch normally (without `G6KF_NO_RELAUNCH`), approving the Windows Administrator prompt required for `wmiacpi.sys` hardware writes.
- **"Download blocked" or checksum mismatch in `G6KF_RGB_Setup.exe`:** Ensure internet access reaches `api.github.com` / `github.com`, or download `G6KF_RGB_Offline_Setup.exe` and `SHA256SUMS.txt` manually on another machine.
- **No `CLEVO_KeyboardColour.exe` / `InsydeDCHU.dll` found:** Normal! Starting with v3.0.0, all hardware control runs natively through the Universal Independent RGB Engine without proprietary CLEVO/Insyde binaries.
