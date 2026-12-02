"""Optional secondary Windows transport for systems exposing ROOT\\WMI CLEVO_GET.

Note: On Gigabyte G6 KF (BIOS FD12 with DCHU/AcpiBridge instead of clevomof.dll),
CLEVO_GET is absent in ROOT\\WMI, so is_available() safely returns False and the
primary WmiAcpiWin32Transport is used instead.
"""

import os
import subprocess
from typing import Optional

from engine.core.errors import HardwareNotFoundError, TransportError
from engine.protocols.clevo_ec import CMD_KB_LED, validate_safe_led_payload

from .transport import HardwareTransport


class RootWmiClevoTransport(HardwareTransport):
    """Fallback transport for CLEVO_GET.SetKBLED under ROOT\\WMI when clevomof.dll is active."""

    name = 'root_wmi_clevo_get'

    def __init__(self) -> None:
        self._opened = False

    def is_available(self) -> bool:
        if os.name != 'nt':
            return False
        try:
            proc = subprocess.run(
                [
                    'powershell',
                    '-NoProfile',
                    '-NonInteractive',
                    '-Command',
                    'if (Get-CimClass -Namespace root\\WMI -ClassName CLEVO_GET -ErrorAction SilentlyContinue) { exit 0 } else { exit 1 }',
                ],
                capture_output=True,
                timeout=3.0,
                creationflags=0x08000000,
            )
            return proc.returncode == 0
        except Exception:
            return False

    def is_open(self) -> bool:
        return self._opened

    def open(self) -> None:
        if not self.is_available():
            raise HardwareNotFoundError('ROOT\\WMI CLEVO_GET class is not registered on this host.')
        self._opened = True

    def close(self) -> None:
        self._opened = False

    def execute_u32(self, method_id: int, arg: int) -> int:
        if method_id != CMD_KB_LED:
            raise TransportError('ROOT\\WMI CLEVO_GET only implements SetKBLED (method 0x67).')
        safe = validate_safe_led_payload(arg)
        if os.name != 'nt':
            raise TransportError('ROOT\\WMI is only available on Windows.')
        ps = (
            "$c = Get-CimInstance -Namespace root\\WMI -ClassName CLEVO_GET -ErrorAction Stop | Select-Object -First 1; "
            f"Invoke-CimMethod -InputObject $c -MethodName SetKBLED -Arguments @{{ Data = [uint32]{safe} }} | Out-Null"
        )
        proc = subprocess.run(
            ['powershell', '-NoProfile', '-NonInteractive', '-Command', ps],
            capture_output=True,
            text=True,
            timeout=4.0,
            creationflags=0x08000000,
        )
        if proc.returncode != 0:
            raise TransportError((proc.stderr or proc.stdout or 'CLEVO_GET SetKBLED failed').strip())
        return 0x67

    def query_buffer(self, method_id: int, arg: int = 0) -> bytes:
        raise TransportError('ROOT\\WMI CLEVO_GET fallback does not support raw buffer queries.')

    def last_instance_name(self) -> Optional[str]:
        return r'CLEVO_GET.InstanceName="ACPI\PNP0C14\0_0"' if self._opened else None
