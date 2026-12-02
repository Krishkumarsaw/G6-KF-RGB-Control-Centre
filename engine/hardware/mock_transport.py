"""Deterministic in-memory mock hardware transport for simulation and unit testing."""

import threading
import time
from typing import Callable, List, Optional, Tuple

from engine.core.errors import HardwareNotFoundError, PrivilegeError, TransportError
from engine.core.types import RgbColor
from engine.protocols.clevo_ec import (
    CMD_BIOS_FEATURES_1,
    CMD_EXT_FEATURES,
    CMD_GET_SPECS,
    CMD_KB_LED,
    CMD_MASTER_DISABLE,
    CMD_MASTER_ENABLE,
    CMD_POWER_OFF,
    CMD_POWER_ON,
    KB_BACKLIGHT_TYPE_1ZONE_RGB,
    ZONE_BRIGHTNESS,
    ZONE_MAIN,
    decode_rgb_brg,
    validate_safe_led_payload,
)

from .transport import HardwareTransport


class MockHardwareTransport(HardwareTransport):
    """Simulated G6 KF hardware transport for unit tests (never presented as real hardware)."""

    name = 'mock_g6kf'

    def __init__(
        self,
        *,
        available: bool = True,
        require_admin: bool = False,
        is_admin: bool = True,
        keyboard_type_code: int = KB_BACKLIGHT_TYPE_1ZONE_RGB,
        bios_features_1: int = 0x00000000,
        fault_injector: Optional[Callable[[int, int], None]] = None,
    ) -> None:
        self.available = available
        self.require_admin = require_admin
        self.is_admin = is_admin
        self.keyboard_type_code = keyboard_type_code
        self.bios_features_1 = bios_features_1
        self.fault_injector = fault_injector

        self._lock = threading.Lock()
        self._opened = False
        self.master_enabled = False
        self.power_on = True
        self.current_rgb = RgbColor(0, 0, 200)  # Firmware default blue
        self.current_brightness_byte = 255
        self.command_log: List[Tuple[float, int, int]] = []
        self.open_count = 0
        self.close_count = 0

    def is_available(self) -> bool:
        return self.available

    def is_open(self) -> bool:
        with self._lock:
            return self._opened

    def open(self) -> None:
        with self._lock:
            if not self.available:
                raise HardwareNotFoundError('Simulated hardware unavailable.')
            if self.require_admin and not self.is_admin:
                raise PrivilegeError('Simulated missing administrator privilege.')
            self._opened = True
            self.open_count += 1

    def close(self) -> None:
        with self._lock:
            if self._opened:
                self.close_count += 1
            self._opened = False

    def execute_u32(self, method_id: int, arg: int) -> int:
        if self.fault_injector is not None:
            self.fault_injector(method_id, arg)
        with self._lock:
            if not self._opened:
                raise TransportError('Mock transport is not open.')
            u32 = int(arg) & 0xFFFFFFFF
            self.command_log.append((time.monotonic(), method_id, u32))

            if method_id == CMD_BIOS_FEATURES_1:
                return self.bios_features_1
            if method_id == CMD_EXT_FEATURES:
                return 0
            if method_id == CMD_KB_LED:
                safe = validate_safe_led_payload(u32)
                if safe == CMD_MASTER_ENABLE:
                    self.master_enabled = True
                elif safe == CMD_MASTER_DISABLE:
                    self.master_enabled = False
                elif safe == CMD_POWER_ON:
                    self.power_on = True
                elif safe == CMD_POWER_OFF:
                    self.power_on = False
                elif ((safe >> 24) & 0xFF) == ZONE_MAIN:
                    if self.master_enabled:
                        self.current_rgb = decode_rgb_brg(safe)
                elif ((safe >> 24) & 0xFF) == ZONE_BRIGHTNESS:
                    if self.master_enabled:
                        self.current_brightness_byte = safe & 0xFF
                return 0x67
            raise TransportError(f'Unsupported mock method 0x{method_id:02X}')

    def query_buffer(self, method_id: int, arg: int = 0) -> bytes:
        if self.fault_injector is not None:
            self.fault_injector(method_id, arg)
        with self._lock:
            if not self._opened:
                raise TransportError('Mock transport is not open.')
            self.command_log.append((time.monotonic(), method_id, arg))
            if method_id != CMD_GET_SPECS:
                raise TransportError(f'Unsupported mock buffer query 0x{method_id:02X}')
            buf = bytearray(256)
            buf[0x0F] = self.keyboard_type_code & 0xFF
            return bytes(buf)

    def last_instance_name(self) -> Optional[str]:
        return r'MOCK\ACPI\PNP0C14\0_0' if self._opened else None
