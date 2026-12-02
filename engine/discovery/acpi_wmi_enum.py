"""Read-only ACPI and WMI node discovery across OEM laptop interfaces."""

from __future__ import annotations

import os
from typing import Dict

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


# Known OEM ACPI PnP device IDs checked strictly read-only in Registry
KNOWN_ACPI_PREFIXES = {
    'pnp0c14': 'PNP0C14',   # Generic Windows ACPI-WMI Mapper (Clevo WMI_, ASUS, Lenovo, etc.)
    'clv0001': 'CLV0001',   # Clevo / Insyde DCHU AcpiBridge
    'clv0002': 'CLV0002',   # Clevo DCHU secondary node
    'atk4001': 'ATK4001',   # ASUS ROG/TUF ATK ACPI
    'atk4002': 'ATK4002',   # ASUS ATK ACPI v2
    'asus2018': 'ASUS2018', # ASUS Armoury/WMI node
    'ite829x': 'ITE829',    # ITE keyboard controller node prefix
    'vpc2004': 'VPC2004',   # Lenovo Virtual Power Controller (Legion/IdeaPad)
    'msi1401': 'MSI1401',   # MSI Mystic/SteelSeries ACPI helper
    'hpq6007': 'HPQ6007',   # HP Hotkey/WMI ACPI node
    'awcc001': 'AWCC',      # Dell Alienware Command Center ACPI node
}


def scan_acpi_nodes() -> Dict[str, bool]:
    """Scan HKLM\\SYSTEM\\CurrentControlSet\\Enum\\ACPI for relevant OEM nodes."""
    flags = {k: False for k in KNOWN_ACPI_PREFIXES}
    if os.name != 'nt' or winreg is None:
        return flags
    acpi_root = r'SYSTEM\CurrentControlSet\Enum\ACPI'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, acpi_root) as root:
            idx = 0
            existing: list[str] = []
            while True:
                try:
                    name = winreg.EnumKey(root, idx).upper()
                    existing.append(name)
                    idx += 1
                except OSError:
                    break
        for flag, prefix in KNOWN_ACPI_PREFIXES.items():
            flags[flag] = any(entry.startswith(prefix) for entry in existing)
    except OSError:
        pass
    return flags
