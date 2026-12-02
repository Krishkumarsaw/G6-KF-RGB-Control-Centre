"""End-to-end Tk App regression tests verifying single-engine Universal wiring (Mock-backed)."""

from __future__ import annotations

import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
import time
import unittest
from unittest import mock

_ROOT = str(Path(__file__).resolve().parents[2])
_SRC = str(Path(__file__).resolve().parents[2] / 'src')
for _p in (_ROOT, _SRC):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import g6kf_rgb_tray as tray_mod
from engine.core.types import CompatibilityStatus, DeviceCapabilities, DriverMatch
from engine.drivers import ClevoAcpiWmiDriver, DriverRegistry
from engine.hardware.mock_transport import MockHardwareTransport


def _attach_mock_g6kf(app, mt):
    mock_reg = DriverRegistry()
    mock_reg.register(ClevoAcpiWmiDriver, factory=lambda m: ClevoAcpiWmiDriver(match=m, transport=mt))
    app.coordinator.shutdown_all()
    app.coordinator.registry = mock_reg
    mock_match = DriverMatch(
        device_id='clevo_internal_kb',
        driver_id='clevo_acpi_wmi',
        name='GIGABYTE G6 KF Keyboard (Mock)',
        short_name='G6 KF Mock',
        vendor='GIGABYTE',
        model='G6 KF',
        connection_type='Windows ACPI-WMI (WMBB)',
        instance_id='*PNP0303',
        capabilities=DeviceCapabilities(single_zone_rgb=True),
        compatibility_status=CompatibilityStatus.VERIFIED,
        requires_admin=True,
    )
    app.device_manager.matches = [mock_match]
    app.device_manager.devices = [{
        'id': 'clevo_internal_kb',
        'name': 'GIGABYTE G6 KF Keyboard (Mock)',
        'short_name': 'G6 KF Mock',
        'transport': 'Windows ACPI-WMI (WMBB)',
        'zones': 'Single-Zone RGB',
        'connected': True,
        'controllable': True,
        'status': 'Connected',
        'instance_id': '*PNP0303',
        'engine_target': 'keyboard',
        'driver_id': 'clevo_acpi_wmi',
        'compatibility_status': 'Verified',
    }]
    app.device_manager.selected_device_id = 'clevo_internal_kb'
    app.sync_engine_devices()


