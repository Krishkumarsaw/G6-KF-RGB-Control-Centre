"""Read-only Windows HID & PnP Keyboard enumeration and classification."""

from __future__ import annotations

import os
from typing import Any, Dict, List, Tuple

from engine.hardware.hid_win32 import HidDeviceDescriptor, enumerate_hid_devices

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


def scan_pnp_keyboards() -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Scan Windows Keyboard PnP class for internal ACPI/PS2 keyboards vs external HID."""
    internal: List[Dict[str, str]] = []
    external: List[Dict[str, str]] = []
    if os.name != 'nt' or winreg is None:
        return internal, external
    cls_key = r'SYSTEM\CurrentControlSet\Control\Class\{4D36E96B-E325-11CE-BFC1-08002BE10318}'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cls_key) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        desc = ''
                        inst = ''
                        try:
                            desc = str(winreg.QueryValueEx(k, 'DriverDesc')[0]).strip()
                        except OSError:
                            pass
                        try:
                            inst = str(winreg.QueryValueEx(k, 'MatchingDeviceId')[0]).strip().upper()
                        except OSError:
                            pass
                        entry = {'name': desc or 'Keyboard Device', 'instance_id': inst}
                        if 'ACPI' in inst or 'PNP' in inst or 'PS2' in inst:
                            internal.append(entry)
                        elif inst and not any(
                            e['name'] == entry['name'] and e['instance_id'] == inst for e in external
                        ):
                            external.append(entry)
                except OSError:
                    pass
    except OSError:
        pass
    return internal, external


def enumerate_hid_dicts() -> List[Dict[str, Any]]:
    """Return all live Win32 HID interfaces serialized as clean dictionaries."""
    return [d.to_dict() for d in enumerate_hid_devices()]


def summarize_unmatched_keyboards(
    external_pnp: List[Dict[str, str]],
    hid_devices: List[Dict[str, Any]] | List[HidDeviceDescriptor],
    matched_hid_keys: set[tuple[int, int]],
) -> List[Dict[str, str]]:
    """Identify standard or unsupported external keyboards with explicit, honest reasons."""
    hid_dicts = [d.to_dict() if hasattr(d, 'to_dict') else dict(d) for d in hid_devices]

    # Collect per-(VID, PID) live HID capabilities and standard keyboard presence (UsagePage=1, Usage=6)
    kb_hid_by_vp: Dict[tuple[int, int], Dict[str, Any]] = {}
    vp_has_vendor_if: Dict[tuple[int, int], bool] = {}

    for d in hid_dicts:
        vid = int(d.get('vid', 0))
        pid = int(d.get('pid', 0))
        up = int(d.get('usage_page', 0))
        u = int(d.get('usage', 0))
        if vid == 0 and pid == 0:
            continue
        key = (vid, pid)
        is_vendor_rgb_candidate = (up >= 0xFF00 or up == 0x0059) and (
            int(d.get('output_len', 0)) > 0 or int(d.get('feature_len', 0)) > 0
        )
        if is_vendor_rgb_candidate:
            vp_has_vendor_if[key] = True
        if up == 0x0001 and u == 0x0006:
            kb_hid_by_vp[key] = d

    unsupported: List[Dict[str, str]] = []
    seen: set[str] = set()

    # First report unmatched external USB HID keyboards discovered directly via SetupAPI/HID
    for (vid, pid), d in sorted(kb_hid_by_vp.items()):
        if (vid, pid) in matched_hid_keys:
            continue
        friendly = str(d.get('product') or '').strip() or 'USB HID Keyboard'
        has_vendor = vp_has_vendor_if.get((vid, pid), False)
        if has_vendor:
            reason = f'USB HID vendor interface detected (VID_{vid:04X}&PID_{pid:04X}), protocol unverified/unsupported'
        else:
            reason = f'Standard USB HID keyboard (VID_{vid:04X}&PID_{pid:04X}, no RGB interface)'
        seen.add(f'{vid:04X}:{pid:04X}')
        unsupported.append({
            'id': f'HID\\VID_{vid:04X}&PID_{pid:04X}',
            'name': f'{friendly} ({vid:04X}:{pid:04X})',
            'transport': 'USB HID',
            'instance_id': str(d.get('path') or f'HID\\VID_{vid:04X}&PID_{pid:04X}'),
            'reason': reason,
        })

    # Include any PnP external keyboards not covered by VID/PID enumeration above
    for kb in external_pnp:
        inst = str(kb.get('instance_id', '')).upper()
        if inst == 'HID_DEVICE_SYSTEM_KEYBOARD' and unsupported:
            # Already represented cleanly by concrete VID:PID entries above
            continue
        vid = 0
        pid = 0
        if 'VID_' in inst and 'PID_' in inst:
            try:
                vid = int(inst.split('VID_', 1)[1][:4], 16)
                pid = int(inst.split('PID_', 1)[1][:4], 16)
            except ValueError:
                vid, pid = 0, 0
        if (vid, pid) in matched_hid_keys and vid != 0:
            continue
        if vid and f'{vid:04X}:{pid:04X}' in seen:
            continue
        friendly = kb.get('name') or 'External USB Keyboard'
        reason = (
            f'Standard USB HID keyboard (VID_{vid:04X}&PID_{pid:04X}, no RGB interface)'
            if vid
            else 'Standard HID keyboard (no RGB interface)'
        )
        dedup_key = f'{vid:04X}:{pid:04X}:{friendly}'
        if dedup_key in seen:
            continue
        seen.add(dedup_key)
        unsupported.append({
            'id': inst or friendly,
            'name': friendly,
            'transport': 'USB HID',
            'instance_id': inst,
            'reason': reason,
        })
    return unsupported
