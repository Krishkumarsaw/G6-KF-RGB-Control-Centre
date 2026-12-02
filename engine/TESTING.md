# Engine Testing Guide

We strictly separate **automated unit / mock tests** from **live physical hardware acceptance tests**.

## 1. Automated Unit & Mock Integration Suite (Safe Without Admin)

Runs deterministic tests covering protocol encoders, safety allowlists, driver validation, fault-isolated discovery, all 60 effects & 11 categories, worker coalescing, multi-device isolation/groups, Tk UI app regression, and resource leak checks:

```powershell
python -m unittest discover -s engine\tests -v
```

> All hardware transport calls inside `engine\tests` execute against `MockHardwareTransport`, `MockHidTransport`, and `MockLampArrayTransport`. Passing `unittest` proves software logic, NOT physical keyboard LED actuation.

## 2. Live Read-Only Discovery Inspection (Non-Admin Safe)

```powershell
python -c "from engine.discovery import DiscoveryPipeline; print(DiscoveryPipeline().discover()['devices'])"
```

## 3. Physical Hardware Verification on Gigabyte G6 KF (Requires Administrator)

Because Windows requires Administrator privileges to open `wmiacpi.sys` GUID `ABBC0F6D-8EA1-11D1-00A0-C90629100000`, physical hardware scripts must be run from an elevated prompt (or Right-click -> **Run as administrator**):

- **PoC Script:** `engine\diagnostics\run_poc_admin.bat` -> writes `engine\diagnostics\last_hardware_poc.json`
- **Full Acceptance & EXE Check:** `engine\diagnostics\run_acceptance_admin.bat` -> writes `engine\diagnostics\last_physical_acceptance.json`

Verified checks in `run_physical_acceptance.py`:
1. Host detection (`GIGABYTE G6 KF`, `A5531558`) & standard non-RGB USB HID rejection (`1A2C:4224`).
2. `WmiAcpiWin32Transport` + `ClevoAcpiWmiDriver` initialization (`0x52`, `0x60`, `0x0D`, `0xE007F001`).
3. Direct Red, Green, Blue, Custom Orange `#FF6600` changes.
4. Hardware brightness sweep (`25%`, `60%`, `100%`).
5. Lighting Power OFF / ON recovery.
6. Sustained 6-second animation stability benchmark (`breathe`, `colourtransform`, `rainbow_wave`) recording CPU% and memory MB.
7. Clean shutdown and standalone `--onefile` EXE launch verification without companion proprietary files.