class TestTkAppIntegration(unittest.TestCase):
    def test_app_single_engine_controls_no_duplicate_init_and_pages(self):
        tmpdir = tempfile.mkdtemp(prefix='g6kf_ui_test_')
        orig_eff = tray_mod.EFFECT_FILE
        orig_pre = tray_mod.PRESET_FILE
        orig_is_admin = tray_mod.is_admin

        try:
            tray_mod.EFFECT_FILE = os.path.join(tmpdir, 'effects.json')
            tray_mod.PRESET_FILE = os.path.join(tmpdir, 'presets.json')
            tray_mod.is_admin = lambda: True

            # Seed transitional legacy config on disk to verify safe backward-compatible loading
            with open(tray_mod.EFFECT_FILE, 'w', encoding='utf-8') as f:
                json.dump({
                    'parameterScale': 3,
                    'effectId': 'breathe',
                    'preferences': {'defaultColor': '815CFF', 'engineMode': 'legacy'},
                }, f)

            app = tray_mod.App()
            app.withdraw()

            # Legacy CLI subprocess runner must be completely absent
            self.assertFalse(hasattr(app, 'eng'))
            self.assertNotIn('engineMode', app.preferences)

            mt = MockHardwareTransport(require_admin=False, is_admin=True)
            _attach_mock_g6kf(app, mt)
            # Discovery + attachment alone must NOT open hardware handles eagerly
            self.assertEqual(mt.open_count, 0)

            # Verify all UI screens load without errors
            for page_name in ('Home', 'Effects', 'Presets', 'Settings'):
                app.ui.show_page(page_name)
                app.update()
            self.assertFalse(hasattr(app.ui.settings, 'engine_backend'))

            # 1. Static color & Custom HEX fade cleanly (opens HW exactly once)
            app.set_colour((255, 64, 0))
            app.apply_static()
            time.sleep(0.85)
            app.update()
            self.assertTrue(mt.master_enabled)
            self.assertEqual(mt.current_rgb.as_tuple, (255, 64, 0))
            self.assertEqual(mt.open_count, 1)

            app.hex.set('#12AB9E')
            self.assertTrue(app.from_hex())
            app.apply_static()
            time.sleep(0.85)
            app.update()
            self.assertEqual(mt.current_rgb.as_tuple, (0x12, 0xAB, 0x9E))

            # 2. Animations (Breathe, Colour Transform, Rainbow Wave) via single engine
            for eid in ('breathe', 'colourtransform', 'rainbow_wave'):
                app.start_theme(effect_id=eid)
                time.sleep(0.30)
                app.update()
                self.assertEqual(app.active_effect_id, eid)

            # 3. Brightness scaling syncs seamlessly and initializes only once
            app.bright.set(25)
            app.on_brightness()
            time.sleep(0.32)
            app.update()
            self.assertEqual(mt.open_count, 1)

            # 4. Power OFF -> Power ON toggle
            app.toggle_lighting()
            time.sleep(0.15)
            self.assertFalse(app.light_on)
            self.assertFalse(mt.power_on)

            app.toggle_lighting()
            time.sleep(0.55)
            app.update()
            self.assertTrue(app.light_on)
            self.assertTrue(mt.power_on)
            self.assertEqual(mt.open_count, 1)

            # 5. Settings backup validation works cleanly & rejects arbitrary unknown keys
            backup = app.settings_backup_document()
            self.assertNotIn('engineMode', backup['preferences'])
            clean = app.validate_settings_backup(backup)
            self.assertEqual(clean['defaultColor'], '815CFF')
            # Transitional backup carrying engineMode still validates safely
            clean_old = app.validate_settings_backup({
                'format': 'g6kf-rgb-settings',
                'version': 1,
                'preferences': {**backup['preferences'], 'engineMode': 'legacy'},
            })
            self.assertNotIn('engineMode', clean_old)

            diag_text = app.get_hardware_diagnostics_text()
            self.assertIn('Engine Mode: independent', diag_text)

            app.quit_app()
            self.assertFalse(mt.is_open())

            # 6. Verify settings persisted and reload cleanly on second startup across any host
            with open(tray_mod.EFFECT_FILE, 'r', encoding='utf-8') as f:
                saved_doc = json.load(f)
            self.assertEqual(saved_doc['preferences']['color'], '12AB9E')

            def _mock_detect(dm_self):
                dm_self.devices = [{
                    'id': 'clevo_internal_kb',
                    'name': 'GIGABYTE G6 KF Keyboard (Mock)',
                    'short_name': 'G6 KF Mock',
                    'transport': 'Windows ACPI-WMI (WMBB)',
                    'zones': 'Single-Zone RGB',
                    'connected': True,
                    'controllable': True,
                    'status': 'Connected',
                    'instance_id': '*PNP0303',
                    'engine_target': 'keyboard',
                    'driver_id': 'clevo_acpi_wmi',
                    'compatibility_status': 'Verified',
                }]
                dm_self.selected_device_id = 'clevo_internal_kb'
                return dm_self.devices

            with mock.patch.object(tray_mod.DeviceManager, 'detect_devices', _mock_detect):
                app2 = tray_mod.App()
                app2.withdraw()
                app2.update()
                self.assertEqual(app2.preferences.get('color'), '12AB9E')
                app2.quit_app()
        finally:
            tray_mod.EFFECT_FILE = orig_eff
            tray_mod.PRESET_FILE = orig_pre
            tray_mod.is_admin = orig_is_admin
            shutil.rmtree(tmpdir, ignore_errors=True)


if __name__ == '__main__':
    unittest.main()
