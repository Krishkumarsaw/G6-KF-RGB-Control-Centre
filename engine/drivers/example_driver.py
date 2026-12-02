"""Reference template for adding a new universal RGB hardware driver plugin."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from engine.core.types import (
    CompatibilityStatus,
    DeviceCapabilities,
    DriverDeviceState,
    DriverMatch,
    RgbColor,
)
from engine.drivers.base import RgbDriver


class ExampleVendorDriver(RgbDriver):
    """Minimal reference driver implementing every required RgbDriver contract method.

    Notice detect() returns [] by default so registering ExampleVendorDriver in tests
    never produces false positives on real machines.
    """

    driver_id = 'example_reference'
    driver_name = 'Example Reference RGB Driver Template'
    driver_version = '1.0.0'
    supported_vendors = ('EXAMPLE',)
    priority = 999
    requires_admin = False
    compatibility_status = CompatibilityStatus.EXPERIMENTAL

    def __init__(self, match: Optional[DriverMatch] = None) -> None:
        self.match = match
        self._caps = DeviceCapabilities(
            rgb_support=True,
            single_zone_rgb=True,
            brightness_adjustment=True,
            hardware_brightness=False,
            software_effects=True,
            native_clevo_effects=False,
        )
        self._state = DriverDeviceState(readback_supported=False)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        if not context.get('enable_example_driver'):
            return []
        return [
            DriverMatch(
                device_id='example_virtual_kb',
                driver_id=cls.driver_id,
                name='Example Virtual Keyboard',
                short_name='Example KB',
                vendor='EXAMPLE',
                model='Virtual RGB v1',
                connection_type='Simulated Reference Bus',
                instance_id=r'VIRTUAL\EXAMPLE\0',
                capabilities=DeviceCapabilities(native_clevo_effects=False),
                compatibility_status=CompatibilityStatus.EXPERIMENTAL,
            )
        ]

    def initialize(self) -> None:
        self._state.initialized = True
        self._state.last_command = 'initialize'

    def get_capabilities(self) -> DeviceCapabilities:
        return self._caps

    def set_color(
        self,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
    ) -> None:
        if not self._state.initialized:
            self.initialize()
        self._state.color = rgb
        self._state.power_on = True
        self._state.last_command = f'set_color({rgb.hex_hash})'

    def set_brightness(self, percent: int) -> None:
        self._state.brightness_pct = max(0, min(100, int(percent)))
        self._state.last_command = f'set_brightness({self._state.brightness_pct}%)'

    def set_lighting_state(self, on: bool) -> None:
        self._state.power_on = bool(on)
        self._state.last_command = 'power_on' if on else 'power_off'

    def get_device_state(self) -> DriverDeviceState:
        return self._state

    def shutdown(self) -> None:
        self._state.initialized = False
