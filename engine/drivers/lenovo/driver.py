"""Lenovo Legion / LOQ 4-Zone ITE 8295 USB HID RGB driver."""

from __future__ import annotations

from typing import Any, Dict, List

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch
from engine.drivers.hid import BaseHidRgbDriver
from engine.drivers.usb import match_hid_candidates
from engine.protocols.hid_packets import VID_ITE_LENOVO, build_lenovo_legion_4zone_packet

# Documented ITE 8295 4-zone Legion laptop PIDs (LenovoLegionToolkit / OpenRGB)
LENOVO_LEGION_4ZONE_PIDS = (0xC955, 0xC963, 0xC965, 0xC975, 0xC985, 0xC995)

LENOVO_4ZONE_CAPS = DeviceCapabilities(
    rgb_support=True,
    single_zone_rgb=True,
    multi_zone_rgb=True,
    per_key_rgb=False,
    zone_count=4,
    zone_names=('Zone1', 'Zone2', 'Zone3', 'Zone4'),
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


class LenovoLegionHidDriver(BaseHidRgbDriver):
    """4-zone RGB driver for Lenovo Legion / LOQ laptops (VID 0x048D, 33-byte 0xCC 0x16 report)."""

    driver_id = 'lenovo_legion_4zone'
    driver_name = 'Lenovo Legion / LOQ 4-Zone RGB Driver'
    driver_version = '1.0.0'
    supported_vendors = ('LENOVO', 'LEGION', 'LOQ')
    priority = 22
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(self, match: DriverMatch | None = None, *, transport=None) -> None:
        super().__init__(match=match, transport=transport, default_capabilities=LENOVO_4ZONE_CAPS)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        cands = match_hid_candidates(
            list(context.get('hid_devices') or ()),
            vids=(VID_ITE_LENOVO,),
            pids=LENOVO_LEGION_4ZONE_PIDS,
            usage_pages=(0xFF89, 0xFF00),
            require_output_or_feature=True,
        )
        matches: List[DriverMatch] = []
        for dev in cands:
            vid = int(dev['vid'])
            pid = int(dev['pid'])
            matches.append(
                DriverMatch(
                    device_id=f'lenovo_legion_{vid:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=f'Lenovo Legion 4-Zone Keyboard ({pid:04X})',
                    short_name='Legion 4-Zone',
                    vendor='LENOVO',
                    model=str(dev.get('product') or 'Legion ITE 4-Zone'),
                    connection_type='USB HID ITE (0xCC 0x16)',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=LENOVO_4ZONE_CAPS,
                    compatibility_status=CompatibilityStatus.PROTOCOL_SUPPORTED,
                    requires_admin=False,
                    vid=vid,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes='ITE 8295 33-byte 4-zone 0xCC 0x16 protocol (note: close Lenovo Vantage to avoid contention).',
                )
            )
        return matches

    def _apply_hw_state_locked(self) -> None:
        zones = [self._state.zone_colors.get(z, self._state.color) for z in self._capabilities.zone_names]
        bright = self._state.brightness_pct if self._state.power_on else 0
        pkt = build_lenovo_legion_4zone_packet(zones, brightness_pct=bright, effect=0x01)
        self._transport.send_feature_report(pkt)
