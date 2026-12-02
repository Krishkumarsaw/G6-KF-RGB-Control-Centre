"""SMBIOS and PCI subsystem identification utilities for universal discovery."""

from __future__ import annotations

import os
import re
from typing import Dict, List

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

_SUBSYS_RE = re.compile(r'SUBSYS_([0-9A-Fa-f]{8})')


def read_smbios() -> Dict[str, str]:
    """Read SMBIOS manufacturer, product name, family, and BIOS version cleanly."""
    info = {'manufacturer': '', 'product': '', 'family': '', 'bios_version': ''}
    if os.name != 'nt' or winreg is None:
        return info
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\BIOS') as k:
            mapping = (
                ('manufacturer', 'SystemManufacturer'),
                ('product', 'SystemProductName'),
                ('family', 'SystemFamily'),
                ('bios_version', 'BIOSVersion'),
            )
            for field, reg_name in mapping:
                try:
                    val, _ = winreg.QueryValueEx(k, reg_name)
                    info[field] = str(val).strip()
                except OSError:
                    pass
    except OSError:
        pass
    return info


def scan_pci_subsystems(vendor_suffix: str = '') -> List[str]:
    """Enumerate unique PCI SUBSYS_<DEV><VEN> IDs from Windows Registry."""
    found: List[str] = []
    if os.name != 'nt' or winreg is None:
        return found
    suffix = vendor_suffix.upper().strip()
    pci_root = r'SYSTEM\CurrentControlSet\Enum\PCI'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, pci_root) as root:
            idx = 0
            while True:
                try:
                    dev_key = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                m = _SUBSYS_RE.search(dev_key)
                if m:
                    subsys = m.group(1).upper()
                    if suffix and not subsys.endswith(suffix):
                        continue
                    if subsys not in found:
                        found.append(subsys)
    except OSError:
        pass
    return found


def normalize_vendor(manufacturer: str) -> str:
    """Normalize SMBIOS manufacturer strings to canonical vendor identifiers."""
    up = (manufacturer or '').upper()
    if 'GIGABYTE' in up or 'AORUS' in up:
        return 'GIGABYTE'
    if 'CLEVO' in up or 'KAPOK' in up:
        return 'CLEVO'
    if 'ASUSTEK' in up or 'ASUS' in up or 'ROG' in up:
        return 'ASUS'
    if 'MICRO-STAR' in up or 'MSI' in up:
        return 'MSI'
    if 'LENOVO' in up:
        return 'LENOVO'
    if 'HP' in up or 'HEWLETT' in up:
        return 'HP'
    if 'DELL' in up or 'ALIENWARE' in up:
        return 'DELL'
    if 'ACER' in up:
        return 'ACER'
    if 'RAZER' in up:
        return 'RAZER'
    if 'TONGFANG' in up:
        return 'TONGFANG'
    if 'FRAMEWORK' in up:
        return 'FRAMEWORK'
    return manufacturer.strip().upper() or 'UNKNOWN'
