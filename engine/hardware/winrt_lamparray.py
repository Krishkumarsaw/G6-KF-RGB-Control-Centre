"""Windows 11 Dynamic Lighting (WinRT LampArray) capability & transport support.

Safely probes Windows OS build (>= 22621 required for Windows 11 Dynamic Lighting)
and checks whether optional WinRT bindings (`winrt-Windows.Devices.Lights`) or
HID LampArray (UsagePage 0x0059) interfaces are present on this host.

Never marks Windows LampArray as `Verified` unless live LampArray hardware is
attached and tested; HID LampArray endpoints are safely exposed for detection.
"""

from __future__ import annotations

from dataclasses import dataclass
import os
import sys
from typing import Any, Dict, List, Optional

from engine.core.errors import HardwareNotFoundError, TransportError
from engine.hardware.hid_win32 import HidDeviceDescriptor

# HID Usage Page for Lighting and Illumination (USB HID Usage Tables v1.3 / Win11 Dynamic Lighting)
HID_USAGE_PAGE_LIGHTING = 0x0059
HID_USAGE_LAMPARRAY = 0x0001


@dataclass(frozen=True)
class LampArrayProbeResult:
    """Summary of Windows 11 Dynamic Lighting / HID LampArray availability."""

    windows_build: int
    os_supported: bool
    winrt_package_installed: bool
    hid_lamparray_devices: tuple[HidDeviceDescriptor, ...]


def get_windows_build_number() -> int:
    """Return current Windows build number (0 outside Windows)."""
    if os.name != 'nt':
        return 0
    try:
        return int(sys.getwindowsversion().build)
    except Exception:
        return 0


def has_winrt_lights_binding() -> bool:
    """Return True only if Python WinRT Lights namespace is importable without network/COM side effects."""
    for mod_name in (
        'winrt.windows.devices.lights',
        'winsdk.windows.devices.lights',
    ):
        try:
            __import__(mod_name)
            return True
        except ImportError:
            continue
        except Exception:
            continue
    return False


def filter_hid_lamparray_devices(hid_devices: List[HidDeviceDescriptor] | List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Filter attached HID interfaces conforming to USB HID UsagePage 0x0059 (LampArray)."""
    matches: List[Dict[str, Any]] = []
    for item in hid_devices or ():
        d = item.to_dict() if hasattr(item, 'to_dict') else dict(item)
        if int(d.get('usage_page', 0)) == HID_USAGE_PAGE_LIGHTING and int(d.get('usage', 0)) == HID_USAGE_LAMPARRAY:
            matches.append(d)
    return matches


def probe_windows_dynamic_lighting(
    hid_devices: Optional[List[HidDeviceDescriptor] | List[Dict[str, Any]]] = None,
) -> LampArrayProbeResult:
    """Inspect OS build, optional WinRT bindings, and USB HID LampArray interfaces safely."""
    build = get_windows_build_number()
    os_supported = build >= 22621  # Windows 11 22H2+ Dynamic Lighting baseline
    winrt_ok = has_winrt_lights_binding()
    raw_hid = filter_hid_lamparray_devices(list(hid_devices or ()))
    descs = tuple(
        HidDeviceDescriptor(
            path=str(d.get('path', '')),
            vid=int(d.get('vid', 0)),
            pid=int(d.get('pid', 0)),
            version=int(d.get('version', 0)),
            usage_page=int(d.get('usage_page', 0)),
            usage=int(d.get('usage', 0)),
            input_len=int(d.get('input_len', 0)),
            output_len=int(d.get('output_len', 0)),
            feature_len=int(d.get('feature_len', 0)),
            manufacturer=str(d.get('manufacturer', '')),
            product=str(d.get('product', '')),
            serial=str(d.get('serial', '')),
        )
        for d in raw_hid
    )
    return LampArrayProbeResult(
        windows_build=build,
        os_supported=os_supported,
        winrt_package_installed=winrt_ok,
        hid_lamparray_devices=descs,
    )


class MockLampArrayTransport:
    """In-memory LampArray simulation backend for unit testing multi-lamp / Dynamic Lighting."""

    def __init__(self, lamp_count: int = 104, *, supports_brightness: bool = True) -> None:
        self.lamp_count = max(1, int(lamp_count))
        self.supports_brightness = bool(supports_brightness)
        self.opened = False
        self.is_enabled = True
        self.brightness_ratio = 1.0
        self.lamp_colors: List[tuple[int, int, int]] = [(0, 0, 0)] * self.lamp_count

    def open(self) -> None:
        self.opened = True

    def close(self) -> None:
        self.opened = False

    def is_open(self) -> bool:
        return self.opened

    def set_is_enabled(self, enabled: bool) -> None:
        if not self.opened:
            raise TransportError('MockLampArrayTransport is not open.')
        self.is_enabled = bool(enabled)

    def set_brightness(self, ratio: float) -> None:
        if not self.opened:
            raise TransportError('MockLampArrayTransport is not open.')
        self.brightness_ratio = max(0.0, min(1.0, float(ratio)))

    def set_color(self, r: int, g: int, b: int) -> None:
        if not self.opened:
            raise TransportError('MockLampArrayTransport is not open.')
        self.lamp_colors = [(r, g, b)] * self.lamp_count

    def set_colors_for_indices(self, colors: Dict[int, tuple[int, int, int]]) -> None:
        if not self.opened:
            raise TransportError('MockLampArrayTransport is not open.')
        for idx, rgb in colors.items():
            if not (0 <= idx < self.lamp_count):
                raise HardwareNotFoundError(f'Lamp index {idx} out of bounds (0..{self.lamp_count - 1}).')
            self.lamp_colors[idx] = rgb
