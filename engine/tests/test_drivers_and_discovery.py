"""Unit tests for modular RgbDriver contract validation and multi-bus discovery."""

from __future__ import annotations

from pathlib import Path
import sys
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from engine.core.types import CompatibilityStatus, RgbColor
from engine.discovery import DiscoveryPipeline
from engine.drivers import (
    ALL_BUILTIN_DRIVERS,
    AsusAuraHidDriver,
    ClevoAcpiWmiDriver,
    DriverRegistry,
    GenericQmkViaDriver,
    LenovoLegionHidDriver,
    RazerChromaHidDriver,
    RgbDriver,
    WindowsLampArrayDriver,
    create_default_registry,
    validate_driver_class,
    validate_driver_instance_runtime,
)
from engine.drivers.example_driver import ExampleVendorDriver
from engine.hardware.hid_win32 import MockHidTransport
from engine.hardware.mock_transport import MockHardwareTransport
from engine.hardware.winrt_lamparray import MockLampArrayTransport


class _BrokenCrashDriver(RgbDriver):
    driver_id = 'broken_test'
    driver_name = 'Broken Driver'
    driver_version = '0.0.1'
    compatibility_status = CompatibilityStatus.EXPERIMENTAL

    @classmethod
    def detect(cls, context):
        raise RuntimeError('Simulated buggy detect() crash')

    def initialize(self): pass
    def get_capabilities(self): pass
    def set_color(self, rgb, *, zone=None, per_key=None): pass
    def set_brightness(self, percent): pass
    def set_lighting_state(self, on): pass
    def get_device_state(self): pass
    def shutdown(self): pass


