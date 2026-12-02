# G6 KF RGB Control Centre — Effects Upgrade Final Build Reference

## 1. Architecture & Finalized Modules

- **[`src/effect_library.py`](../src/effect_library.py):** Consolidated, non-redundant library of **60 distinct effects** across **11 categories** (`Static`, `Breathing`, `Pulse`, `Wave`, `Rainbow`, `Gradient`, `Reactive`, `Animation`, `Single Colour`, `Atmosphere`, `Native CLEVO`), replacing duplicate timing/palette variants with configurable parameters (`temperature`, `smoothness`, `hold`, `sharpness`, `beats`, `wave_shape`, `direction`, `hue_step`, `pulse_depth`, `mood`) while automatically migrating legacy IDs (`LEGACY_EFFECT_ALIASES`) and `auto_color=True` configs.
- **[`src/cycle_color.py`](../src/cycle_color.py):** `RandomCycleTracker` synchronizes **Random Colour After Cycle** changes strictly to completed cycle periods (`elapsed // effect_cycle_seconds`), preserving the user's starting colour on cycle `0` with four modes, duplicate avoidance, vibrancy floor, and smooth or instant cycle transitions.
- **[`src/g6kf_rgb_tray.py`](../src/g6kf_rgb_tray.py):** Decoupled animation clock (`30 FPS` UI preview while visible, throttled when hidden in tray) from a coalescing async hardware writer (`0.25 s` serialized CLEVO output), phase-preserving Pause/Resume, and pure-Python worker-to-UI queues (`post_ui()` / `_pump_ui_queues()`) with zero cross-thread Tcl calls.
- **[`src/keyboard_3d.py`](../src/keyboard_3d.py):** Accelerated live 3D keyboard compositing with LUT caching, reusable zero masks, RGB glow blending, and a bounded per-colour frame cache.
- **[`src/ui_home.py`](../src/ui_home.py), [`src/ui_effects.py`](../src/ui_effects.py) & [`src/ui_shell.py`](../src/ui_shell.py):** Active Lighting **Effects** button dynamically focuses and scrolls directly to the running effect (`ACTIVE` / `PAUSED` badge, category auto-selection, conflicting search/filter reset), paired with Dark & Light theme contrast/`1 px` border styling and upward bottom-sidebar device selector.
- **[`src/reactive_input.py`](../src/reactive_input.py) & [`src/device_manager.py`](../src/device_manager.py):** Win32 RawInput zone-wide typing reactivity (privacy-safe timing only) and async SMBIOS/PnP device discovery with OEM `InsydeDCHU.dll` fallback.

---

## 2. Final Effect Inventory (`60` Effects Across `11` Categories)

| Category | Count | Effects |
| :--- | :---: | :--- |
| **Static** | 2 | `static_solid`, `static_white_balance` |
| **Breathing** | 4 | `sc_breathing`, `box_breathing`, `breath_dual`, `breath_crimson` |
| **Pulse** | 7 | `sc_pulse`, `pulse_double`, `triple_pulse`, `sc_heartbeat`, `double_heartbeat`, `rhythmic_fade`, `metronome` |
| **Wave** | 4 | `sc_wave`, `wave_gradient`, `wave_cyber`, `wave_reverse_pulse` |
| **Rainbow** | 5 | `rainbow_cycle`, `rainbow_wave`, `rainbow_breathe`, `rainbow_pulse`, `spectrum_drift` |
| **Gradient** | 6 | `two_colour_fade`, `three_colour_fade`, `sunset_transition`, `grad_static_blend`, `grad_prism_sweep`, `random_smooth` |
| **Reactive** | 4 | `reactive_type_glow`, `reactive_type_pulse`, `reactive_cadence_heat`, `reactive_activity_fade` *(zone-wide Win32 input reactivity)* |
| **Animation** | 8 | `strobe`, `anim_double_flash`, `anim_alternating`, `anim_colour_chase`, `anim_rainbow_strobe`, `anim_multi_flash`, `anim_random_pop`, `sos` |
| **Single Colour** | 2 | `sc_shimmer`, `sc_alternating_dim` |
| **Atmosphere** | 9 | `candlelight`, `ocean_mood`, `aurora`, `lava_glow`, `moonlight`, `sunrise`, `arctic_ice`, `forest_mood`, `eclipse` |
| **Native CLEVO** | 9 | `breathe`, `freshbreathe`, `colourtransform`, `blink`, `heartbeat`, `sakuratransform`, `pinkbreathe`, `sunsetbreathe`, `sakurasunset` |

---

## 3. Standalone Final Build

- **Executable:** `dist\G6 KF RGB Control Centre.exe`
- **Packaging:** Built with `build\build_onefile.bat` (`PyInstaller --onefile --windowed`) bundling `assets\` and `engine\` (`CLEVO_KeyboardColour.exe` + `InsydeDCHU.dll`) plus `pystray` metadata.

---

## 4. Hardware Capabilities & Honest Limitations

- **Single-Zone Global Output Only:** GIGABYTE G6 KF hardware exposes single-zone global keyboard colour writes (`colour <HEX6>` / `backlight on|off` / native firmware `theme`). Per-key addressing is not supported by the hardware controller; `Reactive` effects modulate the entire keyboard zone smoothly.
- **No Hardware Readback:** The CLEVO WMI / `InsydeDCHU.dll` path is write-only. The 3D keyboard preview and status pills reflect the software controller state.
- **USB HID Keyboards:** Generic external USB HID keyboards detected by Windows PnP are filtered out from controllable targets.
- **Administrator Elevation:** `CLEVO_KeyboardColour.exe` declares `<requestedExecutionLevel level='requireAdministrator'/>`; elevated execution is required on Windows to write keyboard registers.
