"""Razer Chroma USB HID driver (VID 0x1532, 90-byte Feature Report + XOR CRC)."""

from __future__ import annotations

from typing import Any, Dict, List

from engine.core.color import scale_rgb
from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch
from engine.drivers.hid import BaseHidRgbDriver
from engine.drivers.usb import match_hid_candidates
from engine.protocols.hid_packets import VID_RAZER, build_razer_chroma_report

RAZER_CAPS = DeviceCapabilities(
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


class RazerChromaHidDriver(BaseHidRgbDriver):
    """Universal Razer Chroma driver speaking standard 90-byte HID feature reports with XOR CRC."""

    driver_id = 'razer_chroma_hid'
    driver_name = 'Razer Chroma USB HID Driver'
    driver_version = '1.0.0'
    supported_vendors = ('RAZER',)
    priority = 25
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(self, match: DriverMatch | None = None, *, transport=None) -> None:
        super().__init__(match=match, transport=transport, default_capabilities=RAZER_CAPS)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        cands = match_hid_candidates(
            list(context.get('hid_devices') or ()),
            vids=(VID_RAZER,),
            require_output_or_feature=True,
        )
        matches: List[DriverMatch] = []
        seen_pid: set[int] = set()
        for dev in cands:
            pid = int(dev['pid'])
            # Select primary Razer Chroma 90-byte feature interface or vendor interface
            if int(dev.get('feature_len', 0)) < 90 and int(dev.get('usage_page', 0)) < 0xFF00:
                continue
            if pid in seen_pid:
                continue
            seen_pid.add(pid)
            name = str(dev.get('product') or '').strip() or f'Razer Chroma Keyboard ({pid:04X})'
            matches.append(
                DriverMatch(
                    device_id=f'razer_{VID_RAZER:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=name,
                    short_name=name[:24],
                    vendor='Razer',
                    model=name,
                    connection_type='USB HID Razer 90-byte Chroma',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=RAZER_CAPS,
                    compatibility_status=CompatibilityStatus.PROTOCOL_SUPPORTED,
                    requires_admin=False,
                    vid=VID_RAZER,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes='OpenRazer/OpenRGB 90-byte Feature Report protocol (Report ID 0x00, XOR CRC).',
                )
            )
        return matches

    def _apply_hw_state_locked(self) -> None:
        bright = self._state.brightness_pct if self._state.power_on else 0
        scaled = scale_rgb(self._state.color, bright)
        # Extended LED matrix / standard static effect (cmd_class=0x03 or 0x0F; standard 0x0F effect 0x01 static)
        # Arguments: [varstore=0x01, led_id=0x05 (backlight), effect=0x01(static), 0x00, 0x01, R, G, B]
        args = bytes([0x01, 0x05, 0x01, 0x00, 0x01, scaled.r, scaled.g, scaled.b])
        pkt = build_razer_chroma_report(0x0F, 0x02, args, transaction_id=0x1F)
        self._transport.send_feature_report(pkt)
