"""Phase 5 Proof-of-Concept & physical hardware verification for Gigabyte G6 KF.

Exercises ONLY verified, reversible WMBB / SCMD 0x67 / GCMD / CC20 commands
both directly via WmiAcpiWin32Transport AND through the universal
ClevoAcpiWmiDriver (RgbDriver interface).
Does NOT load or invoke CLEVO_KeyboardColour.exe or InsydeDCHU.dll.
"""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import sys
import time
from typing import Any, Dict, Optional

_REPO_ROOT = str(Path(__file__).resolve().parents[2])
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from engine.core.types import RgbColor  # noqa: E402
from engine.devices.detector import is_admin  # noqa: E402
from engine.discovery import DiscoveryPipeline  # noqa: E402
from engine.drivers.clevo import ClevoAcpiWmiDriver  # noqa: E402
from engine.hardware.mock_transport import MockHardwareTransport  # noqa: E402
from engine.hardware.wmi_acpi_win32 import WmiAcpiWin32Transport  # noqa: E402
from engine.protocols.clevo_ec import (  # noqa: E402
    CMD_BIOS_FEATURES_1,
    CMD_EXT_FEATURES,
    CMD_GET_SPECS,
    CMD_MASTER_ENABLE,
    decode_specs_buffer,
)


def run_poc(
    *,
    pause_seconds: float = 0.6,
    report_path: Optional[str] = None,
    use_mock: bool = False,
) -> Dict[str, Any]:
    """Execute hardware PoC sequence through WmiAcpiWin32Transport + ClevoAcpiWmiDriver."""
    result: Dict[str, Any] = {
        'timestamp': time.strftime('%Y-%m-%d %H:%M:%S'),
        'is_admin': is_admin(),
        'simulated': bool(use_mock),
        'steps': [],
        'success': False,
        'error': '',
    }

    pipeline = DiscoveryPipeline()
    disc = pipeline.discover(
        context_overrides={'allow_unavailable_match': True} if use_mock else None
    )
    ctx = disc['context']
    clevo_match = next((m for m in disc['matches'] if m.driver_id == 'clevo_acpi_wmi'), None)

    result['detection'] = {
        'smbios': ctx.get('smbios'),
        'pci_subsystems': ctx.get('pci_subsystems'),
        'acpi': ctx.get('acpi'),
        'wmi_block_available': ctx.get('wmi_block_available'),
        'matched_devices': [
            {
                'device_id': m.device_id,
                'driver_id': m.driver_id,
                'name': m.name,
                'status': m.compatibility_status.value,
                'zones': m.capabilities.describe_zones(),
            }
            for m in disc['matches']
        ],
        'unsupported': disc['unsupported'],
    }

    transport = MockHardwareTransport() if use_mock else WmiAcpiWin32Transport()
    driver = ClevoAcpiWmiDriver(match=clevo_match, transport=transport, use_hardware_brightness=True)

    try:
        # 1. Initialize universal Clevo driver (opens transport, queries 0x52/0x60/0x0D, sends 0xE007F001)
        driver.initialize()
        diag_init = driver.get_diagnostics()
        result['instance_name'] = diag_init.get('instance_name', '')
        result['bios_features_1'] = (
            f"0x{diag_init['bios_features_1']:08X}" if diag_init.get('bios_features_1') is not None else 'N/A'
        )
        result['ext_features'] = (
            f"0x{diag_init['ext_features']:08X}" if diag_init.get('ext_features') is not None else 'N/A'
        )
        result['specs'] = diag_init.get('specs', {})
        caps = driver.get_capabilities()
        result['capabilities'] = {
            'zone_mode': caps.describe_zones(),
            'hardware_brightness': caps.hardware_brightness,
            'hardware_power_toggle': caps.hardware_power_toggle,
            'readback': caps.device_state_readback,
        }
        result['steps'].append({
            'step': 'driver_initialize',
            'ok': True,
            'instance': result['instance_name'],
            'specs': result['specs'],
        })

        # 2. Direct transport readback sanity check
        specs_raw = transport.query_buffer(CMD_GET_SPECS, 0)
        psf1 = transport.execute_u32(CMD_BIOS_FEATURES_1, 0)
        ext = transport.execute_u32(CMD_EXT_FEATURES, 0)
        rc_en = transport.send_led_payload(CMD_MASTER_ENABLE)
        result['steps'].append({
            'step': 'raw_queries_and_master_enable',
            'ok': True,
            'psf1': f'0x{psf1:08X}',
            'ext': f'0x{ext:08X}',
            'specs_kbtp': decode_specs_buffer(specs_raw).get('keyboard_type_name'),
            'master_enable_ret': f'0x{rc_en:08X}',
        })

        # 3. Colour verification sequence through RgbDriver.set_color()
        test_colours = [
            ('Red', RgbColor(255, 0, 0)),
            ('Green', RgbColor(0, 255, 0)),
            ('Blue', RgbColor(0, 0, 255)),
            ('Custom_Orange', RgbColor(255, 102, 0)),
        ]
        for label, rgb in test_colours:
            driver.set_color(rgb)
            st = driver.get_device_state()
            result['steps'].append({
                'step': f'set_color_{label}',
                'ok': True,
                'hex': rgb.hex_hash,
                'last_command': st.last_command,
            })
            if pause_seconds > 0:
                time.sleep(pause_seconds)

        # 4. Hardware brightness verification (25% -> 100%)
        for pct in (25, 100):
            driver.set_brightness(pct)
            st = driver.get_device_state()
            result['steps'].append({
                'step': f'set_brightness_{pct}pct',
                'ok': True,
                'last_command': st.last_command,
            })
            if pause_seconds > 0:
                time.sleep(pause_seconds * 0.7)

        # 5. Power OFF -> Power ON toggle test
        driver.set_lighting_state(False)
        result['steps'].append({
            'step': 'power_off',
            'ok': True,
            'last_command': driver.get_device_state().last_command,
        })
        if pause_seconds > 0:
            time.sleep(pause_seconds * 0.7)

        driver.set_lighting_state(True)
        result['steps'].append({
            'step': 'power_on',
            'ok': True,
            'last_command': driver.get_device_state().last_command,
        })

        # 6. Restore default app accent violet (#815CFF) at 100%
        driver.set_color(RgbColor(129, 92, 255))
        driver.set_brightness(100)
        diag_end = driver.get_diagnostics()
        result['final_diagnostics'] = {
            'commands_sent': diag_end.get('commands_sent'),
            'commands_failed': diag_end.get('commands_failed'),
            'last_command': diag_end.get('last_command'),
        }
        result['steps'].append({'step': 'restore_default_#815CFF', 'ok': True})
        result['success'] = True
    except Exception as exc:
        result['error'] = f'{type(exc).__name__}: {exc}'
        result['steps'].append({'step': 'error', 'ok': False, 'error': result['error']})
    finally:
        driver.shutdown()
        result['closed_cleanly'] = not transport.is_open()

    out_file = report_path or str(Path(__file__).resolve().parent / 'last_hardware_poc.json')
    try:
        os.makedirs(os.path.dirname(out_file), exist_ok=True)
        with open(out_file, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2)
    except OSError:
        pass
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description='G6 KF Independent RGB Engine Hardware PoC')
    parser.add_argument('--mock', action='store_true', help='Run against simulated MockHardwareTransport')
    parser.add_argument('--pause', type=float, default=0.8, help='Seconds to pause between visual test steps')
    args = parser.parse_args()

    print('G6 KF Independent Engine - Physical Hardware PoC')
    print(f'Admin privileges: {is_admin()} | Simulated: {args.mock}')
    res = run_poc(pause_seconds=0.0 if args.mock else args.pause, use_mock=args.mock)
    print(json.dumps(res, indent=2))
    sys.exit(0 if res.get('success') else 1)
