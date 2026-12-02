"""Driver validation utilities ensuring modular plugins satisfy the universal RgbDriver contract."""

from __future__ import annotations

import inspect
from typing import List, Type

from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverDeviceState

from .base import RgbDriver

_REQUIRED_METHODS = (
    'detect',
    'initialize',
    'get_capabilities',
    'set_color',
    'set_brightness',
    'set_lighting_state',
    'apply_effect',
    'stop_effect',
    'get_device_state',
    'shutdown',
)


def validate_driver_class(driver_cls: Type[RgbDriver]) -> List[str]:
    """Validate that a driver class implements all required universal RGB methods and metadata.

    Returns a list of validation error strings (empty list == valid).
    """
    errors: List[str] = []
    if not inspect.isclass(driver_cls) or not issubclass(driver_cls, RgbDriver):
        return ['Driver must inherit from engine.drivers.base.RgbDriver.']

    if inspect.isabstract(driver_cls):
        abstract_methods = getattr(driver_cls, '__abstractmethods__', set())
        errors.append(f'Driver has unimplemented abstract methods: {sorted(abstract_methods)}')

    for attr in ('driver_id', 'driver_name', 'driver_version'):
        val = getattr(driver_cls, attr, None)
        if not isinstance(val, str) or not val.strip() or val == 'abstract':
            errors.append(f'Driver attribute {attr!r} must be a non-empty string.')

    status = getattr(driver_cls, 'compatibility_status', None)
    if not isinstance(status, CompatibilityStatus):
        errors.append('compatibility_status must be a CompatibilityStatus enum value.')

    for method in _REQUIRED_METHODS:
        if not callable(getattr(driver_cls, method, None)):
            errors.append(f'Missing required callable method: {method}()')

    return errors


def validate_driver_instance_runtime(driver: RgbDriver) -> List[str]:
    """Validate runtime responses of a mock/initialized driver instance."""
    errors = validate_driver_class(type(driver))
    try:
        caps = driver.get_capabilities()
        if not isinstance(caps, DeviceCapabilities):
            errors.append('get_capabilities() must return DeviceCapabilities.')
    except Exception as exc:
        errors.append(f'get_capabilities() raised {type(exc).__name__}: {exc}')

    try:
        state = driver.get_device_state()
        if not isinstance(state, DriverDeviceState):
            errors.append('get_device_state() must return DriverDeviceState.')
    except Exception as exc:
        errors.append(f'get_device_state() raised {type(exc).__name__}: {exc}')
    return errors
