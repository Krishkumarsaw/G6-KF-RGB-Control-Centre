"""Shared USB HID base driver handling lifecycle, locking, state, and zone caching."""

from __future__ import annotations

import threading
from typing import Any, Dict, List, Optional

from engine.core.errors import HardwareNotFoundError
from engine.core.types import DeviceCapabilities, DriverDeviceState, DriverMatch, RgbColor
from engine.drivers.base import RgbDriver
from engine.hardware.hid_win32 import MockHidTransport, Win32HidTransport


class BaseHidRgbDriver(RgbDriver):
    """Reusable base class for USB HID RGB drivers without duplicating boilerplate."""

    requires_admin = False

    def __init__(
        self,
        match: Optional[DriverMatch] = None,
        *,
        transport: Optional[Win32HidTransport | MockHidTransport] = None,
        default_capabilities: Optional[DeviceCapabilities] = None,
    ) -> None:
        self.match = match
        path = (match.hid_path or match.instance_id) if match else ''
        self._transport = transport if transport is not None else (
            Win32HidTransport(path) if path else MockHidTransport()
        )
        self._capabilities = (
            match.capabilities
            if match is not None
            else (default_capabilities or DeviceCapabilities(native_clevo_effects=False))
        )
        self._lock = threading.RLock()
        self._state = DriverDeviceState(readback_supported=False)
        for z in self._capabilities.zone_names:
            self._state.zone_colors[z] = RgbColor(129, 92, 255)
        self._commands_sent = 0
        self._commands_failed = 0

    def _ensure_open_locked(self) -> None:
        if not self._transport.is_open():
            if self.match and not (self.match.hid_path or self.match.instance_id) and not isinstance(self._transport, MockHidTransport):
                raise HardwareNotFoundError(f'{self.driver_name}: missing HID device path.')
            self._transport.open()

    def initialize(self) -> None:
        with self._lock:
            self._ensure_open_locked()
            self._state.initialized = True
            self._state.last_command = f'initialize({self.driver_id})'
            self._state.last_error = ''

    def get_capabilities(self) -> DeviceCapabilities:
        with self._lock:
            return self._capabilities

    def _apply_hw_state_locked(self) -> None:
        """Subclasses override to encode and transmit current self._state via self._transport."""
        raise NotImplementedError

    def set_color(
        self,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
    ) -> None:
        with self._lock:
            if not self._state.initialized or not self._transport.is_open():
                self.initialize()
            try:
                if zone and zone in self._capabilities.zone_names:
                    self._state.zone_colors[zone] = rgb
                else:
                    for z in self._capabilities.zone_names:
                        self._state.zone_colors[z] = rgb
                self._state.color = rgb
                self._state.power_on = True
                self._apply_hw_state_locked()
                self._commands_sent += 1
                self._state.last_command = f'set_color({rgb.hex_hash})'
                self._state.last_error = ''
            except Exception as exc:
                self._commands_failed += 1
                self._state.last_error = f'{type(exc).__name__}: {exc}'
                raise

    def set_zone_colors(self, zone_colors: Dict[str, RgbColor]) -> None:
        if not zone_colors:
            return
        with self._lock:
            if not self._state.initialized or not self._transport.is_open():
                self.initialize()
            try:
                last_rgb = self._state.color
                for zname, c in zone_colors.items():
                    if zname in self._capabilities.zone_names:
                        self._state.zone_colors[zname] = c
                    last_rgb = c
                self._state.color = last_rgb
                self._state.power_on = True
                self._apply_hw_state_locked()
                self._commands_sent += 1
                self._state.last_command = f'set_zone_colors({len(zone_colors)} zones)'
                self._state.last_error = ''
            except Exception as exc:
                self._commands_failed += 1
                self._state.last_error = f'{type(exc).__name__}: {exc}'
                raise

    def set_brightness(self, percent: int) -> None:
        pct = max(0, min(100, int(round(percent))))
        with self._lock:
            if not self._state.initialized or not self._transport.is_open():
                self.initialize()
            try:
                self._state.brightness_pct = pct
                self._apply_hw_state_locked()
                self._commands_sent += 1
                self._state.last_command = f'set_brightness({pct}%)'
                self._state.last_error = ''
            except Exception as exc:
                self._commands_failed += 1
                self._state.last_error = f'{type(exc).__name__}: {exc}'
                raise

    def set_lighting_state(self, on: bool) -> None:
        want_on = bool(on)
        with self._lock:
            if not self._state.initialized or not self._transport.is_open():
                self.initialize()
            try:
                self._state.power_on = want_on
                self._apply_hw_state_locked()
                self._commands_sent += 1
                self._state.last_command = 'power_on' if want_on else 'power_off'
                self._state.last_error = ''
            except Exception as exc:
                self._commands_failed += 1
                self._state.last_error = f'{type(exc).__name__}: {exc}'
                raise

    def apply_effect(self, effect_id: str, params: Dict[str, Any]) -> bool:
        with self._lock:
            self._state.active_effect_id = effect_id
        return False

    def stop_effect(self) -> None:
        with self._lock:
            self._state.active_effect_id = None

    def get_device_state(self) -> DriverDeviceState:
        with self._lock:
            return DriverDeviceState(
                initialized=self._state.initialized,
                power_on=self._state.power_on,
                color=self._state.color,
                zone_colors=dict(self._state.zone_colors),
                brightness_pct=self._state.brightness_pct,
                active_effect_id=self._state.active_effect_id,
                last_command=self._state.last_command,
                last_error=self._state.last_error,
                readback_supported=self._state.readback_supported,
            )

    def shutdown(self) -> None:
        with self._lock:
            try:
                self._transport.close()
            finally:
                self._state.initialized = False

    def get_diagnostics(self) -> Dict[str, Any]:
        with self._lock:
            base = super().get_diagnostics()
            base.update({
                'commands_sent': self._commands_sent,
                'commands_failed': self._commands_failed,
                'hid_path': getattr(self._transport, 'device_path', ''),
            })
            return base
