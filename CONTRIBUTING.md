# Contributing

Contributions, bug reports, hardware compatibility reports (especially tested BIOS/EC firmware observations), and UI polish PRs are welcome.

---

## Ground Rules

1. **No proprietary binaries in commits or PRs:** Never commit `InsydeDCHU.dll`, `CLEVO_KeyboardColour.exe`, OEM driver installers, or compiled `dist/` / `release/` outputs.
2. **Preserve hardware safety:** Keep the hardware command cadence throttle (`HARDWARE_FRAME_INTERVAL = 0.25`) and strobe safety ceiling (`flash_limit_hz = 2`) intact unless you have verified hardware behavior.
3. **Preserve compatibility & persistence:** Existing JSON formats in `%APPDATA%\G6KF_RGB\` (`effects.json`, `presets.json`), effect IDs, schedule schemas, and CLI calls (`colour`, `backlight`, `theme`) must remain backward-compatible.
4. **No fabricated compatibility claims:** Only list laptop models in `DEVICE_COMPATIBILITY.md` as confirmed if you have personally tested them on physical hardware.

---

## Development Workflow

1. Fork and clone the repository.
2. Create a feature or fix branch (`git checkout -b fix/short-description`).
3. Install dependencies:
   ```bat
   python -m pip install -r requirements.txt
   ```
4. Inspect/edit modules under `src/`:
   - `g6kf_rgb_tray.py` — App lifecycle, persistence, scheduler, sleep timer, tray menu, `SoftwareAnimator` & `Engine`
   - `effect_library.py` — Pure single-zone effect definitions & algorithms (`60` effects across `11` categories)
   - `cycle_color.py`, `device_manager.py`, `reactive_input.py` — Cycle-synced random colour selection, SMBIOS/PnP device detection, and Win32 RawInput typing monitor
   - `ui_shell.py`, `ui_atmosphere.py`, `ui_kit.py`, `ui_inputs.py`, `ui_dialogs.py` — Root window chrome, permanent wallpaper layer, design system
   - `ui_home.py`, `ui_effects.py`, `ui_library.py`, `ui_library_dialogs.py`, `ui_settings.py` — Application pages & dialogs
   - `ui_stage.py`, `keyboard_3d.py` — 3D keyboard preview stage (keep changes minimal/isolated)
5. Test before committing:
   - Syntax check: `python -B -m py_compile src\*.py`
   - Test UI startup, Active Lighting navigation, Dark/Light theme switching, **Effects Studio** (`60` effects & category scroll resets), Device Selector popup positioning, **Presets & Scheduler**, **Sleep Timer**, and **System Tray**.
6. Submit a clear Pull Request summarizing what changed, why, and how it was tested (including OS & hardware tested on).
