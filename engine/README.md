# Hardware Engine Setup (`engine/`)

`CLEVO_KeyboardColour.exe` and `InsydeDCHU.dll` are **not tracked in this Git repository** due to copyright and proprietary OEM licensing restrictions (see [`../THIRD_PARTY_NOTICES.md`](../THIRD_PARTY_NOTICES.md)).

To enable real keyboard RGB output when running from source or building an EXE locally, place the following two files inside this `engine/` folder:

1. **`CLEVO_KeyboardColour.exe`** — Command-line utility from the upstream project [`DeviceIoControl/CppKeyboardColour`](https://github.com/DeviceIoControl/CppKeyboardColour).
2. **`InsydeDCHU.dll`** — Proprietary OEM DCHU ACPI/WMI interface library shipped with official GIGABYTE / CLEVO Control Center / OEM Hotkey driver packages for compatible laptops (commonly found in the installed OEM Control Center directory on supported systems).

## Running Without `engine/` Binaries

The desktop UI, virtual keyboard preview, presets, scheduler, and theme controls still open and work for UI testing when the `engine/` binaries are absent; the status pill displays **Engine missing** (`DLL missing`) and hardware lighting commands are skipped safely.
