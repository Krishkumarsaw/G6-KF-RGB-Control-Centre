"""Tests for all 60 effects, multi-zone adaptation, worker coalescing, multi-device isolation, and resource stability."""

from __future__ import annotations

from pathlib import Path
import sys
import threading
import time
import tracemalloc
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from engine.core.types import DeviceCapabilities, RgbColor
from engine.drivers import ClevoAcpiWmiDriver, DriverRegistry, LenovoLegionHidDriver
from engine.effects import UniversalEffectRenderer
from engine.hardware.hid_win32 import MockHidTransport
from engine.hardware.mock_transport import MockHardwareTransport
from engine.workers import AnimationController, HardwareWorker, MultiDeviceCoordinator


class TestEffectsAndWorkers(unittest.TestCase):
    def test_all_60_effects_across_11_categories_render_cleanly(self):
        r = UniversalEffectRenderer()
        self.assertEqual(r.effect_count(), 60)
        self.assertEqual(len(r.list_categories()), 11)

        caps_1z = DeviceCapabilities(single_zone_rgb=True)
        caps_4z = DeviceCapabilities(
            single_zone_rgb=True,
            multi_zone_rgb=True,
            zone_count=4,
            zone_names=('Zone1', 'Zone2', 'Zone3', 'Zone4'),
        )
        caps_pk = DeviceCapabilities(per_key_rgb=True, key_count=104)

        for meta in r.list_effects():
            eid = meta['id']
            for t in (0.0, 0.45, 2.3):
                f1 = r.render_frame(eid, t, caps_1z, base_color_hex='#815CFF', reactive_state={'since_key': 0.1, 'since_any': 0.1, 'cadence': 0.8})
                self.assertIsInstance(f1.global_color, RgbColor)

                f4 = r.render_frame(eid, t, caps_4z, base_color_hex='#FF4488')
                self.assertEqual(set(f4.zone_colors.keys()), {'Zone1', 'Zone2', 'Zone3', 'Zone4'})

                fpk = r.render_frame(eid, t, caps_pk, base_color_hex='#00DDFF')
                self.assertEqual(len(fpk.per_key_colors), 104)

        # Verify wave/rainbow adapts differently across 4 zones while static stays uniform
        wave_4z = r.render_frame('rainbow_wave', 0.5, caps_4z)
        self.assertGreater(len(set(wave_4z.zone_colors.values())), 1)
        static_4z = r.render_frame('static_solid', 0.5, caps_4z, base_color_hex='#123456')
        self.assertEqual(len(set(static_4z.zone_colors.values())), 1)

    def test_hardware_worker_coalescing_under_burst(self):
        mt = MockHardwareTransport()
        drv = ClevoAcpiWmiDriver(transport=mt)
        drv.initialize()
        hw = HardwareWorker('clevo_internal_kb', drv, min_frame_interval_s=0.05)
        renderer = UniversalEffectRenderer()
        caps = drv.get_capabilities()

        for i in range(40):
            frame = renderer.render_frame('rainbow_wave', i * 0.05, caps)
            hw.submit_frame(frame)
        time.sleep(0.18)
        metrics = hw.get_metrics()
        self.assertGreater(metrics['coalesced_frames'], 15)
        self.assertLessEqual(metrics['frames_dispatched'], 5)
        hw.stop(shutdown_driver=True)

    def test_multi_device_isolation_and_sync_groups(self):
        reg = DriverRegistry()
        mt = MockHardwareTransport()
        ht = MockHidTransport()
        reg.register(ClevoAcpiWmiDriver, factory=lambda m: ClevoAcpiWmiDriver(match=m, transport=mt))
        reg.register(LenovoLegionHidDriver, factory=lambda m: LenovoLegionHidDriver(match=m, transport=ht))

        m_clevo = ClevoAcpiWmiDriver.detect({
            'smbios': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF'},
            'pci_subsystems': ['A5531558'],
            'acpi': {'pnp0c14': True, 'clv0001': True},
            'wmi_block_available': True,
        })[0]
        m_lenovo = LenovoLegionHidDriver.detect({
            'hid_devices': [{'vid': 0x048D, 'pid': 0xC965, 'usage_page': 0xFF89, 'usage': 0x10, 'feature_len': 33, 'output_len': 0, 'path': 'mock_l'}],
        })[0]

        coord = MultiDeviceCoordinator(registry=reg, min_frame_interval_s=0.02)
        coord.sync_matches([m_clevo, m_lenovo])

        # Isolated by default: changing G6 KF does not touch Lenovo
        coord.set_color('clevo_internal_kb', RgbColor(255, 0, 0), wait=True)
        self.assertEqual(mt.current_rgb, RgbColor(255, 0, 0))
        self.assertEqual(len(ht.feature_reports), 0)

        # Group sync: both share group 'desk' -> changing G6 KF updates Lenovo too
        coord.profiles.set_group_membership('clevo_internal_kb', 'desk', synced=True)
        coord.profiles.set_group_membership('lenovo_legion_048d_c965', 'desk', synced=True)
        coord.set_color('clevo_internal_kb', RgbColor(0, 255, 0), wait=True)
        self.assertEqual(mt.current_rgb, RgbColor(0, 255, 0))
        self.assertGreaterEqual(len(ht.feature_reports), 1)
        coord.shutdown_all()

    def test_animation_controller_pause_resume_and_bounded_memory(self):
        threads_before = threading.active_count()
        tracemalloc.start()

        reg = DriverRegistry()
        mt = MockHardwareTransport()
        reg.register(ClevoAcpiWmiDriver, factory=lambda m: ClevoAcpiWmiDriver(match=m, transport=mt))
        m_clevo = ClevoAcpiWmiDriver.detect({
            'smbios': {'manufacturer': 'GIGABYTE', 'product': 'G6 KF'},
            'pci_subsystems': ['A5531558'],
            'acpi': {'pnp0c14': True, 'clv0001': True},
            'wmi_block_available': True,
        })[0]
        coord = MultiDeviceCoordinator(registry=reg, min_frame_interval_s=0.04)
        coord.sync_matches([m_clevo])

        previews = []
        anim = AnimationController(
            coord,
            preview_fps=30.0,
            hardware_interval_s=0.04,
            on_preview_color=lambda _d, c: previews.append(c.hex_hash),
            enable_reactive_hook=False,
        )
        anim.start('clevo_internal_kb', 'colourtransform', color_hex='#815CFF', speed_ui=120)
        time.sleep(0.25)
        anim.set_paused(True)
        snap_count = len(mt.command_log)
        time.sleep(0.15)
        # While paused, no additional frames should hit transport
        self.assertEqual(len(mt.command_log), snap_count)
        anim.set_paused(False)
        time.sleep(0.25)
        self.assertGreater(len(mt.command_log), snap_count)

        current_mem, peak_mem = tracemalloc.get_traced_memory()
        tracemalloc.stop()
        anim.close()
        coord.shutdown_all()
        time.sleep(0.05)

        self.assertLess(peak_mem, 25 * 1024 * 1024)
        self.assertLessEqual(threading.active_count(), threads_before + 1)


if __name__ == '__main__':
    unittest.main()