class TestDriversAndDiscovery(unittest.TestCase):
    def test_all_builtin_drivers_pass_validation(self):
        for cls in list(ALL_BUILTIN_DRIVERS) + [ExampleVendorDriver]:
            errors = validate_driver_class(cls)
            self.assertEqual(errors, [], f'{cls.__name__} failed contract validation: {errors}')

        class Incomplete(RgbDriver):
            driver_id = 'bad'

        self.assertTrue(len(validate_driver_class(Incomplete)) >= 1)

        ex = ExampleVendorDriver()
        ex.initialize()
        self.assertEqual(validate_driver_instance_runtime(ex), [])

    def test_discovery_rejects_standard_hid_and_touchpad_false_positives(self):
        """Ensure standard USB keyboard (1A2C:4224) and I2C touchpad (2808:0102) never match RGB drivers."""
        pipe = DiscoveryPipeline(create_default_registry())
        res = pipe.discover(context_overrides={
            'is_admin_fn': lambda: False,
            'transport_available_fn': lambda: True,
            'smbios_override': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF', 'bios_version': 'FD12'},
            'pci_override': ['A5531558'],
            'acpi_override': {'pnp0c14': True, 'clv0001': True},
            'keyboards_override': (
                [{'name': 'Standard PS/2 Keyboard', 'instance_id': '*PNP0303'}],
                [{'name': 'HID Keyboard Device', 'instance_id': 'HID_DEVICE_SYSTEM_KEYBOARD'}],
            ),
            'hid_override': [
                {'vid': 0x1A2C, 'pid': 0x4224, 'usage_page': 0x0001, 'usage': 0x0006, 'output_len': 2, 'feature_len': 0, 'path': 'mock_semico', 'product': 'USB Keyboard'},
                {'vid': 0x2808, 'pid': 0x0102, 'usage_page': 0xFF00, 'usage': 0x0001, 'output_len': 64, 'feature_len': 0, 'path': 'mock_touchpad', 'product': 'HIDI2C Device'},
            ],
        })
        ids = [d.device_id for d in res['devices']]
        self.assertEqual(ids, ['clevo_internal_kb'])
        self.assertEqual(res['driver_errors'], [])
        self.assertEqual(len(res['unsupported']), 1)
        self.assertIn('1A2C:4224', res['unsupported'][0]['name'])
        self.assertIn('no RGB interface', res['unsupported'][0]['reason'])

    def test_fault_isolation_on_buggy_driver(self):
        reg = create_default_registry()
        reg.register(_BrokenCrashDriver)
        pipe = DiscoveryPipeline(reg)
        res = pipe.discover(context_overrides={
            'smbios_override': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF'},
            'pci_override': ['A5531558'],
            'acpi_override': {'pnp0c14': True, 'clv0001': True},
            'transport_available_fn': lambda: True,
            'hid_override': [],
            'keyboards_override': ([], []),
        })
        self.assertEqual([d.device_id for d in res['devices']], ['clevo_internal_kb'])
        self.assertEqual(len(res['driver_errors']), 1)
        self.assertEqual(res['driver_errors'][0][0], 'broken_test')

    def test_protocol_supported_hid_and_lamparray_drivers(self):
        pipe = DiscoveryPipeline(create_default_registry())
        res = pipe.discover(context_overrides={
            'smbios_override': {'manufacturer': 'GENERIC', 'product': 'DESKTOP'},
            'pci_override': [],
            'acpi_override': {'pnp0c14': False, 'clv0001': False},
            'transport_available_fn': lambda: False,
            'keyboards_override': ([], []),
            'hid_override': [
                {'vid': 0x3434, 'pid': 0x0311, 'usage_page': 0xFF60, 'usage': 0x0061, 'output_len': 32, 'feature_len': 0, 'path': 'mock_qmk', 'product': 'Keychron Q1 Pro'},
                {'vid': 0x0B05, 'pid': 0x19B6, 'usage_page': 0xFF31, 'usage': 0x0080, 'output_len': 0, 'feature_len': 17, 'path': 'mock_asus', 'product': 'ROG Keyboard'},
                {'vid': 0x048D, 'pid': 0xC965, 'usage_page': 0xFF89, 'usage': 0x0010, 'output_len': 0, 'feature_len': 33, 'path': 'mock_legion', 'product': 'Legion KB'},
                {'vid': 0x1532, 'pid': 0x024C, 'usage_page': 0xFF00, 'usage': 0x0002, 'output_len': 0, 'feature_len': 90, 'path': 'mock_razer', 'product': 'Razer Huntsman'},
                {'vid': 0x045E, 'pid': 0x9999, 'usage_page': 0x0059, 'usage': 0x0001, 'output_len': 64, 'feature_len': 64, 'path': 'mock_lamp', 'product': 'Win11 LampArray KB'},
            ],
        })
        found_drivers = {m.driver_id for m in res['matches']}
        self.assertEqual(
            found_drivers,
            {'generic_qmk_hid', 'asus_aura_hid', 'lenovo_legion_4zone', 'razer_chroma_hid', 'windows_lamparray'},
        )

        # Exercise MockHidTransport / MockLampArrayTransport against each driver
        qmk_t = MockHidTransport('mock_qmk')
        qmk = GenericQmkViaDriver(transport=qmk_t)
        qmk.set_color(RgbColor(255, 0, 128))
        self.assertEqual(len(qmk_t.output_reports), 3)

        asus_t = MockHidTransport('mock_asus')
        asus = AsusAuraHidDriver(transport=asus_t)
        asus.set_color(RgbColor(10, 20, 30))
        self.assertEqual(len(asus_t.feature_reports), 3)

        legion_t = MockHidTransport('mock_legion')
        legion = LenovoLegionHidDriver(transport=legion_t)
        legion.set_zone_colors({'Zone1': RgbColor(255, 0, 0), 'Zone4': RgbColor(0, 0, 255)})
        self.assertEqual(len(legion_t.feature_reports), 1)

        razer_t = MockHidTransport('mock_razer')
        razer = RazerChromaHidDriver(transport=razer_t)
        razer.set_color(RgbColor(0, 255, 100))
        self.assertEqual(len(razer_t.feature_reports[0]), 90)

        lamp_t = MockLampArrayTransport(lamp_count=104)
        lamp = WindowsLampArrayDriver(transport=lamp_t)
        lamp.initialize()
        lamp.set_color(RgbColor(1, 2, 3), per_key={'0': RgbColor(255, 0, 0), '10': RgbColor(0, 255, 0)})
        self.assertEqual(lamp_t.lamp_colors[0], (255, 0, 0))
        self.assertEqual(lamp_t.lamp_colors[10], (0, 255, 0))

    def test_experimental_drivers_refuse_unverified_writes(self):
        pipe = DiscoveryPipeline(create_default_registry())
        res = pipe.discover(context_overrides={
            'smbios_override': {'manufacturer': 'HP', 'product': 'OMEN 16'},
            'pci_override': [],
            'acpi_override': {'hpq6007': True},
            'transport_available_fn': lambda: False,
            'keyboards_override': ([], []),
            'hid_override': [
                {'vid': 0x1044, 'pid': 0x7A30, 'usage_page': 0xFF00, 'usage': 1, 'output_len': 64, 'feature_len': 64, 'path': 'mock_aorus', 'product': 'AORUS K9'},
                {'vid': 0x1B1C, 'pid': 0x1B4F, 'usage_page': 0xFFC0, 'usage': 1, 'output_len': 64, 'feature_len': 64, 'path': 'mock_corsair', 'product': 'Corsair K70'},
            ],
        })
        reg = create_default_registry()
        for m in res['matches']:
            self.assertEqual(m.compatibility_status, CompatibilityStatus.EXPERIMENTAL)
            drv = reg.instantiate(m)
            with self.assertRaises(NotImplementedError):
                drv.initialize()


if __name__ == '__main__':
    unittest.main()
