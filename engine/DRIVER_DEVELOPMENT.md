# Driver Developer Guide

Follow this guide to add support for a new keyboard or laptop RGB controller without touching the universal core or desktop UI.

## 1. Implement `RgbDriver`

Copy `engine/drivers/example_driver.py` into a new subpackage under `engine/drivers/<vendor>/`:

Required class attributes:
- `driver_id`: unique lowercase identifier (e.g. `'acme_hid'`)
- `driver_name`: human-readable name
- `driver_version`: semantic version string
- `supported_vendors`: tuple of vendor strings
- `priority`: integer matching priority (lower runs earlier; OEM laptop WMI typically `10–30`, HID `20–80`)
- `requires_admin`: `True` for ACPI-WMI / kernel-restricted paths, `False` for user-mode USB HID
- `compatibility_status`: `CompatibilityStatus.PROTOCOL_SUPPORTED` (if implemented against verified protocol specs) or `CompatibilityStatus.EXPERIMENTAL` (if incomplete or unverified). Never mark `VERIFIED` before physical hardware tests pass!

Required methods:
- `@classmethod def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]`
  Must perform read-only checks on `smbios`, `acpi`, `pci_subsystems`, `hid_devices`, or `lamparray`. **Never** match solely by manufacturer name—require a specific VID/PID + UsagePage/Usage or ACPI/WMI node!
- `initialize()`, `get_capabilities()`, `set_color(...)`, `set_brightness(...)`, `set_lighting_state(...)`, `get_device_state()`, `shutdown()`
- Optional: `set_zone_colors(zone_colors)` for atomic multi-zone USB packet batching; `apply_effect()` returning `True` only for real firmware-native effects (return `False` to let `UniversalEffectRenderer` drive all 60 effects cleanly).

## 2. Register the Driver

Add your class to `ALL_BUILTIN_DRIVERS` in `engine/drivers/__init__.py` or register dynamically via `DriverRegistry.register(...)`.

## 3. Validate and Test Before Hardware Dispatch

Run the automated contract validator & test suite:

```powershell
python -m unittest discover -s engine\tests -v
```

`validate_driver_class()` verifies inheritance, non-abstract implementation, metadata completeness, and method callability automatically for every built-in driver.
