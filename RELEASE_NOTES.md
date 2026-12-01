# GitHub Release Preparation & Metadata

Use this guide when creating the GitHub repository **`G6-KF-RGB-Control-Centre`** and publishing your first release (`v2.0.0`).

---

## 1. Repository Metadata

- **Repository Name:** `G6-KF-RGB-Control-Centre`
- **Description:**
  > A modern RGB keyboard control centre for compatible GIGABYTE G6 KF laptops, featuring lighting effects, colour controls, presets, scheduling and a desktop interface.
- **Recommended GitHub Topics:**
  `gigabyte-g6-kf` `clevo` `rgb-keyboard` `keyboard-backlight` `windows` `python` `tkinter` `pillow` `desktop-app` `gaming-laptop`

---

## 2. Create & Push Repository (When You Approve)

Git is already initialized locally on branch `main` with clean source & docs only (`engine/*.exe`, `engine/*.dll`, `dist/`, and caches are ignored).

### Option A — Using GitHub Website
1. Create a new empty repository on GitHub named **`G6-KF-RGB-Control-Centre`** (do **not** initialize with README/LICENSE/.gitignore since they already exist locally).
2. Run inside `G6-KF-RGB-Control-Centre\`:
   ```bat
   git remote add origin https://github.com/krishkumarsaw/G6-KF-RGB-Control-Centre.git
   git push -u origin main
   ```

### Option B — Using GitHub CLI (`gh`)
```bat
winget install GitHub.cli
gh auth login
gh repo create G6-KF-RGB-Control-Centre --public --source=. --remote=origin --push --description "A modern RGB keyboard control centre for compatible GIGABYTE G6 KF laptops, featuring lighting effects, colour controls, presets, scheduling and a desktop interface."
```

---

## 3. Packaging a GitHub Release (`v2.0.0`)

> ⚠️ **Important Redistribution Warning:** Do **not** include `engine/CLEVO_KeyboardColour.exe` or `engine/InsydeDCHU.dll` inside public GitHub Release ZIPs unless you hold explicit distribution permission from their respective rights holders (see [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md)).  
> The recommended public release is either:
> 1. **Source + build-ready archive** (`git tag -a v2.0.0 -m "Release v2.0.0"` & `git push origin v2.0.0`), where users run `build\build.bat` locally after placing their own `engine\` binaries, **or**
> 2. **Portable Windows EXE release ZIP** containing `_internal\` **without** `_internal\engine\CLEVO_KeyboardColour.exe` and `_internal\engine\InsydeDCHU.dll`, plus a note pointing to [`engine/README.md`](engine/README.md).

---

## 4. Suggested GitHub Release Description (`v2.0.0`)

```markdown
## G6 KF RGB Control Centre v2.0.0

A lightweight Windows desktop control centre for single-zone RGB keyboard lighting on compatible **GIGABYTE G6 KF** (CLEVO) laptops.

### Highlights
- **55 Lighting Effects** across 9 categories, including the new **Single-Colour** category (7 single-hue animations: Breathing, Pulse, Fade, Wave, Slow Glow, Heartbeat, Shimmer) plus Native CLEVO hardware modes.
- **3D Interactive Keyboard Preview** synchronized smoothly in real time with brightness and active colours.
- **Presets & Weekly/One-Time Scheduler** with conflict detection and JSON validation.
- **System Tray Quick Settings** with dynamic **Quick Presets** and **Off Sleep Timer** synchronization.
- **Atomic Dark & Light Themes** layered over a stationary luminous-wave canvas architecture.
- **Backup & Restore** preferences with schema-validated previewed JSON import/export.

### Setup Notes
1. Windows 10/11 (64-bit) with Administrator privileges is required for hardware register writes.
2. Due to licensing (`THIRD_PARTY_NOTICES.md`), `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` are not redistributed in this repository — place them in `engine\` (or `_internal\engine\`) following [`engine/README.md`](engine/README.md).
3. See [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md) and [`BUILD.md`](BUILD.md) for compatibility details and build steps.
```
