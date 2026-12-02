"""ASUS ROG / TUF Aura USB HID driver (VID 0x0B05, 0x5D B3/B5/B4 protocol)."""

from __future__ import annotations

from typing import Any, Dict, List

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch
from engine.drivers.hid import BaseHidRgbDriver
from engine.drivers.usb import match_hid_candidates
from engine.protocols.hid_packets import VID_ASUS, build_asus_aura_packets

# Verified ASUS ROG/TUF laptop Aura keyboard PIDs (G-Helper / OpenRGB / rogauracore)
ASUS_AURA_KB_PIDS = (0x1854, 0x1866, 0x1869, 0x18C6, 0x19B6, 0x1A30)

ASUS_AURA_CAPS = DeviceCapabilities(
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


class AsusAuraHidDriver(BaseHidRgbDriver):
    """Drives ASUS ROG / TUF Aura HID controllers via documented 17-byte 0x5D reports."""

    driver_id = 'asus_aura_hid'
    driver_name = 'ASUS ROG / TUF Aura HID Driver'
    driver_version = '1.0.0'
    supported_vendors = ('ASUS', 'ASUSTEK', 'ROG', 'TUF')
    priority = 20
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(self, match: DriverMatch | None = None, *, transport=None) -> None:
        super().__init__(match=match, transport=transport, default_capabilities=ASUS_AURA_CAPS)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        cands = match_hid_candidates(
            list(context.get('hid_devices') or ()),
            vids=(VID_ASUS,),
            pids=ASUS_AURA_KB_PIDS,
            usage_pages=(0xFF31, 0xFF00),
            require_output_or_feature=True,
        )
        matches: List[DriverMatch] = []
        for dev in cands:
            vid = int(dev['vid'])
            pid = int(dev['pid'])
            name = str(dev.get('product') or '').strip() or f'ASUS ROG/TUF Aura Keyboard ({pid:04X})'
            matches.append(
                DriverMatch(
                    device_id=f'asus_aura_{vid:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=name,
                    short_name='ASUS Aura KB',
                    vendor='ASUS',
                    model=name,
                    connection_type='USB HID Aura (0x5D)',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=ASUS_AURA_CAPS,
                    compatibility_status=CompatibilityStatus.PROTOCOL_SUPPORTED,
                    requires_admin=False,
                    vid=vid,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes='ASUS Aura 17-byte 0x5D B3/B5/B4 protocol (G-Helper / OpenRGB spec).',
                )
            )
        return matches

    def _apply_hw_state_locked(self) -> None:
        bright = self._state.brightness_pct if self._state.power_on else 0
        set_pkt, commit_pkt, apply_pkt = build_asus_aura_packets(
            self._state.color,
            mode=0x00,
            brightness_pct=bright,
        )
        self._transport.send_feature_report(set_pkt)
        self._transport.send_feature_report(commit_pkt)
        self._transport.send_feature_report(apply_pkt)
