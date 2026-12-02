"""Mock-hardware lifecycle, error recovery, and protocol tests for ClevoAcpiWmiDriver."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from engine.core.errors import HardwareNotFoundError, PrivilegeError, TransportError
from engine.core.types import RgbColor
from engine.drivers.clevo import ClevoAcpiWmiDriver
from engine.hardware.mock_transport import MockHardwareTransport
from engine.protocols.clevo_ec import (
    CMD_KB_LED,
    CMD_MASTER_DISABLE,
    CMD_MASTER_ENABLE,
    CMD_POWER_OFF,
    CMD_POWER_ON,
    KB_BACKLIGHT_TYPE_3ZONE_RGB,
    KB_BACKLIGHT_TYPE_NONE,
    encode_brightness_pct,
    encode_rgb_brg,
)


class TestClevoDriverLifecycle(unittest.TestCase):
    def test_full_g6kf_lifecycle(self):
        mt = MockHardwareTransport()
        drv = ClevoAcpiWmiDriver(transport=mt, use_hardware_brightness=True)
        drv.initialize()

        self.assertTrue(mt.is_open())
        self.assertTrue(mt.master_enabled)
        self.assertTrue(drv.get_capabilities().single_zone_rgb)

        drv.set_color(RgbColor(255, 0, 0))
        drv.set_color(RgbColor(0, 255, 0))
        drv.set_color(RgbColor(129, 92, 255))
        self.assertEqual(mt.current_rgb, RgbColor(129, 92, 255))

        drv.set_brightness(40)
        self.assertEqual(mt.current_brightness_byte, 102)

        drv.set_lighting_state(False)
        self.assertFalse(mt.power_on)
        self.assertFalse(mt.master_enabled)

        drv.set_lighting_state(True)
        self.assertTrue(mt.power_on)
        self.assertTrue(mt.master_enabled)
        self.assertEqual(mt.current_rgb, RgbColor(129, 92, 255))

        payloads = [p for (_t, m, p) in mt.command_log if m == CMD_KB_LED]
        self.assertEqual(payloads[0], CMD_MASTER_ENABLE)
        self.assertIn(encode_rgb_brg(RgbColor(255, 0, 0)), payloads)
        self.assertIn(encode_brightness_pct(40), payloads)
        self.assertIn(CMD_POWER_OFF, payloads)
        self.assertIn(CMD_MASTER_DISABLE, payloads)
        self.assertIn(CMD_POWER_ON, payloads)

        drv.shutdown()
        self.assertFalse(mt.is_open())

    def test_privilege_and_missing_hardware_errors(self):
        with self.assertRaises(PrivilegeError):
            ClevoAcpiWmiDriver(transport=MockHardwareTransport(require_admin=True, is_admin=False)).initialize()

        with self.assertRaises(HardwareNotFoundError):
            ClevoAcpiWmiDriver(transport=MockHardwareTransport(available=False)).initialize()

        with self.assertRaises(HardwareNotFoundError):
            ClevoAcpiWmiDriver(transport=MockHardwareTransport(keyboard_type_code=KB_BACKLIGHT_TYPE_NONE)).initialize()

    def test_3zone_chassis_capability_upgrade(self):
        drv = ClevoAcpiWmiDriver(transport=MockHardwareTransport(keyboard_type_code=KB_BACKLIGHT_TYPE_3ZONE_RGB))
        drv.initialize()
        caps = drv.get_capabilities()
        self.assertTrue(caps.multi_zone_rgb)
        self.assertEqual(caps.zone_count, 3)

    def test_transient_transport_error_auto_recovery(self):
        calls = {'n': 0}

        def injector(method_id, arg):
            if method_id == CMD_KB_LED and arg != CMD_MASTER_ENABLE:
                calls['n'] += 1
                if calls['n'] == 1:
                    raise TransportError('Simulated transient WMI drop')

        mt = MockHardwareTransport(fault_injector=injector)
        drv = ClevoAcpiWmiDriver(transport=mt)
        drv.initialize()
        drv.set_color(RgbColor(12, 34, 56))
        self.assertEqual(mt.open_count, 2)
        self.assertEqual(mt.current_rgb, RgbColor(12, 34, 56))
        drv.shutdown()


if __name__ == '__main__':
    unittest.main()
