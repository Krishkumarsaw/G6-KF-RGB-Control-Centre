"""Verified hardware identifier catalog (PCI, ACPI, USB VID/PID) across manufacturers."""

from __future__ import annotations

from typing import Dict, Tuple

from engine.core.types import CompatibilityStatus

# Known USB Vendor IDs (hex integers from official USB-IF / OpenRGB databases)
USB_VENDORS: Dict[int, str] = {
    0x046D: 'Logitech',
    0x048D: 'Integrated Technology Express (ITE)',
    0x04D9: 'Holtek Semiconductor',
    0x0951: 'Kingston / HyperX',
    0x0B05: 'ASUSTek (ROG / TUF)',
    0x0C45: 'Microdia / Sonix (OEM Mechanical)',
    0x1038: 'SteelSeries',
    0x1044: 'Gigabyte / AORUS',
    0x1462: 'MSI (Micro-Star)',
    0x1532: 'Razer',
    0x1770: 'MSI (SteelSeries OEM)',
    0x17EF: 'Lenovo / Legion',
    0x1B1C: 'Corsair',
    0x2516: 'Cooler Master',
    0x258A: 'Sino Wealth / Glorious OEM',
    0x320F: 'Glorious',
    0x3434: 'Keychron',
    0xFEED: 'QMK Open-Source Firmware',
}

# Verified USB-IF vendor classification mapped to default honest status
# Note: Individual VID/PID entries never override hardware handshake or capability checks.
PROTOCOL_CATALOG_SUMMARY: Tuple[Dict[str, str], ...] = (
    {
        'family': 'Gigabyte G6 KF (Clevo ODM)',
        'bus': 'Windows ACPI-WMI (WMBB / SCMD 0x67)',
        'driver_id': 'clevo_acpi_wmi',
        'status': CompatibilityStatus.VERIFIED.value,
        'notes': 'Physically verified on Gigabyte G6 KF Windows 11 (BIOS FD12, PCI A5531558).',
    },
    {
        'family': 'QMK / VIA / OpenRGB USB Keyboards',
        'bus': 'USB HID RawHID (0xFF60 / 0xFF00)',
        'driver_id': 'generic_qmk_hid',
        'status': CompatibilityStatus.PROTOCOL_SUPPORTED.value,
        'notes': 'Supports VIA/QMK RGB Matrix dynamic key/global commands where exposed.',
    },
    {
        'family': 'Windows 11 Dynamic Lighting (LampArray)',
        'bus': 'Windows.Devices.Lights.LampArray / HID 0x0059',
        'driver_id': 'windows_lamparray',
        'status': CompatibilityStatus.PROTOCOL_SUPPORTED.value,
        'notes': 'Standardized OS-native RGB interface on Win11 22H2+ compatible hardware.',
    },
)
