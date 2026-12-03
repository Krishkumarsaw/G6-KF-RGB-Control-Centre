"""Regression tests for the defects reported in the code review.

Each test pins one fixed bug so it cannot silently come back:

1. ``normalize_hex(..., allow_none=True)`` used to ignore the flag.
2. ``unique_copy_name`` could produce a name the validator rejects (>40 chars).
3. ``DeviceManager.import_states`` wiped saved state before validating a payload.
4. A software power-off left the EC master-disabled while the driver still
   reported the light as on, so a later colour write did nothing.
"""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from engine.core.color import normalize_hex
from engine.core.errors import ValidationError
from engine.core.types import RgbColor
from engine.drivers.clevo import ClevoAcpiWmiDriver
from engine.hardware.mock_transport import MockHardwareTransport
from engine.protocols.clevo_ec import CMD_KB_LED, CMD_MASTER_ENABLE, CMD_POWER_ON
from src.device_manager import DeviceManager
from src.preset_model import MAX_NAME_LENGTH, unique_copy_name, validate_name


class TestNormalizeHexAllowNone(unittest.TestCase):
    def test_blank_values_return_none_when_allowed(self):
        self.assertIsNone(normalize_hex(None, allow_none=True))
        self.assertIsNone(normalize_hex('', allow_none=True))
        self.assertIsNone(normalize_hex('   ', allow_none=True))

    def test_blank_values_still_raise_by_default(self):
        with self.assertRaises(ValidationError):
            normalize_hex(None)
        with self.assertRaises(ValidationError):
            normalize_hex('')

    def test_valid_values_are_still_normalized(self):
        self.assertEqual(normalize_hex('815cff', allow_none=True), '#815CFF')
        self.assertEqual(normalize_hex('#815CFF'), '#815CFF')


class TestUniqueCopyNameLength(unittest.TestCase):
    def test_repeated_copies_always_pass_validation(self):
        base = 'A' * MAX_NAME_LENGTH
        existing = [base]
        for _ in range(25):
            name = unique_copy_name(base, existing)
            self.assertLessEqual(len(name), MAX_NAME_LENGTH, name)
            # validate_name raises on a duplicate or an over-long name.
            self.assertEqual(validate_name(name, existing), name)
            existing.append(name)

    def test_short_names_keep_readable_suffix(self):
        self.assertEqual(unique_copy_name('Sunset', []), 'Sunset copy')
        self.assertEqual(unique_copy_name('Sunset', ['Sunset copy']), 'Sunset copy 2')


class TestImportStatesSafety(unittest.TestCase):
    def test_malformed_payload_does_not_wipe_saved_state(self):
        dm = DeviceManager()
        dm.save_state('dev-a', {'color': '#FF0000', 'brightness': 40})

        dm.import_states({'dev-b': 'not-a-state-dict'})
        dm.import_states(['not', 'a', 'dict'])

        saved = dm.load_state('dev-a')
        self.assertIsNotNone(saved, 'import_states wiped valid state for a bad payload')
        self.assertEqual(saved['brightness'], 40)

    def test_invalid_values_are_sanitized_instead_of_raising(self):
        dm = DeviceManager()
        dm.import_states({'dev-b': {'color': 'zzz', 'brightness': 'abc'}})

        state = dm.load_state('dev-b')
        self.assertIsNotNone(state)
        self.assertRegex(state['color'], r'^[0-9A-F]{6}$')
        self.assertIsInstance(state['brightness'], int)
        self.assertGreaterEqual(state['brightness'], 0)
        self.assertLessEqual(state['brightness'], 100)


class TestClevoPowerRearm(unittest.TestCase):
    def test_set_color_after_power_off_rearms_the_hardware(self):
        mt = MockHardwareTransport()
        drv = ClevoAcpiWmiDriver(transport=mt, use_hardware_brightness=True)
        drv.initialize()
        drv.set_color(RgbColor(10, 20, 30))

        drv.set_lighting_state(False)
        self.assertFalse(mt.power_on)
        self.assertFalse(mt.master_enabled)

        mark = len(mt.command_log)
        drv.set_color(RgbColor(200, 100, 50))
        payloads = [p for (_t, m, p) in mt.command_log[mark:] if m == CMD_KB_LED]

        self.assertIn(CMD_POWER_ON, payloads, 'colour write after power-off did not re-arm power')
        self.assertIn(CMD_MASTER_ENABLE, payloads, 'colour write after power-off did not re-enable the master switch')
        self.assertTrue(mt.power_on)
        self.assertTrue(mt.master_enabled)
        self.assertEqual(mt.current_rgb, RgbColor(200, 100, 50))
        self.assertTrue(drv.get_device_state().power_on)

    def test_set_brightness_after_power_off_rearms_the_hardware(self):
        mt = MockHardwareTransport()
        drv = ClevoAcpiWmiDriver(transport=mt, use_hardware_brightness=True)
        drv.initialize()
        drv.set_lighting_state(False)

        mark = len(mt.command_log)
        drv.set_brightness(55)
        payloads = [p for (_t, m, p) in mt.command_log[mark:] if m == CMD_KB_LED]

        self.assertIn(CMD_MASTER_ENABLE, payloads)
        self.assertTrue(mt.master_enabled)
        self.assertTrue(drv.get_device_state().power_on)


if __name__ == '__main__':
    unittest.main()
