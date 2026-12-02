"""Immutable core data models for the universal independent keyboard RGB engine."""

from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, Optional, Tuple


class CompatibilityStatus(str, Enum):
    """Strict three-tier compatibility verification status."""

    VERIFIED = 'Verified'
    PROTOCOL_SUPPORTED = 'Protocol-supported'
    EXPERIMENTAL = 'Experimental'


@dataclass(frozen=True)
class RgbColor:
    """Validated 8-bit per channel RGB colour (0-255)."""

    r: int
    g: int
    b: int

    def __post_init__(self):
        for name, val in (('r', self.r), ('g', self.g), ('b', self.b)):
            if isinstance(val, bool) or not isinstance(val, int) or not (0 <= val <= 255):
                raise ValueError(f'{name} must be an integer in 0..255, got {val!r}')

    @property
    def as_tuple(self) -> Tuple[int, int, int]:
        return (self.r, self.g, self.b)

    @property
    def hex6(self) -> str:
        return '%02X%02X%02X' % (self.r, self.g, self.b)

    @property
    def hex_hash(self) -> str:
        return '#' + self.hex6


@dataclass(frozen=True)
class DeviceCapabilities:
    """Universal capability matrix reported by every detected RGB device driver."""

    rgb_support: bool = True
    single_zone_rgb: bool = True
    multi_zone_rgb: bool = False
    per_key_rgb: bool = False
    lightbar: bool = False
    zone_count: int = 1
    zone_names: Tuple[str, ...] = ('All',)
    key_count: int = 0
    brightness_adjustment: bool = True
    hardware_brightness: bool = True
    hardware_native_effects: bool = False
    software_effects: bool = True
    native_clevo_effects: bool = True
    animation_support: bool = True
    effect_speed_control: bool = True
    custom_color_support: bool = True
    hardware_power_toggle: bool = True
    device_state_readback: bool = False
    hardware_color_readback: bool = False  # backward-compatible alias

    def describe_zones(self) -> str:
        if self.per_key_rgb:
            return f'Per-Key RGB ({self.key_count} keys)' if self.key_count else 'Per-Key RGB'
        if self.multi_zone_rgb and self.zone_count > 1:
            return f'{self.zone_count}-Zone RGB'
        if self.single_zone_rgb:
            return 'Single-Zone RGB'
        return 'Monochrome Backlight'


@dataclass
class DriverDeviceState:
    """Current known state of a driver-controlled device."""

    initialized: bool = False
    power_on: bool = True
    color: RgbColor = field(default_factory=lambda: RgbColor(129, 92, 255))
    zone_colors: Dict[str, RgbColor] = field(default_factory=dict)
    brightness_pct: int = 100
    active_effect_id: Optional[str] = None
    last_command: str = 'None'
    last_error: str = ''
    readback_supported: bool = False


@dataclass(frozen=True)
class DriverMatch:
    """Result returned by an RgbDriver.detect() probe for a discovered device."""

    device_id: str
    driver_id: str
    name: str
    short_name: str
    vendor: str
    model: str
    connection_type: str
    instance_id: str
    capabilities: DeviceCapabilities
    compatibility_status: CompatibilityStatus
    requires_admin: bool = False
    vid: Optional[int] = None
    pid: Optional[int] = None
    hid_path: Optional[str] = None
    pci_subsystem: str = ''
    bios_version: str = ''
    engine_target: str = 'keyboard'
    notes: str = ''


@dataclass
class DeviceInfo:
    """Detected host / keyboard metadata compatible with UI selector and multi-device manager."""

    device_id: str
    name: str
    short_name: str
    manufacturer: str = ''
    product: str = ''
    bios_version: str = ''
    pci_subsystem: str = ''
    transport: str = 'Windows ACPI-WMI (WMBB)'
    zones: str = 'Single-Zone RGB'
    connected: bool = True
    controllable: bool = True
    status: str = 'Ready'
    instance_id: str = ''
    engine_target: str = 'keyboard'
    driver_id: str = 'clevo_acpi_wmi'
    compatibility_status: CompatibilityStatus = CompatibilityStatus.PROTOCOL_SUPPORTED
    requires_admin: bool = True
    keyboard_type_code: int = -1
    capabilities: DeviceCapabilities = field(default_factory=DeviceCapabilities)

    def to_legacy_dict(self) -> Dict[str, object]:
        """Convert to the dictionary schema consumed by src/device_manager.py and UI."""
        return {
            'id': self.device_id,
            'name': self.name,
            'short_name': self.short_name,
            'transport': self.transport,
            'zones': self.zones,
            'connected': self.connected,
            'controllable': self.controllable,
            'status': self.status,
            'instance_id': self.instance_id,
            'engine_target': self.engine_target,
            'driver_id': self.driver_id,
            'compatibility_status': self.compatibility_status.value,
            'capabilities': self.capabilities,
        }


@dataclass(frozen=True)
class CommandRecord:
    """Structured audit entry for an executed hardware command."""

    timestamp: float
    operation: str
    method_id: int
    payload: int
    success: bool
    latency_ms: float
    detail: str = ''


@dataclass
class EngineStateSnapshot:
    """Thread-safe snapshot of the active engine lighting state."""

    engine_mode: str = 'independent'
    transport_name: str = 'none'
    initialized: bool = False
    light_on: bool = True
    color_hex: str = '#815CFF'
    brightness: int = 100
    active_effect_id: Optional[str] = None
    paused: bool = False


@dataclass
class HardwareDiagnostics:
    """Full diagnostic report exposed to Settings and automated tests."""

    engine_mode: str
    laptop_manufacturer: str
    laptop_model: str
    bios_version: str
    pci_subsystem: str
    keyboard_device: str
    keyboard_instance_id: str
    keyboard_type_desc: str
    available_interfaces: Tuple[str, ...]
    active_interface: str
    is_admin: bool
    initialized: bool
    supported_operations: Tuple[str, ...]
    unsupported_operations: Tuple[str, ...]
    last_command: str
    last_command_time: str
    last_error: str
    communication_status: str
    commands_sent: int = 0
    commands_failed: int = 0
    coalesced_frames: int = 0
    bios_features_1: Optional[int] = None
    keyboard_type_code: Optional[int] = None
    compatibility_status: str = CompatibilityStatus.PROTOCOL_SUPPORTED.value
    detected_device_count: int = 0
