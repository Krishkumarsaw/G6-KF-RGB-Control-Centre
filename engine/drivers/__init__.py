"""Modular RGB hardware driver package and default registry factory."""

from __future__ import annotations

from .asus import AsusAuraHidDriver
from .base import RgbDriver
from .clevo import ClevoAcpiWmiDriver
from .corsair import CorsairHidDriver
from .dell import DellAlienwareDriver
from .generic import GenericQmkViaDriver
from .gigabyte import GigabyteAorusHidDriver
from .hp import HpOmenWmiDriver
from .lenovo import LenovoLegionHidDriver
from .logitech import LogitechHidPlusPlusDriver
from .msi import MsiSteelSeriesHidDriver
from .razer import RazerChromaHidDriver
from .registry import DriverRegistry
from .steelseries import SteelSeriesHidDriver
from .validation import validate_driver_class, validate_driver_instance_runtime
from .windows_native import WindowsLampArrayDriver

ALL_BUILTIN_DRIVERS = (
    ClevoAcpiWmiDriver,
    AsusAuraHidDriver,
    LenovoLegionHidDriver,
    RazerChromaHidDriver,
    GenericQmkViaDriver,
    WindowsLampArrayDriver,
    GigabyteAorusHidDriver,
    CorsairHidDriver,
    LogitechHidPlusPlusDriver,
    SteelSeriesHidDriver,
    MsiSteelSeriesHidDriver,
    HpOmenWmiDriver,
    DellAlienwareDriver,
)


def create_default_registry() -> DriverRegistry:
    """Create and populate a DriverRegistry with all built-in manufacturer/protocol drivers."""
    reg = DriverRegistry()
    for driver_cls in ALL_BUILTIN_DRIVERS:
        reg.register(driver_cls)
    return reg


__all__ = [
    'ALL_BUILTIN_DRIVERS',
    'AsusAuraHidDriver',
    'ClevoAcpiWmiDriver',
    'CorsairHidDriver',
    'DellAlienwareDriver',
    'DriverRegistry',
    'GenericQmkViaDriver',
    'GigabyteAorusHidDriver',
    'HpOmenWmiDriver',
    'LenovoLegionHidDriver',
    'LogitechHidPlusPlusDriver',
    'MsiSteelSeriesHidDriver',
    'RazerChromaHidDriver',
    'RgbDriver',
    'SteelSeriesHidDriver',
    'WindowsLampArrayDriver',
    'create_default_registry',
    'validate_driver_class',
    'validate_driver_instance_runtime',
]
