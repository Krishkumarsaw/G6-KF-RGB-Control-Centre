"""HP OMEN / Victus ACPI WMI 4-zone keyboard RGB driver (Experimental)."""

from __future__ import annotations

from typing import Any, Dict, List, Optional

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverDeviceState, DriverMatch, RgbColor
from engine.drivers.base import RgbDriver
from engine.drivers.hid.experimental_hid import EXPERIMENTAL_STUB_CAPS


class HpOmenWmiDriver(RgbDriver):
    """Detects HP OMEN/Victus ACPI hosts; requires WMI BIOS GUID verification before enabling writes."""

    driver_id = 'hp_omen_wmi'
    driver_name = 'HP OMEN / Victus ACPI-WMI Driver'
    driver_version = '0.1.0'
    supported_vendors = ('HP', 'OMEN', 'VICTUS')
    priority = 74
    requires_admin = True
    compatibility_status = CompatibilityStatus.EXPERIMENTAL

    def __init__(self, match: Optional[DriverMatch] = None) -> None:
        self.match = match
        self._state = DriverDeviceState(readback_supported=False)

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        smbios = context.get('smbios') or {}
        acpi = context.get('acpi') or {}
        mfr = str(smbios.get('manufacturer') or '').upper()
        prod = str(smbios.get('product') or '').upper()
        if not (('HP' in mfr or 'HEWLETT' in mfr) and ('OMEN' in prod or 'VICTUS' in prod) and acpi.get('hpq6007')):
            return []
        return [
            DriverMatch(
                device_id='hp_omen_wmi_kb',
                driver_id=cls.driver_id,
                name=f"{smbios.get('product', 'HP OMEN')} 4-Zone Keyboard",
                short_name='HP OMEN KB',
                vendor='HP',
                model=str(smbios.get('product') or 'OMEN'),
                connection_type='Windows ACPI-WMI (Experimental)',
                instance_id=r'ACPI\HPQ6007',
                capabilities=EXPERIMENTAL_STUB_CAPS,
                compatibility_status=CompatibilityStatus.EXPERIMENTAL,
                requires_admin=True,
                notes='HP OMEN WMI 12-byte 4-zone buffer documented; requires live Windows WMI GUID handshake.',
            )
        ]

    def initialize(self) -> None:
        raise NotImplementedError('HP OMEN Windows WMI GUID dispatch is marked Experimental and disabled safely.')

    def get_capabilities(self) -> DeviceCapabilities:
        return self.match.capabilities if self.match else EXPERIMENTAL_STUB_CAPS

    def set_color(self, rgb: RgbColor, *, zone=None, per_key=None) -> None:
        raise NotImplementedError('HP OMEN color dispatch requires verified WMI transport.')

    def set_brightness(self, percent: int) -> None:
        raise NotImplementedError('HP OMEN brightness dispatch requires verified WMI transport.')

    def set_lighting_state(self, on: bool) -> None:
        raise NotImplementedError('HP OMEN power toggle requires verified WMI transport.')

    def get_device_state(self) -> DriverDeviceState:
        return self._state

    def shutdown(self) -> None:
        self._state.initialized = False


__all__ = ['HpOmenWmiDriver']
