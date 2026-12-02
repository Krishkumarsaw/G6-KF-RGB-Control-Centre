# Build Instructions

These instructions describe how to run **G6 KF RGB Control Centre** from source and build the standalone Windows executable (`dist\G6 KF RGB Control Centre\G6 KF RGB Control Centre.exe` or single-file `dist\G6 KF RGB Control Centre.exe`).

---

## Prerequisites

- **Operating System:** Windows 10 or Windows 11 (64-bit)
- **Python:** Python 3.12+ (tested on Python 3.14.8, 64-bit) with Tcl/Tk (`tkinter`) enabled
- **Packages:** Listed in [`requirements.txt`](requirements.txt):
  - `pillow>=10.0.0` (verified with `13.0.0`)
  - `pystray>=0.19.5` (verified with `0.19.5`)
  - `pyinstaller>=6.0.0` (verified with `6.22.3`)
- **Hardware Engine (Sole Active Backend):**
  - Default builds bundle the pure-Python Universal Independent Engine (`engine/`) communicating directly with Windows `wmiacpi.sys` and Win32 USB HID (`hid.dll`). Zero external `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll` binaries are required, invoked, or bundled inside the release EXE.

---

## 1. Install Dependencies

Open PowerShell or Command Prompt in the repository root (`G6 KF RGB Control Centre - Independent Engine\`):

```bat
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
```

---

## 2. Run Directly from Source

Running hardware commands requires an **Administrator** shell (otherwise the app automatically triggers a Windows UAC prompt via `ShellExecuteW(..., "runas", ...)`):

```bat
python src\g6kf_rgb_tray.py
```

*Note:* If not run as Administrator, live ACPI/WMI hardware writes fail cleanly with UAC/permission status while UI inspection still opens normally.

---

## 3. Regenerate Windows Multi-Resolution Icon (Optional)

`assets\g6kf_icon.ico` (canonical Windows multi-resolution frames: 16, 20, 24, 32, 40, 48, 64, 128 px 32-bit DIB + 256 px PNG) and PNG icon previews can be regenerated anytime from `assets\g6kf_icon_source.jpg`:

```bat
python build\make_icon.py
```

---

## 4. Build the Standalone Windows Executable

### Recommended Fast-Start Build (`--onedir`)

From the repository root:

```bat
build\build.bat
```

`build\build.bat`:
1. Installs/verifies dependencies from `requirements.txt`.
2. Regenerates `assets\g6kf_icon.ico`.
3. Byte-compiles all 23 Python modules in `src\` (`python -m py_compile ...`) to fail fast on syntax issues.
4. Packages the app and all `engine.*` modules cleanly with PyInstaller (staging docs only via `build_out\engine_docs;engine` and excluding `engine.tests` and proprietary binaries) into:
   ```
   dist\G6 KF RGB Control Centre\G6 KF RGB Control Centre.exe
   ```

### Single-File Release Build (`--onefile`)

For a standalone single `.exe` (starts slightly slower due to runtime extraction to `%TEMP%`):

```bat
build\build_onefile.bat
```

Output:
```
dist\G6 KF RGB Control Centre.exe
```

---

## 5. Build Full Windows Installers (`G6KF_RGB_Offline_Setup.exe` & `G6KF_RGB_Setup.exe`)

Requires **Inno Setup 6** (`ISCC.exe`, install via `winget install --id JRSoftware.InnoSetup --scope user` or Chocolatey `choco install innosetup`):

```bat
build\build_installers.bat
```

Local outputs in `release\v3.0.0\`:
- `G6KF_RGB_Setup.exe` — Primary online two-stage bootstrapper (downloads `G6KF_RGB_Offline_Setup.exe` and `SHA256SUMS.txt` into `%TEMP%` on demand, verifies SHA-256, runs installation, and cleans temporary files).
- `G6KF_RGB_Portable.zip` — Portable standalone `--onefile` EXE + documentation archive.
- `SHA256SUMS.txt` — Machine-readable SHA-256 manifest.

*Note:* `G6KF_RGB_Offline_Setup.exe` is compiled cleanly during CI release builds (`build\build_installers.bat --include-offline`) and uploaded directly to GitHub Releases rather than stored permanently in the local `release\` folder.

---

## 6. Build Output Verification Checklist

After building:
1. Confirm `dist\G6 KF RGB Control Centre\G6 KF RGB Control Centre.exe` (or `dist\G6 KF RGB Control Centre.exe` for `--onefile`) exists.
2. Confirm `_internal\assets\` (or bundled PyInstaller archive data) contains all 5 assets (`g6kf_icon.ico`, `g6kf_icon_256.png`, `g6kf_icon_64.png`, `g6kf_icon_source.jpg`, `g6kf_waves_bg.jpg`).
3. Confirm `engine/` bundled modules contain no proprietary `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll` binaries.
4. Launch the `.exe` (accept UAC prompt) and verify:
   - Window opens with the RGB Wave icon in both title bar and taskbar, with no black restore flicker.
   - Dark/Light toggle switches cleanly across all pages, cards, and `1px` borders.
   - Effects Studio (`60` effects across `11` categories), Active Lighting **Effects** navigation, Device Selector popup, and preset scheduling update the 3D preview and hardware smoothly.
   - Right-click tray icon shows **Quick Presets** and **Sleep timer → Off Sleep Timer**.

---

## Troubleshooting Builds

- **`PermissionError: Access is denied` during rebuild**: Exit any running `G6 KF RGB Control Centre.exe` instance via **Exit Application** in the system tray before running `build\build.bat` or `build\build_onefile.bat`.
- **Stale Windows taskbar/shortcut icon**: Run `ie4uinit.exe -show` or restart Windows Explorer to refresh Windows' icon cache.
