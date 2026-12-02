# GitHub Release Preparation & Metadata (`v2.0.0`)

Release reference and metadata for **G6 KF RGB Control Centre v2.0.0** (`Krishkumarsaw/G6-KF-RGB-Control-Centre`).

---

## 1. Repository Metadata

- **Repository Name:** `G6-KF-RGB-Control-Centre`
- **Release Tag:** `v2.0.0`
- **Standalone Asset Filename:** `G6 KF RGB Control Centre.exe`
- **Recommended GitHub Topics:**
  `gigabyte-g6-kf` `clevo` `rgb-keyboard` `keyboard-backlight` `windows` `python` `tkinter` `pillow` `desktop-app` `gaming-laptop`

---

## 2. Publishing GitHub Release `v2.0.0`

Using GitHub CLI (`gh`):

```bat
gh release create v2.0.0 "dist\G6 KF RGB Control Centre.exe#G6 KF RGB Control Centre.exe" --title "G6 KF RGB Control Centre v2.0.0" --notes-file RELEASE_NOTES.md
```

---

## Release Description (`v2.0.0`)

## G6 KF RGB Control Centre v2.0.0

Major **Effects Upgrade, Device Management & UI Refinement** release for compatible **GIGABYTE G6 KF** (CLEVO) single-zone RGB laptop keyboards on Windows 10/11.

### Highlights
- **60 Curated Lighting Effects across 11 Categories** (`Static`, `Breathing`, `Pulse`, `Wave`, `Rainbow`, `Gradient`, `Reactive`, `Animation`, `Single Colour`, `Atmosphere`, and `Native CLEVO`), consolidating legacy duplicates cleanly with automatic settings migration.
- **Cycle-Synchronized Random Colour Engine**: Smooth or instant random colour shifting strictly on completed cycles across spectrum, presets, or custom user palettes.
- **Win32 RawInput Typing-Reactive Effects**: `Typing Glow`, `Typing Pulse`, `Typing Cadence Heat`, and `Activity Fade` powered by lightweight zone-wide Windows input activity monitoring.
- **Keyboard Device Selector & Auto Engine Resolution**: Sidebar device switcher with automatic CLEVO/GIGABYTE detection and bundled/OEM/DriverStore engine discovery.
- **Active Lighting Direct Navigation**: Clicking **Effects** from Home jumps straight to the currently running effect in Effects Studio and highlights it as `ACTIVE`.
- **Decoupled 30 FPS Preview & Async Hardware Worker**: Smooth `~30 FPS` 3D preview + coalesced `0.25 s` asynchronous hardware commands with `0.75 s` smoothstep static transitions.
- **Complete Dark & Light UI Overhaul**: Consistent `1px` hairline card/input borders, audited Dark/Light contrast, unified dropdown toggle/Escape dismissal, upward Device Selector popup positioning, and category-switch scroll reset.
- **Single-File Windows Release (`G6 KF RGB Control Centre.exe`)**: Ready-to-run standalone `--onefile` executable attached directly to this release.

### Setup & Attribution Notes
1. **Windows 10 / 11 (64-bit) with Administrator privileges** is required for ACPI/WMI keyboard writes (the app prompts via UAC automatically).
2. Source control excludes proprietary OEM binaries per [`THIRD_PARTY_NOTICES.md`](THIRD_PARTY_NOTICES.md); to build from source locally, place `CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` in `engine\` following [`engine/README.md`](engine/README.md) and run `build\build.bat` or `build\build_onefile.bat`.
3. See [`DEVICE_COMPATIBILITY.md`](DEVICE_COMPATIBILITY.md) and [`docs/EFFECTS_UPGRADE.md`](docs/EFFECTS_UPGRADE.md) for full compatibility and effect details.
