"""Shared parameterized base for Experimental USB HID peripheral RGB drivers."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch, RgbColor
from engine.drivers.usb import match_hid_candidates

from .base_hid import BaseHidRgbDriver

EXPERIMENTAL_STUB_CAPS = DeviceCapabilities(
    rgb_support=False,
    single_zone_rgb=False,
    multi_zone_rgb=False,
    per_key_rgb=False,
    brightness_adjustment=False,
    hardware_brightness=False,
    hardware_native_effects=False,
    software_effects=False,
    native_clevo_effects=False,
    animation_support=False,
    effect_speed_control=False,
    custom_color_support=False,
    hardware_power_toggle=False,
    device_state_readback=False,
)


class ExperimentalHidVendorDriver(BaseHidRgbDriver):
    """Base for conservative Experimental USB HID drivers that refuse unsafe live writes until PID-verified."""

    compatibility_status = CompatibilityStatus.EXPERIMENTAL
    vendor_vids: Tuple[int, ...] = ()
    known_pids: Tuple[int, ...] = ()
    usage_pages: Tuple[int, ...] = ()
    protocol_summary: str = 'Vendor USB HID protocol requires live PID capture verification.'
    packet_encoder: Optional[Callable[[RgbColor], bytes]] = None

    def __init__(
        self,
        match: Optional[DriverMatch] = None,
        *,
        transport=None,
        allow_experimental_writes: bool = False,
    ) -> None:
        super().__init__(match=match, transport=transport, default_capabilities=EXPERIMENTAL_STUB_CAPS)
        self._allow_experimental_writes = bool(allow_experimental_writes)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        cands = match_hid_candidates(
            list(context.get('hid_devices') or ()),
            vids=cls.vendor_vids,
            pids=cls.known_pids,
            usage_pages=cls.usage_pages,
            require_output_or_feature=True,
        )
        matches: List[DriverMatch] = []
        seen_vp: set[tuple[int, int]] = set()
        for dev in cands:
            vid = int(dev['vid'])
            pid = int(dev['pid'])
            if (vid, pid) in seen_vp:
                continue
            seen_vp.add((vid, pid))
            name = str(dev.get('product') or '').strip() or f'{cls.driver_name} ({vid:04X}:{pid:04X})'
            matches.append(
                DriverMatch(
                    device_id=f'{cls.driver_id}_{vid:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=name,
                    short_name=name[:24],
                    vendor=str(dev.get('manufacturer') or (cls.supported_vendors[0] if cls.supported_vendors else 'Unknown')),
                    model=name,
                    connection_type='USB HID (Experimental)',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=EXPERIMENTAL_STUB_CAPS,
                    compatibility_status=CompatibilityStatus.EXPERIMENTAL,
                    requires_admin=False,
                    vid=vid,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes=cls.protocol_summary,
                )
            )
        return matches

    def initialize(self) -> None:
        if not self._allow_experimental_writes:
            raise NotImplementedError(
                f'{self.driver_name} is marked Experimental until physically verified on this VID/PID. '
                f'{self.protocol_summary}'
            )
        super().initialize()

    def _apply_hw_state_locked(self) -> None:
        if not self._allow_experimental_writes or self.packet_encoder is None:
            raise NotImplementedError(f'{self.driver_name} hardware write requires experimental flag and verified encoder.')
        pkt = self.packet_encoder(self._state.color)
        self._transport.send_output_report(pkt)
