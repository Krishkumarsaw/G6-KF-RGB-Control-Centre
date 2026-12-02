"""Live Hardware Compatibility Matrix & Verification Status Registry.

Maintains strictly honest verification tiers:
- Verified: physically tested on real hardware with confirmed visual/electrical pass.
- Protocol-supported: implemented against documented/reverse-engineered OEM/open-source specs, awaiting physical verification.
- Experimental: detection + partial/stub encoder, disabled or gated until per-PID capture testing.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from engine.core.types import CompatibilityStatus, DeviceInfo


@dataclass(frozen=True)
class CompatibilityEntry:
    manufacturer: str
    device_family: str
    driver_id: str
    bus_protocol: str
    zone_support: str
    readback_support: str
    status: CompatibilityStatus
    notes: str


BASELINE_COMPATIBILITY_MATRIX: Tuple[CompatibilityEntry, ...] = (
    CompatibilityEntry(
        manufacturer='Gigabyte',
        device_family='Gigabyte G6 KF (BIOS FD12, Clevo WMBB/SCMD 0x67)',
        driver_id='clevo_acpi_wmi',
        bus_protocol='Windows ACPI-WMI (wmiacpi.sys, ABBC0F6D)',
        zone_support='Single-Zone RGB (BRG, KBTP=0x06)',
        readback_support='BIOS features (0x04690025) & KBTP specs only (no color readback)',
        status=CompatibilityStatus.VERIFIED,
        notes='Physically verified on Gigabyte G6 KF Windows 11 (colors, brightness, OFF/ON, animations, standalone EXE).',
    ),
    CompatibilityEntry(
        manufacturer='Gigabyte / Clevo / Tongfang OEM',
        device_family='Gigabyte G5 / G7 / Clevo / Tongfang Chassis (WMBB/SCMD 0x67)',
        driver_id='clevo_acpi_wmi',
        bus_protocol='Windows ACPI-WMI (wmiacpi.sys, ABBC0F6D)',
        zone_support='Single-Zone RGB or 3-Zone on KBTP=0x02',
        readback_support='BIOS specs/features only (no color readback)',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='Uses compatible WMBB/SCMD 0x67 protocol; untested on models other than G6 KF.',
    ),
    CompatibilityEntry(
        manufacturer='Microsoft / Windows 11',
        device_family='Dynamic Lighting Keyboards (HID UsagePage 0x0059)',
        driver_id='windows_lamparray',
        bus_protocol='Windows LampArray / HID 0x0059',
        zone_support='Multi-Zone / Per-Key Lamp Index',
        readback_support='Capabilities / LampCount',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='Standardized OS-native dynamic lighting for compatible Win11 22H2+ devices.',
    ),
    CompatibilityEntry(
        manufacturer='QMK / VIA / Keychron / Glorious',
        device_family='QMK RawHID / VIA Mechanical Keyboards',
        driver_id='generic_qmk_hid',
        bus_protocol='USB HID RawHID (UsagePage 0xFF60, Usage 0x61)',
        zone_support='Global HSV / RGB Matrix',
        readback_support='Command echo / No color matrix guarantee',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='Matches documented QMK VIA 32-byte RawHID ChannelRGBMatrix 0x07 protocol.',
    ),
    CompatibilityEntry(
        manufacturer='ASUS / ROG / TUF',
        device_family='ROG / TUF Aura Laptop Keyboards (PIDs 0x1854..0x1A30)',
        driver_id='asus_aura_hid',
        bus_protocol='USB HID Report 0x5D (B3/B5/B4)',
        zone_support='Single-Zone RGB',
        readback_support='None',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='Implemented per documented G-Helper / OpenRGB 17-byte 0x5D spec.',
    ),
    CompatibilityEntry(
        manufacturer='Lenovo / Legion / LOQ',
        device_family='Legion 4-Zone ITE 8295 (VID 0x048D, C955..C995)',
        driver_id='lenovo_legion_4zone',
        bus_protocol='USB HID Report 0xCC 0x16 (33-byte)',
        zone_support='4-Zone Independent RGB',
        readback_support='None',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='4 independent RGB zones per OpenRGB / LenovoLegionToolkit protocol.',
    ),
    CompatibilityEntry(
        manufacturer='Razer',
        device_family='Razer Chroma USB Keyboards (VID 0x1532)',
        driver_id='razer_chroma_hid',
        bus_protocol='USB HID 90-byte Feature Report (XOR CRC)',
        zone_support='Global Static / Software Frame',
        readback_support='Status byte',
        status=CompatibilityStatus.PROTOCOL_SUPPORTED,
        notes='Implemented per OpenRazer 90-byte feature report + XOR checksum.',
    ),
    CompatibilityEntry(
        manufacturer='Gigabyte / AORUS',
        device_family='AORUS Fusion Native USB Keyboards (VID 0x1044)',
        driver_id='gigabyte_aorus_hid',
        bus_protocol='USB HID Vendor Interface (0xFF00+)',
        zone_support='Hardware-dependent',
        readback_support='Unknown',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='Safe detection stub; vendor USB packet format not physically verified.',
    ),
    CompatibilityEntry(
        manufacturer='Corsair',
        device_family='Corsair CUE / Bragi Keyboards (VID 0x1B1C)',
        driver_id='corsair_hid',
        bus_protocol='USB HID CUE/Bragi',
        zone_support='Hardware-dependent',
        readback_support='Unknown',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='Safe detection stub; requires live CUE/Bragi handshake capture.',
    ),
    CompatibilityEntry(
        manufacturer='Logitech',
        device_family='Logitech G HID++ 2.0 Keyboards (VID 0x046D)',
        driver_id='logitech_hidpp',
        bus_protocol='USB HID++ 2.0 (0x8070 / 0x8071)',
        zone_support='Zone / Per-key',
        readback_support='Feature index query',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='Safe detection stub; dynamic Root feature table requires live testing.',
    ),
    CompatibilityEntry(
        manufacturer='SteelSeries / MSI OEM',
        device_family='Apex / MSI SS HID Keyboards (0x1038 / 0x1770 / 0x1462)',
        driver_id='steelseries_hid',
        bus_protocol='USB HID Vendor Reports',
        zone_support='Per-Key / Zone',
        readback_support='Unknown',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='Safe detection stub; per-PID packet size differs across generations.',
    ),
    CompatibilityEntry(
        manufacturer='HP / OMEN / Victus',
        device_family='HP OMEN 4-Zone (ACPI\\HPQ6007)',
        driver_id='hp_omen_wmi',
        bus_protocol='Windows ACPI-WMI (12-byte 4-zone block)',
        zone_support='4-Zone RGB',
        readback_support='None',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='WMI GUID invocation disabled until live OMEN hardware test.',
    ),
    CompatibilityEntry(
        manufacturer='Dell / Alienware',
        device_family='AlienFX USB Controllers (VID 0x187C)',
        driver_id='dell_alienfx_hid',
        bus_protocol='USB HID AlienFX API v4 (34-byte)',
        zone_support='Multi-Zone / Per-Light ID',
        readback_support='Unknown',
        status=CompatibilityStatus.EXPERIMENTAL,
        notes='Safe detection + packet builder included; disabled pending live device test.',
    ),
)


def build_compatibility_matrix(
    *,
    detected_devices: Optional[List[DeviceInfo]] = None,
    unsupported_devices: Optional[List[Dict[str, str]]] = None,
    g6kf_physically_verified: bool = True,
) -> Dict[str, Any]:
    """Build combined static + live-discovered hardware compatibility snapshot."""
    entries: List[Dict[str, str]] = []
    for e in BASELINE_COMPATIBILITY_MATRIX:
        status = e.status
        if e.driver_id == 'clevo_acpi_wmi' and 'G6 KF' in e.device_family:
            status = CompatibilityStatus.VERIFIED if g6kf_physically_verified else CompatibilityStatus.PROTOCOL_SUPPORTED
        entries.append({
            'manufacturer': e.manufacturer,
            'device_family': e.device_family,
            'driver_id': e.driver_id,
            'bus_protocol': e.bus_protocol,
            'zone_support': e.zone_support,
            'readback_support': e.readback_support,
            'status': status.value,
            'notes': e.notes,
        })

    live_detected = [
        {
            'device_id': d.device_id,
            'name': d.name,
            'driver_id': d.driver_id,
            'transport': d.transport,
            'zones': d.zones,
            'status': (
                CompatibilityStatus.VERIFIED.value
                if (d.driver_id == 'clevo_acpi_wmi' and g6kf_physically_verified and ('G6 KF' in d.product.upper() or 'G6 KF' in d.name.upper() or d.pci_subsystem == 'A5531558'))
                else d.compatibility_status.value
            ),
            'connection_status': d.status,
        }
        for d in (detected_devices or [])
    ]

    return {
        'entries': entries,
        'live_detected': live_detected,
        'unsupported_attached': list(unsupported_devices or []),
    }
