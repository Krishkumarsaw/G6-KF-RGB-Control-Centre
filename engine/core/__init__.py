"""Core types, configuration, colour utilities, and exceptions for the independent RGB engine."""

from .color import (
    clamp_channel,
    hex_to_rgb,
    interpolate_rgb,
    normalize_hex,
    rgb_delta,
    rgb_to_hex,
    scale_rgb,
)
from .config import DEFAULT_COLOR_HEX, EngineConfig, EngineMode
from .errors import (
    CommandRejectedError,
    EngineError,
    HardwareNotFoundError,
    PrivilegeError,
    TransportError,
    ValidationError,
)
from .types import (
    CommandRecord,
    DeviceCapabilities,
    DeviceInfo,
    EngineStateSnapshot,
    HardwareDiagnostics,
    RgbColor,
)

__all__ = [
    'CommandRecord',
    'CommandRejectedError',
    'DEFAULT_COLOR_HEX',
    'DeviceCapabilities',
    'DeviceInfo',
    'EngineConfig',
    'EngineError',
    'EngineMode',
    'EngineStateSnapshot',
    'HardwareDiagnostics',
    'HardwareNotFoundError',
    'PrivilegeError',
    'RgbColor',
    'TransportError',
    'ValidationError',
    'clamp_channel',
    'hex_to_rgb',
    'interpolate_rgb',
    'normalize_hex',
    'rgb_delta',
    'rgb_to_hex',
    'scale_rgb',
]
