"""Windows 11 Dynamic Lighting (LampArray / HID UsagePage 0x0059) driver."""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from engine.core.color import scale_rgb
from engine.core.errors import HardwareNotFoundError
from engine.core.types import (
    CompatibilityStatus,
    DeviceCapabilities,
    DriverDeviceState,
    DriverMatch,
    RgbColor,
)
from engine.drivers.base import RgbDriver
from engine.hardware.winrt_lamparray import HID_USAGE_LAMPARRAY, HID_USAGE_PAGE_LIGHTING, MockLampArrayTransport


class WindowsLampArrayDriver(RgbDriver):
    """Universal driver for Windows 11 Dynamic Lighting (LampArray / HID 0x0059) devices."""

    driver_id = 'windows_lamparray'
    driver_name = 'Windows Dynamic Lighting (LampArray)'
    driver_version = '1.0.0'
    supported_vendors = ('MICROSOFT', 'WINDOWS_NATIVE')
    priority = 40
    requires_admin = False
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(
        self,
        match: Optional[DriverMatch] = None,
        *,
        transport: Optional[MockLampArrayTransport] = None,
    ) -> None:
        self.match = match
        self._transport = transport
        self._lock = threading.RLock()
        default_caps = DeviceCapabilities(
            rgb_support=True,
            single_zone_rgb=False,
            multi_zone_rgb=True,
            per_key_rgb=True,
            zone_count=1,
            zone_names=('All',),
            key_count=104,
            brightness_adjustment=True,
            hardware_brightness=True,
            software_effects=True,
            native_clevo_effects=False,
            animation_support=True,
            effect_speed_control=True,
            custom_color_support=True,
            hardware_power_toggle=True,
            device_state_readback=False,
        )
        self._capabilities = match.capabilities if match else default_caps
        self._state = DriverDeviceState(readback_supported=False)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        matches: List[DriverMatch] = []
        hid_devices = list(context.get('hid_devices') or ())
        for dev in hid_devices:
            up = int(dev.get('usage_page', 0))
            u = int(dev.get('usage', 0))
            if up != HID_USAGE_PAGE_LIGHTING or u != HID_USAGE_LAMPARRAY:
                continue
            vid = int(dev.get('vid', 0))
            pid = int(dev.get('pid', 0))
            name = str(dev.get('product') or '').strip() or f'LampArray RGB Device ({vid:04X}:{pid:04X})'
            matches.append(
                DriverMatch(
                    device_id=f'lamparray_{vid:04x}_{pid:04x}',
                    driver_id=cls.driver_id,
                    name=name,
                    short_name=name[:24],
                    vendor=str(dev.get('manufacturer') or 'LampArray'),
                    model=name,
                    connection_type='Windows LampArray HID (0x0059)',
                    instance_id=str(dev.get('path') or ''),
                    capabilities=DeviceCapabilities(
                        rgb_support=True,
                        single_zone_rgb=False,
                        multi_zone_rgb=True,
                        per_key_rgb=True,
                        key_count=104,
                        brightness_adjustment=True,
                        hardware_brightness=True,
                        software_effects=True,
                        native_clevo_effects=False,
                        hardware_power_toggle=True,
                    ),
                    compatibility_status=CompatibilityStatus.PROTOCOL_SUPPORTED,
                    requires_admin=False,
                    vid=vid,
                    pid=pid,
                    hid_path=dev.get('path'),
                    notes='Standardized HID UsagePage 0x0059 / Win11 Dynamic Lighting interface.',
                )
            )
        return matches

    def initialize(self) -> None:
        with self._lock:
            if self._transport is None:
                raise HardwareNotFoundError(
                    'WinRT native LampArray transport requires an attached WinRT LampArray session or MockLampArrayTransport.'
                )
            if not self._transport.is_open():
                self._transport.open()
            self._state.initialized = True
            self._state.last_command = 'initialize(lamparray)'
            self._state.last_error = ''

    def get_capabilities(self) -> DeviceCapabilities:
        return self._capabilities

    def set_color(
        self,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
    ) -> None:
        with self._lock:
            if not self._state.initialized:
                self.initialize()
            assert self._transport is not None
            if per_key:
                # Map named keys or numeric string indices into LampArray indices safely
                indexed: Dict[int, tuple[int, int, int]] = {}
                for k_name, c in per_key.items():
                    scaled = scale_rgb(c, self._state.brightness_pct)
                    try:
                        idx = int(k_name)
                    except ValueError:
                        idx = abs(hash(k_name)) % self._transport.lamp_count
                    if 0 <= idx < self._transport.lamp_count:
                        indexed[idx] = scaled.as_tuple
                self._transport.set_colors_for_indices(indexed)
            else:
                scaled = scale_rgb(rgb, self._state.brightness_pct)
                self._transport.set_color(*scaled.as_tuple)
            self._state.color = rgb
            self._state.power_on = True
            self._state.last_command = f'lamparray_set_color({rgb.hex_hash})'

    def set_brightness(self, percent: int) -> None:
        pct = max(0, min(100, int(round(percent))))
        with self._lock:
            if not self._state.initialized:
                self.initialize()
            assert self._transport is not None
            self._state.brightness_pct = pct
            self._transport.set_brightness(pct / 100.0)
            self._state.last_command = f'lamparray_brightness({pct}%)'

    def set_lighting_state(self, on: bool) -> None:
        want = bool(on)
        with self._lock:
            if not self._state.initialized:
                self.initialize()
            assert self._transport is not None
            self._state.power_on = want
            self._transport.set_is_enabled(want)
            self._state.last_command = 'lamparray_on' if want else 'lamparray_off'

    def get_device_state(self) -> DriverDeviceState:
        with self._lock:
            return DriverDeviceState(
                initialized=self._state.initialized,
                power_on=self._state.power_on,
                color=self._state.color,
                zone_colors=dict(self._state.zone_colors),
                brightness_pct=self._state.brightness_pct,
                active_effect_id=self._state.active_effect_id,
                last_command=self._state.last_command,
                last_error=self._state.last_error,
                readback_supported=False,
            )

    def shutdown(self) -> None:
        with self._lock:
            if self._transport is not None:
                self._transport.close()
            self._state.initialized = False
