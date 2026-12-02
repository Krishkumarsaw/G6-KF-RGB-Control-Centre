"""Engine configuration constants and defaults."""

from dataclasses import dataclass
from enum import Enum

DEFAULT_COLOR_HEX = '#815CFF'


class EngineMode(str, Enum):
    """Active hardware backend identifier (Universal Independent Engine)."""

    INDEPENDENT = 'independent'

    @classmethod
    def coerce(cls, value: str | None) -> 'EngineMode':
        """Always coerce cleanly to the single active independent universal engine."""
        return cls.INDEPENDENT


@dataclass(frozen=True)
class EngineConfig:
    """Runtime timing, safety, and coalescing parameters for the universal RGB engine."""

    engine_mode: EngineMode = EngineMode.INDEPENDENT
    hardware_frame_interval: float = 0.25
    preview_frame_interval: float = 0.033
    software_transition_seconds: float = 0.75
    min_rgb_delta: int = 2
    flash_limit_hz: int = 2
    use_hardware_brightness: bool = True
    max_consecutive_errors: int = 4
    reinit_master_on_power_on: bool = True
    default_color_hex: str = DEFAULT_COLOR_HEX
