"""Generic QMK / VIA RawHID (UsagePage 0xFF60, Usage 0x0061) keyboard RGB driver."""

from __future__ import annotations

from typing import Any, Dict, List

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch
from engine.drivers.hid import BaseHidRgbDriver
from engine.protocols.hid_packets import (
    VID_GLORIOUS,
    VID_KEYCHRON,
    VID_QMK,
    build_via_lighting_set_packets,
)

# Verified QMK/VIA Open-Source Keyboard USB VIDs + Keychron/Glorious VIA lines
KNOWN_QMK_VIA_VIDS = (VID_QMK, VID_KEYCHRON, VID_GLORIOUS, 0x04D9, 0x258A)
QMK_RAWHID_USAGE_PAGE = 0xFF60
QMK_RAWHID_USAGE = 0x0061

QMK_VIA_CAPS = DeviceCapabilities(
    rgb_support=True,
    single_zone_rgb=True,
    multi_zone_rgb=False,
    per_key_rgb=False,
    zone_count=1,
    zone_names=('All',),
    brightness_adjustment=True,
    hardware_brightness=True,
    hardware_native_effects=True,
    software_effects=True,
    native_clevo_effects=False,
    animation_support=True,
    effect_speed_control=True,
    custom_color_support=True,
    hardware_power_toggle=True,
    device_state_readback=False,
)


class GenericQmkViaDriver(BaseHidRgbDriver):
    """Supports open-source QMK / VIA keyboards (including Keychron & Glorious QMK builds)."""

    driver_id = 'generic_qmk_hid'
    driver_name = 'QMK / VIA RawHID Keyboard RGB Driver'
    driver_version = '1.0.0'
    supported_vendors = ('QMK', 'VIA', 'KEYCHRON', 'GLORIOUS')
    priority = 30
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(self, match: DriverMatch | None = None, *, transport=None) -> None:
        super().__init__(match=match, transport=transport, default_capabilities=QMK_VIA_CAPS)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        matches: List[DriverMatch] = []
        for dev in context.get('hid_devices') or ():
            up = int(dev.get('usage_page', 0))
            u = int(dev.get('usage', 0))
            out_len = int(dev.get('output_len', 0))
            if up != QMK_RAWHID_USAGE_PAGE or u != QMK_RAWHID_USAGE:
                continue
            if out_len not in (32, 33):
                continue
            vid = int(dev.get('vid', 0))
            pid = int(dev.get('pid', 0))
            prod = str(dev.get('product') or '').strip()
            mfr = str(dev.get('manufacturer') or '').strip()
            # Conservative check: require either recognized QMK/VIA VID or QMK/Keychron/VIA label
            tag = f'{mfr} {prod}'.upper()
            if vid not in KNOWN_QMK_VIA_VIDS and not any(w in tag for w in ('QMK', 'VIA', 'KEYCHRON', 'VIAL')):
                continue
            name = prod or f'QMK/VIA Keyboard ({vid:04X}:{pid:04X})'
            matches.append(
                DriverMatch(
                    device_id=f'qmk_via_{vid:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=name,
                    short_name=name[:24],
                    vendor=mfr or 'QMK/VIA',
                    model=prod or 'QMK Keyboard',
                    connection_type='USB HID RawHID (0xFF60)',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=QMK_VIA_CAPS,
                    compatibility_status=CompatibilityStatus.PROTOCOL_SUPPORTED,
                    requires_admin=False,
                    vid=vid,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes='Matches QMK/VIA 32-byte RawHID UsagePage 0xFF60 Usage 0x61.',
                )
            )
        return matches

    def _apply_hw_state_locked(self) -> None:
        bright = self._state.brightness_pct if self._state.power_on else 0
        pkts = build_via_lighting_set_packets(
            self._state.color,
            brightness_pct=bright,
            effect_id=1,
        )
        for pkt in pkts:
            # Windows HID output reports often prepend Report ID 0x00 if endpoint expects 33 bytes
            expected_len = 33 if getattr(self.match, 'hid_path', '') and self._looks_like_33() else 32
            wire = (b'\x00' + pkt) if expected_len == 33 and len(pkt) == 32 else pkt
            self._transport.send_output_report(wire)

    def _looks_like_33(self) -> bool:
        return False
