"""Common hardware driver interface (RgbDriver) for the universal RGB engine."""

from __future__ import annotations

from abc import ABC, abstractmethod
from typing import Any, Dict, List, Optional

from engine.core.types import (
    CompatibilityStatus,
    DeviceCapabilities,
    DriverDeviceState,
    DriverMatch,
    RgbColor,
)


class RgbDriver(ABC):
    """Abstract contract implemented by every manufacturer / protocol RGB driver.

    Drivers own their specific hardware protocols (ACPI-WMI, USB HID, WinRT LampArray,
    etc.) while exposing a uniform capability-driven interface to the universal core.
    """

    driver_id: str = 'abstract'
    driver_name: str = 'Abstract RGB Driver'
    driver_version: str = '1.0.0'
    supported_vendors: tuple[str, ...] = ()
    priority: int = 100
    requires_admin: bool = False
    compatibility_status: CompatibilityStatus = CompatibilityStatus.EXPERIMENTAL

    @classmethod
    @abstractmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        """Probe discovery context and return matching controllable devices (read-only)."""

    @abstractmethod
    def initialize(self) -> None:
        """Open hardware interface and perform safe device initialization."""

    @abstractmethod
    def get_capabilities(self) -> DeviceCapabilities:
        """Return the real capability matrix for this device."""

    @abstractmethod
    def set_color(
        self,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
    ) -> None:
        """Apply an RGB colour to the whole keyboard, a specific zone, or key map."""

    def set_zone_colors(self, zone_colors: Dict[str, RgbColor]) -> None:
        """Batch-update multiple zones at once; defaults to sequential set_color calls."""
        for zone_name, rgb in zone_colors.items():
            self.set_color(rgb, zone=zone_name)

    @abstractmethod
    def set_brightness(self, percent: int) -> None:
        """Set lighting brightness (0..100%)."""

    @abstractmethod
    def set_lighting_state(self, on: bool) -> None:
        """Turn keyboard backlight ON or OFF cleanly."""

    def apply_effect(self, effect_id: str, params: Dict[str, Any]) -> bool:
        """Apply a hardware-native effect if supported; return False for software rendering."""
        return False

    def stop_effect(self) -> None:
        """Stop any hardware-native effect cleanly."""

    @abstractmethod
    def get_device_state(self) -> DriverDeviceState:
        """Return current known device state (and hardware readback if supported)."""

    @abstractmethod
    def shutdown(self) -> None:
        """Release hardware handles and resources safely."""

    def get_diagnostics(self) -> Dict[str, Any]:
        """Return driver-specific diagnostic fields."""
        state = self.get_device_state()
        return {
            'driver_id': self.driver_id,
            'driver_name': self.driver_name,
            'driver_version': self.driver_version,
            'compatibility_status': self.compatibility_status.value,
            'initialized': state.initialized,
            'last_command': state.last_command,
            'last_error': state.last_error,
        }
