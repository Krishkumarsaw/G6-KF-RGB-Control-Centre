# Hardware & Privilege Safety Guarantees

1. **Allowlisted SCMD `0x67` LED Payloads Only (`engine/protocols/clevo_ec.py`):**
   Every ACPI-WMI keyboard LED command passes `validate_safe_led_payload()` before `WmiExecuteMethodW` is called:
   - Colour prefix `0xF0_BB_RR_GG`
   - Brightness prefix `0xF4_00_00_xx`
   - Verified control constants: `0xE007F001` (Master Enable), `0xE0003001` (Master Disable), `0x40010000` (Power ON), `0x40000000` (Power OFF)
   All arbitrary, undocumented, fan, thermal, or EC register writes are rejected with `CommandRejectedError`.

2. **512-Byte WMI Output Buffer Prevention (`engine/hardware/wmi_acpi_win32.py`):**
   `wmiacpi.sys` evaluates ASL methods twice if the caller supplies an output buffer that triggers `ERROR_INSUFFICIENT_BUFFER`. The transport always passes a `>= 512`-byte output buffer on every `WmiExecuteMethodW` call so side-effecting LED writes execute strictly once.

3. **Respect Windows Security Boundaries:**
   The engine never attempts UAC bypasses, token theft, kernel driver spoofing, or undocumented DCHU IOCTL guessing. Non-elevated sessions display a clear **Needs admin** state cleanly while UI previews and discovery remain operational.

4. **Safe Experimental Driver Guard (`engine/drivers/hid/experimental_hid.py`):**
   Unverified vendor HID and WMI stubs refuse hardware writes cleanly with `NotImplementedError` rather than sending speculative packets to unknown PIDs.

5. **Clean Resource & Thread Shutdown:**
   Closing the app cancels timers, stops `AnimationController`, joins `HardwareWorker` threads, closes Win32 WMI/HID handles cleanly, and restores clean handle state.
