"""Gigabyte / AORUS RGB driver package.

Notes:
- Gigabyte G5/G6/G7 Clevo-ODM laptops (including G6 KF) are driven via ClevoAcpiWmiDriver
  using verified ACPI-WMI (WMBB/SCMD 0x67).
- Native Gigabyte AORUS Fusion USB HID keyboards (VID 0x1044 / 0x0414) require vendor-specific
  HID packets that are currently unverified on physical hardware and marked Experimental.
"""

from __future__ import annotations

from typing import Any, Dict, List

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverDeviceState, DriverMatch, RgbColor
from engine.drivers.base import RgbDriver


class GigabyteAorusHidDriver(RgbDriver):
    """Discovery/stub driver for native Gigabyte AORUS USB HID keyboards (Experimental)."""

    driver_id = 'gigabyte_aorus_hid'
    driver_name = 'Gigabyte AORUS USB HID RGB Driver (Experimental)'
    driver_version = '0.1.0'
    supported_vendors = ('GIGABYTE', 'AORUS')
    priority = 60
    requires_admin = False
    compatibility_status = CompatibilityStatus.EXPERIMENTAL

    # Verified Gigabyte/Chicony USB VIDs for AORUS gaming keyboards (not yet packet-verified)
    KNOWN_VIDS = (0x1044,)

    def __init__(self, match: DriverMatch | None = None) -> None:
        self.match = match
        self._state = DriverDeviceState(readback_supported=False)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        # Only match explicit AORUS/Gigabyte USB HID vendor interfaces with feature/output reports
        matches: List[DriverMatch] = []
        for dev in context.get('hid_devices') or ():
            vid = int(dev.get('vid', 0))
            up = int(dev.get('usage_page', 0))
            if vid in cls.KNOWN_VIDS and up >= 0xFF00 and (dev.get('output_len', 0) > 0 or dev.get('feature_len', 0) > 0):
                matches.append(
                    DriverMatch(
                        device_id=f"gigabyte_hid_{vid:04x}_{int(dev.get('pid', 0)):04x}",
                        driver_id=cls.driver_id,
                        name=dev.get('product') or 'Gigabyte AORUS RGB Keyboard',
                        short_name=dev.get('product') or 'AORUS Keyboard',
                        vendor='GIGABYTE',
                        model=dev.get('product') or 'AORUS HID',
                        connection_type='USB HID (Experimental)',
                        instance_id=dev.get('path') or '',
                        capabilities=DeviceCapabilities(
                            rgb_support=False,
                            single_zone_rgb=False,
                            brightness_adjustment=False,
                            hardware_brightness=False,
                            software_effects=False,
                            native_clevo_effects=False,
                            animation_support=False,
                            effect_speed_control=False,
                            custom_color_support=False,
                            hardware_power_toggle=False,
                        ),
                        compatibility_status=CompatibilityStatus.EXPERIMENTAL,
                        vid=vid,
                        pid=int(dev.get('pid', 0)),
                        hid_path=dev.get('path'),
                        notes='Detected Gigabyte vendor HID interface; lighting packet format unverified.',
                    )
                )
        return matches

    def initialize(self) -> None:
        raise NotImplementedError('Gigabyte native AORUS USB HID protocol is not yet physically verified.')

    def get_capabilities(self) -> DeviceCapabilities:
        return self.match.capabilities if self.match else DeviceCapabilities(rgb_support=False, software_effects=False)

    def set_color(self, rgb: RgbColor, *, zone=None, per_key=None) -> None:
        raise NotImplementedError('AORUS native USB HID colour command unverified.')

    def set_brightness(self, percent: int) -> None:
        raise NotImplementedError('AORUS native USB HID brightness command unverified.')

    def set_lighting_state(self, on: bool) -> None:
        raise NotImplementedError('AORUS native USB HID power command unverified.')

    def get_device_state(self) -> DriverDeviceState:
        return self._state

    def shutdown(self) -> None:
        self._state.initialized = False


__all__ = ['GigabyteAorusHidDriver']
