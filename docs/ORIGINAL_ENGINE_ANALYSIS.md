# Original Engine Analysis Report — G6 KF RGB Control Centre

**Target Project Copy:** `C:\Users\sawas\Downloads\G6 KF RGB Control Centre - Independent Engine`  
**Original Project (Untouched):** `C:\Users\sawas\Downloads\G6 KF RGB Control Centre`  
**Scope:** Complete pre-replacement analysis verified directly from source code (`src\*.py`, `build\*.bat`, `docs\EFFECTS_UPGRADE.md`, `DEVICE_COMPATIBILITY.md`) and upstream open-source references (`DeviceIoControl/CppKeyboardColour`, `smairio/gigactl`, `samoylenkodmitry/clevo-thermald`).

---

## 1. Existing Engine Architecture

The original application delegates all hardware LED output to two proprietary/external binaries located under `engine\` (or OEM paths):

- **`engine\CLEVO_KeyboardColour.exe`** (compiled from upstream C++ project `DeviceIoControl/CppKeyboardColour`, v1.26.0905, 194,560 bytes)
- **`engine\InsydeDCHU.dll`** (proprietary Insyde Software DCHU ACPI/WMI bridge library, v1.0.0.1, 2,492,416 bytes)

Within the Python application (`src\`), hardware integration is split across four components:

1. **`src\device_manager.py`** (`locate_engine_assets`, `DeviceManager`, `_read_smbios`, `_scan_keyboard_registry`, `is_clevo_compatible_host`):
   - Discovers `CLEVO_KeyboardColour.exe` across `_base_dirs()` (`sys._MEIPASS`, `sys.executable` dir, `src\`, repo root, `%LOCALAPPDATA%\G6KF_RGB`, and `engine\` subdirectories).
   - Discovers `InsydeDCHU.dll` beside the EXE or in `C:\Program Files (x86)\ControlCenter\`, `C:\Program Files\ControlCenter\`, and `C:\Windows\System32\DriverStore\FileRepository\acpibridge*.inf*\InsydeDCHU.dll`, prepending its folder to `PATH` so child processes resolve it.
   - Reads SMBIOS (`HKLM\HARDWARE\DESCRIPTION\System\BIOS`: `SystemManufacturer`, `SystemProductName`, `SystemFamily`) and keyboard PnP class (`HKLM\SYSTEM\CurrentControlSet\Control\Class\{4D36E96B-E325-11CE-BFC1-08002BE10318}`).
   - Exposes a single controllable internal keyboard device (`id='clevo_internal_kb'`, `zones='Single-Zone RGB'`, `engine_target='keyboard'`) when `is_clevo_compatible_host()` matches (`GIGABYTE`, `CLEVO`, etc.) or `InsydeDCHU.dll` exists. External USB HID keyboards are listed in `unsupported_devices` and excluded from control.
   - Tracks per-device state (`color`, `brightness`, `selected_effect_id`, `active_effect_id`, `light_on`, `last_preset`, `last_mode`) and marks `connected=False` when `exe_path` or `dll_path` is missing.

2. **`src\g6kf_rgb_tray.py` — `Engine` class (lines 109–161)**:
   - Manages at most one persistent child process (`self.p`) of `CLEVO_KeyboardColour.exe`.
   - Used for discrete commands (`backlight on`, `backlight off`) and looping "Native CLEVO" themes (`theme <effect_id> --speed <1..250> [--once]`).
   - Streams `stdout`/`stderr` on a background `_pump` thread (`creationflags=134217728` / `CREATE_NO_WINDOW`) to `App.log_line()`.
   - Implements `pause()` / `resume()` using Windows `ntdll.NtSuspendProcess` / `NtResumeProcess` via `OpenProcess(2048, False, pid)`.

3. **`src\g6kf_rgb_tray.py` — `SoftwareAnimator` class (lines 163–539)**:
   - Runs two daemon threads:
     - `g6kf-rgb-output`: Renders active effect frames (`render_effect_frame()` -> `effect_library.render_global()`) or static smoothstep transitions (`SOFTWARE_TRANSITION_SECONDS = 0.75`) at `PREVIEW_FRAME_INTERVAL = 0.033 s` (~30 FPS) while visible, or `0.25 s` while minimized to tray.
     - `g6kf-hw-writer`: Single-slot coalescing worker (`_hw_pending`, `_hw_cond`) that serializes hardware colour commands at `HARDWARE_FRAME_INTERVAL = 0.25 s` (4 Hz max), skipping updates whose max per-channel RGB delta is `< 2` unless `is_static_final` requires settling on the final colour.
   - Sends each colour update by spawning a fresh `CLEVO_KeyboardColour.exe colour <RRGGBB>` (or `lightbar <RRGGBB>`) subprocess with `timeout=2.5 s`.
   - Tracks `_last_hardware_color` only when `proc.returncode == 0` and output does not contain `'not supported'` / `'does not support'`.

4. **`src\g6kf_rgb_tray.py` — `App` controller & UI contracts**:
   - At startup (`__main__`), checks `is_admin()` (`ctypes.windll.shell32.IsUserAnAdmin()`); if not elevated, calls `ShellExecuteW(None, 'runas', ...)` and exits.
   - Exposes `go(args)` (which verifies selected device connectivity and `is_admin()`, then invokes `self.eng.run(args)`), `apply_static()`, `start_theme()`, `stop_effect()`, `pause_effect()`, `resume_effect()`, `on_brightness()`, `toggle_lighting()`, `select_device()`, `refresh_devices()`, and `quit_app()`.
   - UI (`ui_shell.py`, `ui_home.py`, `ui_effects.py`, `ui_settings.py`) reads status via `ui.engine_state()`, `app._engine_assets()`, `app.selected_device()`, and `ui.status_text`.

---

## 2. Hardware Communication Flow

### 2.1 Application-to-Binary Invocation Flow

| Trigger | App Method | Engine Action | CLI Arguments Passed |
| :--- | :--- | :--- | :--- |
| Static colour / preset / brightness change | `apply_static()` / `on_brightness()` | `SoftwareAnimator.transition_static(scaled_hex)` | Spawns `CLEVO_KeyboardColour.exe colour <RRGGBB>` per coalesced `0.25 s` step over `0.75 s` smoothstep |
| Software effect (51 effects across 10 categories) | `start_theme()` | `SoftwareAnimator.start(..., send_hardware=True)` | Spawns `CLEVO_KeyboardColour.exe colour <RRGGBB>` every `>= 0.25 s` when delta `>= 2` |
| Native CLEVO effect (9 effects) | `start_theme()` | `SoftwareAnimator.start(..., send_hardware=False)` (UI preview only) + `Engine.run(...)` | Spawns persistent `CLEVO_KeyboardColour.exe theme <id> --speed <1..250> [--once]` |
| Backlight ON / OFF (header button, tray, sleep timer, schedule) | `toggle_lighting()` / `apply_static()` / `start_theme()` | `App.go(['backlight', 'on'\|'off'])`, followed after `350 ms` by colour/effect restore on ON | Spawns `CLEVO_KeyboardColour.exe backlight on` or `backlight off` |
| Pause / Resume | `pause_effect()` / `resume_effect()` | `SoftwareAnimator.pause()/resume()` + `Engine.pause()/resume()` | Suspends/resumes child process via `NtSuspendProcess` / `NtResumeProcess` |
| Shutdown | `quit_app()` | `animator.close()` + `eng.stop()` | Terminates child process; hardware retains last written colour |

### 2.2 Lower-Level Hardware Flow (on Gigabyte G6 KF)

Verified against `DeviceIoControl/CppKeyboardColour` source code and Gigabyte G6 KF (`SUBSYS_A5531558`, BIOS `FD12`) DSDT ACPI tables:

1. `CLEVO_KeyboardColour.exe` scans `Win32_PnpEntity` (`PCI\...SUBSYS_xxxx1558`). On the G6 KF it detects `0xA553` (`MODEL_ID_NP60SXX`), classifying the host as `KeyboardType::SINGLE_ZONE` + `DeviceChannelType::Insyde`.
2. `InsydeDeviceChannel::SendCode(uint32_t code)` loads `InsydeDCHU.dll` and calls `SetDCHU_Data(0x67, &code, 4)`.
   - `colour <RRGGBB>` constructs `(0xF0 << 24) | (B << 16) | (R << 8) | G` (little-endian bytes `[G, R, B, 0xF0]`).
   - `backlight on` calls `SetColour(ALL, BLUE)` -> `[0x00, 0x00, 0xFF, 0xF0]`.
   - `backlight off` calls `SetColour(ALL, BLACK)` -> `[0x00, 0x00, 0x00, 0xF0]`.
   - `theme <name>` is **NOT** a firmware mode on `InsydeDeviceChannel`; `CppKeyboardColour` runs a C++ frame loop calling `SetDCHU_Data(0x67, ...)` with `(0xF0 << 24) | B8R8G8` every `25–50 ms`!
3. `InsydeDCHU.dll` calls `DeviceIoControl(0x322400)` on `AcpiBridge.sys` (`ACPI\CLV0001\1`, interface `{86994c74-ad43-4812-b7e7-0c420b5c5fd7}`), which evaluates `\_SB.DCHU._DSM` (`UUID 93f224e4-fbdc-4bbf-add6-db71bdc0afad`, function `0x67`) under the EC ACPI mutex `PATM`, calling `SCMD(0x67, ARGS)` -> `ECMD` -> EC mailbox registers `FCMD` (`0xF8`), `FDAT` (`0xF9`), `FBUF` (`0xFA`), `FBF1` (`0xFB`), `FBF2` (`0xFC`), `FBF3` (`0xFD`).

### 2.3 Failure & Error Handling Behavior

- Missing `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll`: `DeviceManager` marks device disconnected (`Engine missing` / `DCHU driver missing`); UI stays open for preview/preset testing; `go()` shows Tk alert; `SoftwareAnimator._send()` stops the running animation.
- Non-admin: startup invokes UAC relaunch; if bypassed/run unprivileged, `go()` blocks commands with an alert; `SoftwareAnimator._send()` would attempt execution and likely fail.
- Subprocess non-zero exit / `'not supported'` in output / `2.5 s` timeout: kills process, logs error, stops current animation generation (`self.stop(state['generation'])`), and pops an `'Unsupported'` or `'DLL problem'` alert if matching text appears in `log_line()`.

---

## 3. Existing Engine Capabilities

- **Supported on G6 KF via `CLEVO_KeyboardColour.exe` + `InsydeDCHU.dll`:**
  - Single-zone global 24-bit RGB colour writes (`colour <RRGGBB>` -> `0xF0BBRRGG`).
  - Backlight ON/OFF (emulated in `CppKeyboardColour` via Blue / Black `0xF0` colour writes; note real EC also supports master enable `0xE007F001` / disable `0xE0003001`, power on/off `0x40010000`/`0x40000000`, and hardware brightness `0xF4000000 | level`).
  - 51 software effects across 10 categories (Static, Breathing, Pulse, Wave, Rainbow, Gradient, Reactive, Animation, Single Colour, Atmosphere) rendered via `effect_library.py` + `cycle_color.py` + `reactive_input.py`.
  - 9 "Native CLEVO" animations (`breathe`, `freshbreathe`, `colourtransform`, `blink`, `heartbeat`, `sakuratransform`, `pinkbreathe`, `sunsetbreathe`, `sakurasunset`) — all actually software frame sequences inside `CppKeyboardColour`.
  - Software brightness scaling (`0–100%` applied to RGB channels via `scaled_hex()` / `scale = brightness / 100.0`).
  - Smooth `0.75 s` static transitions and `RandomCycleTracker` cycle-synced random colour switching.
- **Unsupported / Absent in Existing Engine:**
  - `inbuilt` hardware EC effects (blocked in `CommandOperationsHandler.cpp` unless channel is `Wmi`, and G6 KF uses single-zone Insyde).
  - `colours` (3-zone RGB) and `lightbar` (rejected on `SINGLE_ZONE` G6 KF).
  - Per-key RGB addressing (hardware has no per-key matrix controller).
  - Hardware LED state readback (EC mirror bytes `0xFE0B0380` are stale after boot; existing engine cannot query hardware state).

---

## 4. Dependencies

- **Proprietary / External Binaries (to replace):**
  - `engine\CLEVO_KeyboardColour.exe` (no OSI license in upstream repo)
  - `engine\InsydeDCHU.dll` (proprietary Insyde Software binary)
- **System Drivers & OS Facilities:**
  - Windows 10/11 (64-bit) with `winreg`, `ctypes.windll` (`shell32`, `user32`, `kernel32`, `ntdll`), Windows Administrator elevation.
  - Inbox `wmiacpi.sys` (`ACPI\PNP0C14\0`, present on G6 KF) and/or OEM `AcpiBridge.sys` (`ACPI\CLV0001\1`).
- **Python Packages (`requirements.txt`):**
  - `pillow>=10.0.0`, `pystray>=0.19.5`, `pyinstaller>=6.0.0`, standard library `tkinter`, `json`, `threading`, `subprocess`.

---

## 5. Limitations of the Existing Engine

1. **Process-Spawn Overhead:** Every `0.25 s` software effect frame spawns a brand-new `CLEVO_KeyboardColour.exe` process, initializes COM/WMI (`Win32_PnpEntity` full PCI scan!), loads `InsydeDCHU.dll`, opens `AcpiBridge`, sends 4 bytes, and tears down the process — causing ~4 process creations/sec during animations and unnecessary CPU/handle churn.
2. **Proprietary Binary Dependency:** Relies on two un-auditable/non-redistributable binaries (`CLEVO_KeyboardColour.exe`, `InsydeDCHU.dll`), preventing clean standalone open-source distribution.
3. **`NtSuspendProcess` Process Control:** Pausing a "Native CLEVO" theme uses `ntdll.NtSuspendProcess` on a child process instead of clean thread/timer state synchronization, and UI preview diverges from the child process's actual frames.
4. **Hardcoded `backlight on/off` Semantics:** `CppKeyboardColour` implements `backlight on` by forcing `BLUE` (`0x0000FF`) rather than preserving user colour or using the EC's hardware master-enable/power registers (`0xE007F001`/`0x40010000`), requiring a `350 ms` workaround timer in `App.toggle_lighting()` and `App.apply_static()`.
5. **No Dedicated Hardware Brightness Channel:** Only software RGB scaling is used, discarding the EC's `0xF4` (`0–255`) hardware brightness command (though software scaling still remains necessary where EC brightness granularity or effect blending needs it).
6. **Minimal Diagnostics:** No structured engine diagnostics screen/API reporting detected laptop model, hardware specs (`PK0D`/`PSF1`), active transport backend, last executed hardware command, or structured error recovery counters.
7. **2.5× Speed Cap on Native Modes:** `CLEVO_KeyboardColour.exe` rejects speed factors above `2.5` (`250`), even though UI speed ranges `1–1000`.

---

## 6. Replacement Requirements

1. **Zero Proprietary Engine Dependencies:** Must not invoke, load, wrap, or bundle `CLEVO_KeyboardColour.exe` or `InsydeDCHU.dll`.
2. **Independent Windows Hardware Transport:**
   - Implement direct Windows ACPI-WMI access via Win32 `advapi32.dll` (`WmiOpenBlock`, `WmiExecuteMethodW`, `WmiQueryAllDataW`, `WmiCloseBlock`) against inbox `wmiacpi.sys` (`ACPI\PNP0C14\0`, GUID `ABBC0F6D-8EA1-11D1-00A0-C90629100000`, `WMBB`), **and/or** direct `ROOT\WMI` `CLEVO_GET` where registered — with zero external DLLs.
   - Verify all commands directly on the target Gigabyte G6 KF (`BIOS FD12`): `GCMD` (`0x52`), `CC20` (`0x0D`), and `SCMD(0x67)` (`0xE007F001` master enable, `0xE0003001` disable, `0xF0BBRRGG` RGB color, `0xF40000xx` brightness, `0x40010000`/`0x40000000` power).
3. **Full Capability Parity + Improvements:**
   - Hardware detection (`GIGABYTE G6 KF`, `SUBSYS_A5531558`, `PNP0C14`, `KBTP`), initialization with one-time master enable (`0xE007F001`), 24-bit RGB colour (`0–255`), brightness, ON/OFF, reset/default colour, error recovery (auto re-enable on resume/error), clean shutdown.
   - All **60 effects across 11 categories** (including all 9 "Native CLEVO" modes faithfully reproduced in-process via the serialized worker without spawning subprocesses, plus exact `RandomCycleTracker` and `ReactiveInputTracker` support).
4. **Performance & Concurrency:**
   - Dedicated single-writer hardware worker with bounded/coalesced latest-pending state, delta threshold, rate limiter, clean `Event`/generation cancellation, zero UI-thread blocking, zero process-spawning overhead.
5. **Diagnostics & Honest Capabilities:**
   - Structured diagnostics reporting laptop model, keyboard type, transport, init state, supported/unsupported operations, last command, last error, and failure counters.

---

## 7. Integration Plan

1. **Standalone `engine/` Package:** Build `engine/` cleanly with `core/`, `hardware/`, `protocols/`, `devices/`, `effects/`, `workers/`, `communication/`, `diagnostics/`, `tests/`, and full Markdown documentation.
2. **Hardware Engine Abstraction:** Introduce a thin adapter/facade inside `src\` so `App` can select between:
   - **`independent` (new independent engine)**
   - **`legacy` (`CLEVO_KeyboardColour.exe` + `InsydeDCHU.dll`)**
3. **Preserved UI & Settings:**
   - Keep all existing pages, 3D preview, 60 effects, presets, schedules, sleep timer, themes, and preferences untouched in layout and behavior.
   - Add an unobtrusive Engine Selection control & Diagnostics view inside **Settings → Hardware Status** allowing switching between `Independent Engine` and `Legacy CLEVO Engine` (plus fallback handling if initialization fails).
4. **Build System Updates:**
   - Support `--onefile` and `--onedir` in `build\build.bat` and `build\build_onefile.bat`, bundling the new `engine/` Python package (`core`, `hardware`, `protocols`, `devices`, `effects`, `workers`, `communication`, `diagnostics`) and `assets/`, without requiring or bundling proprietary binaries for the independent build.

---

## 8. Testing Plan

1. **Automated Unit & Simulation Tests (`engine/tests/`, using Mock Transport — never reported as physical hardware tests):**
   - RGB/BRG/hex validation and conversion.
   - Effect timing, 60-effect frame rendering, random-cycle rollover synchronization, reactive input tracking.
   - Worker coalescing, generation cancellation, bounded queue, pause/resume phase preservation, clean shutdown.
   - Device detection and SMBIOS/PnP/WMI mock scenarios.
   - Error recovery, disconnected device handling, CPU/memory profiling.
2. **Physical Hardware Proof of Concept & Acceptance Tests (on actual Gigabyte G6 KF):**
   - Laptop & keyboard detection (`GIGABYTE G6 KF`, `SUBSYS_A5531558`, `PNP0C14\0_0`, `KBTP = 0x06`).
   - Master enable (`0xE007F001`) + physical colour transitions (Red, Green, Blue, White, custom RGB hex).
   - Hardware brightness (`0xF4` and/or software-scaled brightness) and Lighting ON/OFF (`0x40010000` / `0x40000000` / `0xE0...`).
   - Static, animation, reactive, and "Native CLEVO" effects on physical hardware.
   - Long-running stability + CPU/RAM telemetry.
   - Final `--onefile` EXE launch, UAC elevation, and physical hardware control verification.
