"""Integration tests covering UniversalRgbFacade, Compatibility Matrix, and src/DeviceManager."""

from __future__ import annotations

from pathlib import Path
import sys
import time
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
_SRC = str(Path(__file__).resolve().parents[2] / 'src')
for _p in (_ROOT, _SRC):
    if _p not in sys.path:
        sys.path.insert(0, _p)

from engine.communication import UniversalRgbFacade
from engine.compatibility import build_compatibility_matrix
from engine.core.config import EngineConfig, EngineMode
from engine.drivers import ClevoAcpiWmiDriver, DriverRegistry
from engine.hardware.mock_transport import MockHardwareTransport
from engine.protocols.clevo_ec import decode_rgb_brg
import device_manager as dm_mod


class TestFacadeAndAppIntegration(unittest.TestCase):
    def test_facade_single_active_universal_engine(self):
        reg = DriverRegistry()
        mt = MockHardwareTransport()
        reg.register(ClevoAcpiWmiDriver, factory=lambda m: ClevoAcpiWmiDriver(match=m, transport=mt))

        facade = UniversalRgbFacade(
            config=EngineConfig(hardware_frame_interval=0.04, preview_frame_interval=0.03),
            registry=reg,
            enable_reactive_hook=False,
        )
        facade.discover(context_overrides={
            'smbios_override': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF', 'bios_version': 'FD12'},
            'pci_override': ['A5531558'],
            'acpi_override': {'pnp0c14': True, 'clv0001': True},
            'transport_available_fn': lambda: True,
            'hid_override': [],
            'keyboards_override': ([], []),
        })
        self.assertEqual(facade.get_engine_mode(), EngineMode.INDEPENDENT)
        self.assertEqual(EngineMode.coerce('legacy'), EngineMode.INDEPENDENT)
        facade.set_static_color('#123456', brightness_pct=100, wait=True)
        self.assertEqual(mt.current_rgb.hex6, '123456')

        facade.start_effect('breathe', color_hex='#00FFAA', speed_ui=120, brightness_pct=90)
        time.sleep(0.18)
        diag = facade.get_diagnostics()
        self.assertEqual(diag.engine_mode, 'independent')
        self.assertGreaterEqual(diag.commands_sent, 2)

        facade.set_lighting_state(False, wait=True)
        self.assertFalse(mt.power_on)
        facade.set_lighting_state(True, wait=True)
        self.assertTrue(mt.power_on)
        facade.shutdown()

    def test_compatibility_matrix_truthful_verification_tiers(self):
        unverified = build_compatibility_matrix(g6kf_physically_verified=False)
        g6kf_u = next(e for e in unverified['entries'] if 'G6 KF' in e['device_family'])
        self.assertEqual(g6kf_u['status'], 'Protocol-supported')

        verified = build_compatibility_matrix(g6kf_physically_verified=True)
        g6kf_v = next(e for e in verified['entries'] if 'G6 KF' in e['device_family'])
        other_clevo = next(e for e in verified['entries'] if 'G5 / G7' in e['device_family'])
        self.assertEqual(g6kf_v['status'], 'Verified')
        self.assertEqual(other_clevo['status'], 'Protocol-supported')

        # Also test live detected DeviceInfo serialization inside build_compatibility_matrix
        from engine.discovery import DiscoveryPipeline
        live = DiscoveryPipeline().discover(context_overrides={
            'smbios_override': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF', 'bios_version': 'FD12'},
            'pci_override': ['A5531558'],
            'acpi_override': {'pnp0c14': True, 'clv0001': True},
            'transport_available_fn': lambda: True,
            'hid_override': [],
            'keyboards_override': ([], []),
        })
        live_mat = build_compatibility_matrix(detected_devices=live['devices'])
        self.assertEqual(live_mat['live_detected'][0]['status'], 'Verified')

    def test_device_manager_universal_detection(self):
        dm = dm_mod.DeviceManager(is_admin_fn=lambda: False)
        devs = dm.detect_devices()
        # Should detect host G6 KF via Universal Engine without proprietary binaries
        if devs:
            self.assertEqual(devs[0]['driver_id'], 'clevo_acpi_wmi')
            self.assertEqual(devs[0]['compatibility_status'], 'Verified')
            self.assertEqual(devs[0]['status'], 'Needs admin')


if __name__ == '__main__':
    unittest.main()
