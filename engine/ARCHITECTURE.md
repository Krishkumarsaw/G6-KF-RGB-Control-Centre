# Universal RGB Engine Architecture

## Layer Separation

```
  Tk Desktop UI (src/g6kf_rgb_tray.py, ui_shell.py, ui_settings.py)
               │
               ▼
  UniversalRgbFacade / App Coordinator (engine/communication/, src/device_manager.py)
               │
               ▼
  MultiDeviceCoordinator & ProfileStore (Sole Active Hardware Engine)
      │
      ├── AnimationController (~30 FPS preview + 0.25s coalesced HW frames)
      ├── UniversalEffectRenderer (Single-Zone / Multi-Zone / Per-Key adaptation)
      │
      ▼  [1 dedicated HardwareWorker thread per device]
  RgbDriver Plugins (ClevoAcpiWmiDriver, AsusAuraHidDriver, LenovoLegionHidDriver, ...)
      │
      ▼
  Protocols & Transports (WmiAcpiWin32Transport -> wmiacpi.sys | Win32HidTransport -> hid.dll)
```

## Key Architectural Rules

1. **No manufacturer logic in the universal core:** `core/`, `effects/`, `profiles/`, `workers/`, and `communication/` speak only generic `RgbDriver`, `DeviceCapabilities`, and `RgbColor` interfaces.
2. **Thread confinement & coalescing:** Each hardware device owns one `HardwareWorker` thread with:
   - An ordered control queue for discrete commands (`initialize`, `set_color`, `set_brightness`, `set_lighting_state`, `set_zone_colors`, `shutdown`).
   - A bounded 1-slot pending frame slot for animations so slow ACPI-WMI / USB HID interfaces never build backpressure or UI stalls.
3. **Fault isolation:** `DriverRegistry.discover_all()` wraps every `detect()` call individually so a failing driver never disrupts discovery of healthy hardware.
4. **Native-equivalent effects without child processes:** On Clevo/G6 KF (`apply_effect() -> False`), all 60 effects across all 11 categories (including all 9 `Native CLEVO` patterns) stream cleanly in Python via `HardwareWorker`, eliminating `CLEVO_KeyboardColour.exe` and `NtSuspendProcess`.
5. **Capability-driven geometry scaling:** `UniversalEffectRenderer` adapts a single effect definition dynamically:
   - Single-zone: global RGB output (`set_color(rgb)`).
   - Multi-zone (`zone_count > 1`): spatially phase-shifted per-zone map (`set_zone_colors(zones)`).
   - Per-key (`per_key_rgb=True`): spatially distributed key/lamp map (`set_color(..., per_key=...)`).
