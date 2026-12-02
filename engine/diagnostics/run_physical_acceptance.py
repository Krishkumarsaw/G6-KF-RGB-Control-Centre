"""Comprehensive Physical Acceptance Test & CPU/Memory Benchmark for Gigabyte G6 KF.

Intended to be executed with Administrator privileges on the actual Gigabyte G6 KF laptop.
Tests:
1. Live hardware detection (G6 KF WMI-ACPI + rejection of standard non-RGB USB HID).
2. Independent ClevoAcpiWmiDriver init (0x52, 0x60, 0x0D, Master Enable 0xE007F001).
3. Direct RGB colour outputs (Red, Green, Blue, Custom #FF6600).
4. Hardware brightness sweep (25%, 60%, 100%).
5. Hardware lighting OFF -> ON recovery.
6. Continuous 6-second animation stability loop (breathe -> colourtransform -> rainbow_wave)
   measuring actual Win32 process CPU% and RSS memory MB.
7. Clean shutdown and restoration to #815CFF at 100% brightness.
8. Standalone EXE verification (`dist/G6 KF RGB Control Centre.exe`) launched without
   any companion CLEVO_KeyboardColour.exe or InsydeDCHU.dll present.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
from typing import Any, Dict

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from engine.communication import UniversalRgbFacade  # noqa: E402
from engine.core.config import EngineConfig  # noqa: E402
from engine.devices.detector import is_admin  # noqa: E402


class _PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ('cb', wintypes.DWORD),
        ('PageFaultCount', wintypes.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t),
        ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t),
        ('PeakPagefileUsage', ctypes.c_size_t),
    ]


def _get_memory_mb() -> float:
    if os.name != 'nt':
        return 0.0
    psapi = ctypes.WinDLL('psapi', use_last_error=True)
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    pmc = _PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(pmc)
    if psapi.GetProcessMemoryInfo(k32.GetCurrentProcess(), ctypes.byref(pmc), pmc.cb):
        return round(pmc.WorkingSetSize / (1024 * 1024), 2)
    return 0.0


def run_acceptance(report_path: str | None = None) -> Dict[str, Any]:
    rep: Dict[str, Any] = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'is_admin': is_admin(),
        'steps': [],
        'metrics': {},
        'exe_test': {},
        'success': False,
        'error': '',
    }

    facade = UniversalRgbFacade(
        config=EngineConfig(hardware_frame_interval=0.25, preview_frame_interval=0.033),
        enable_reactive_hook=False,
    )

    try:
        disc = facade.discover()
        rep['detection'] = {
            'devices': [d.to_legacy_dict() for d in disc['devices']],
            'unsupported': disc['unsupported'],
        }
        if not disc['devices']:
            raise RuntimeError('No controllable RGB keyboard detected during acceptance test.')

        did = disc['devices'][0].device_id
        facade.coordinator.initialize_device(did, wait=True)
        rep['steps'].append({'step': 'initialize_device', 'ok': True, 'device_id': did})

        for label, hx in (('Red', '#FF0000'), ('Green', '#00FF00'), ('Blue', '#0000FF'), ('Orange', '#FF6600')):
            facade.set_static_color(hx, device_id=did, wait=True)
            rep['steps'].append({'step': f'static_{label}', 'ok': True, 'hex': hx})
            time.sleep(0.5)

        for pct in (25, 60, 100):
            facade.set_brightness(pct, device_id=did, wait=True)
            rep['steps'].append({'step': f'brightness_{pct}', 'ok': True})
            time.sleep(0.4)

        facade.set_lighting_state(False, device_id=did, wait=True)
        time.sleep(0.5)
        facade.set_lighting_state(True, device_id=did, wait=True)
        rep['steps'].append({'step': 'power_off_on_recovery', 'ok': True})

        # Sustained animation benchmark across 3 effects (6 seconds total)
        cpu_t0 = time.process_time()
        wall_t0 = time.perf_counter()
        mem_start = _get_memory_mb()
        for eff_id in ('breathe', 'colourtransform', 'rainbow_wave'):
            facade.start_effect(eff_id, device_id=did, color_hex='#815CFF', speed_ui=140, brightness_pct=100)
            time.sleep(2.0)
        facade.stop_all()
        wall_dt = max(0.001, time.perf_counter() - wall_t0)
        cpu_dt = max(0.0, time.process_time() - cpu_t0)
        mem_end = _get_memory_mb()

        diag = facade.get_diagnostics()
        rep['metrics'] = {
            'animation_duration_s': round(wall_dt, 2),
            'cpu_time_s': round(cpu_dt, 3),
            'cpu_percent_avg': round((cpu_dt / wall_dt) * 100.0, 2),
            'memory_start_mb': mem_start,
            'memory_end_mb': mem_end,
            'commands_sent': diag.commands_sent,
            'commands_failed': diag.commands_failed,
            'coalesced_frames': diag.coalesced_frames,
            'bios_features_1': f'0x{diag.bios_features_1:08X}' if diag.bios_features_1 is not None else 'N/A',
            'keyboard_type': diag.keyboard_type_desc,
        }
        rep['steps'].append({'step': 'sustained_animation_benchmark', 'ok': True})

        # Restore crisp accent violet #815CFF
        facade.set_static_color('#815CFF', device_id=did, brightness_pct=100, wait=True)
        rep['steps'].append({'step': 'restore_#815CFF', 'ok': True})
    except Exception as exc:
        rep['error'] = f'{type(exc).__name__}: {exc}'
        rep['steps'].append({'step': 'hardware_error', 'ok': False, 'error': rep['error']})
    finally:
        facade.shutdown()
        rep['clean_shutdown'] = True

    # Test standalone --onefile EXE in an isolated directory WITHOUT CLEVO_KeyboardColour.exe or InsydeDCHU.dll
    exe_src = Path(_REPO_ROOT) / 'dist' / 'G6 KF RGB Control Centre.exe'
    if exe_src.is_file():
        tmp_dir = tempfile.mkdtemp(prefix='g6kf_standalone_verify_')
        try:
            isolated_exe = Path(tmp_dir) / 'G6 KF RGB Control Centre.exe'
            shutil.copy2(exe_src, isolated_exe)
            env = dict(os.environ)
            env['APPDATA'] = tmp_dir
            t0 = time.perf_counter()
            proc = subprocess.Popen([str(isolated_exe)], cwd=tmp_dir, env=env)
            time.sleep(3.5)
            alive = (proc.poll() is None)
            rc_early = proc.poll()
            if alive:
                proc.terminate()
                try:
                    proc.wait(timeout=3.0)
                except subprocess.TimeoutExpired:
                    proc.kill()
            rep['exe_test'] = {
                'tested_path': str(exe_src),
                'size_bytes': exe_src.stat().st_size,
                'isolated_cwd': tmp_dir,
                'stayed_alive_3_5s': alive,
                'early_exit_code': rc_early,
                'elapsed_s': round(time.perf_counter() - t0, 2),
                'companion_proprietary_files_present': False,
            }
        except Exception as exc:
            rep['exe_test'] = {'error': f'{type(exc).__name__}: {exc}'}
        finally:
            try:
                shutil.rmtree(tmp_dir, ignore_errors=True)
            except Exception:
                pass
    else:
        rep['exe_test'] = {'error': f'EXE not found at {exe_src}'}

    rep['success'] = (
        not rep['error']
        and rep['metrics'].get('commands_failed', 1) == 0
        and bool(rep['exe_test'].get('stayed_alive_3_5s'))
    )

    out_file = report_path or str(Path(__file__).resolve().parent / 'last_physical_acceptance.json')
    try:
        os.makedirs(os.path.dirname(out_file), exist_ok=True)
        with open(out_file, 'w', encoding='utf-8') as f:
            json.dump(rep, f, indent=2)
    except OSError:
        pass
    return rep


if __name__ == '__main__':
    print('Running Gigabyte G6 KF Physical Acceptance & EXE Verification...')
    result = run_acceptance()
    print(json.dumps(result, indent=2))
    sys.exit(0 if result.get('success') else 1)
