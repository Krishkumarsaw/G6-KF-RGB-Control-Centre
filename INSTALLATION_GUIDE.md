# Installation Guide — G6 KF RGB Control Centre

This guide covers installing, updating, verifying, and uninstalling **G6 KF RGB Control Centre v3.0.0** on Windows 10 / 11 (64-bit).

---

## System Requirements

- **Operating System:** Windows 10 (version 1809 / build 17763 or newer) or Windows 11, 64-bit (`x64`)
- **Runtime:** The downloaded payload archive (`G6KF_RGB_AppPayload_v3.0.0.zip`) includes the full self-contained Python 3.14 runtime, Tcl/Tk 9, Pillow, `pystray`, and Universal Independent RGB Engine
- **Hardware Privileges:** Administrator (UAC) rights when running the installed app so the Universal Engine can communicate with Windows inbox `wmiacpi.sys` for ACPI/WMI keyboard lighting control
- **Supported / Verified Hardware:** See [DEVICE_COMPATIBILITY.md](DEVICE_COMPATIBILITY.md) (Gigabyte G6 KF physically verified)

---

## Automatic Installation (`G6KF_RGB_Setup.exe`)

1. Download **`G6KF_RGB_Setup.exe`** (< 350 KB) from:  
   `https://github.com/Krishkumarsaw/G6-KF-RGB-Control-Centre/releases/latest/download/G6KF_RGB_Setup.exe`
2. Double-click `G6KF_RGB_Setup.exe`.
3. **One Continuous Window (Automatic Stages):**
   - **Connecting to GitHub...** Queries the latest stable non-prerelease version on `Krishkumarsaw/G6-KF-RGB-Control-Centre`.
   - **Downloading application files...** Streams `G6KF_RGB_AppPayload_v3.0.0.zip` and `SHA256SUMS.txt` into `%TEMP%` with live size, `%`, and speed.
   - **Verifying downloaded files...** Checks cryptographic SHA-256 integrity before extracting anything.
   - **Extracting & Installing...** Unpacks files safely (path-traversal guarded) into `%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre` (stopping any running tray instance automatically).
   - **Creating shortcuts & Finalizing...** Creates Start Menu & Desktop shortcuts, registers Add/Remove Programs (`Uninstall.exe`), and cleans up temporary download files.
4. Click **Launch application** (or **Close**) on the completion screen.

### CLI & Automated Deployment Options

- Check latest stable release only: `G6KF_RGB_Setup.exe --check-only --json`
- Silent per-user install: `G6KF_RGB_Setup.exe --silent`
- Silent custom directory install: `G6KF_RGB_Setup.exe --silent --install-dir "D:\Apps\G6KF RGB"`
- Machine-wide All-Users install (triggers UAC): `G6KF_RGB_Setup.exe /ALLUSERS --silent`
- Disable Desktop shortcut: `G6KF_RGB_Setup.exe --silent /TASKS=` (or `/NOICONS` for no shortcuts)
- Allow downgrade from a newer installed version: `G6KF_RGB_Setup.exe --silent /ALLOWDOWNGRADE`

---

## Verifying Download Integrity (`SHA256SUMS.txt`)

Compare `G6KF_RGB_Setup.exe` or `G6KF_RGB_AppPayload_v3.0.0.zip` against `SHA256SUMS.txt` on the official release:

```powershell
Get-FileHash .\G6KF_RGB_Setup.exe -Algorithm SHA256
```

> **Note on Authenticode & SmartScreen:** Release binaries are currently unsigned (no commercial EV/OV code-signing certificate is bundled). Always verify the SHA-256 digest against `SHA256SUMS.txt` from the official GitHub Releases page if Windows SmartScreen prompts **More info -> Run anyway**.

---

## Upgrades & User Data Preservation

- Running `G6KF_RGB_Setup.exe` over an existing installation automatically stops any open tray process, installs the latest payload cleanly, upgrades Add/Remove Programs metadata, and removes any legacy installer remnants.
- Your saved colour presets (`presets.json`), lighting settings (`effects.json`), schedules, and logs in `%APPDATA%\G6KF_RGB\` are **always preserved** during upgrades and default uninstalls.

---

## Uninstalling

- Open **Windows Settings -> Apps -> Installed apps -> G6 KF RGB Control Centre -> Uninstall**, or run the Start Menu **Uninstall G6 KF RGB Control Centre** shortcut.
- During interactive uninstall, you are asked whether to remove `%APPDATA%\G6KF_RGB\` (**No** is selected by default so your presets and schedules remain safe).
- Silent uninstall preserving user data:
  ```bat
  "%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre\Uninstall.exe" --uninstall --silent
  ```
- Silent uninstall deleting saved user data in `%APPDATA%\G6KF_RGB\`:
  ```bat
  "%LOCALAPPDATA%\Programs\G6 KF RGB Control Centre\Uninstall.exe" --uninstall --silent /PURGEUSERDATA
  ```

---

## Troubleshooting

- **Hardware shows UAC / Permission denied:** Close the app and relaunch normally (without `G6KF_NO_RELAUNCH`), approving the Windows Administrator prompt required for `wmiacpi.sys` hardware writes.
- **"SHA-256 verification failed" or download error:** Ensure internet access reaches `api.github.com` and `github.com` / `objects.githubusercontent.com` over HTTPS TLS 1.2+. Corrupted downloads are automatically rejected and deleted before installation.
- **No `CLEVO_KeyboardColour.exe` / `InsydeDCHU.dll` found:** Normal! Starting with v3.0.0, all hardware control runs natively through the Universal Independent RGB Engine without proprietary CLEVO/Insyde binaries.
