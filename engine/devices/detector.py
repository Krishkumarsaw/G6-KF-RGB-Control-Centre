"""Fast, non-blocking Windows hardware detection via Registry and ACPI/WMI probes."""

import ctypes
import os
import re
from typing import Callable, Dict, List, Optional, Tuple

from engine.core.types import DeviceInfo

from .g6kf import CLEVO_OEM_VENDOR_ID, COMPATIBLE_HOST_TAGS, G6_KF_CAPS

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None

_SUBSYS_RE = re.compile(r'SUBSYS_([0-9A-Fa-f]{8})')


def is_admin() -> bool:
    """Return True if the current process holds Windows Administrator privileges."""
    if os.name != 'nt':
        return True
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False


def read_smbios() -> Dict[str, str]:
    """Read SMBIOS manufacturer, product name, family, and BIOS version from Windows Registry."""
    info = {'manufacturer': '', 'product': '', 'family': '', 'bios_version': ''}
    if os.name != 'nt' or winreg is None:
        return info
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\BIOS') as k:
            mapping = (
                ('manufacturer', 'SystemManufacturer'),
                ('product', 'SystemProductName'),
                ('family', 'SystemFamily'),
                ('bios_version', 'BIOSVersion'),
            )
            for field, reg_name in mapping:
                try:
                    val, _ = winreg.QueryValueEx(k, reg_name)
                    info[field] = str(val).strip()
                except OSError:
                    pass
    except OSError:
        pass
    return info


def scan_clevo_pci_subsystems() -> List[str]:
    """Scan HKLM\\SYSTEM\\CurrentControlSet\\Enum\\PCI subkeys for Clevo vendor ID (1558)."""
    found: List[str] = []
    if os.name != 'nt' or winreg is None:
        return found
    pci_root = r'SYSTEM\CurrentControlSet\Enum\PCI'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, pci_root) as root:
            idx = 0
            while True:
                try:
                    dev_key = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                m = _SUBSYS_RE.search(dev_key)
                if m:
                    subsys = m.group(1).upper()
                    if subsys.endswith(CLEVO_OEM_VENDOR_ID) and subsys not in found:
                        found.append(subsys)
    except OSError:
        pass
    return found


def scan_keyboard_registry() -> Tuple[List[Dict[str, str]], List[Dict[str, str]]]:
    """Scan Windows Keyboard PnP class for internal ACPI/PS2 keyboards vs external HID keyboards."""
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


def scan_acpi_presence() -> Dict[str, bool]:
    """Check Registry for ACPI\\PNP0C14 (WMI-ACPI) and ACPI\\CLV0001 (DCHU AcpiBridge)."""
    status = {'pnp0c14': False, 'clv0001': False, 'clv0002': False}
    if os.name != 'nt' or winreg is None:
        return status
    for key_name, dev in (('pnp0c14', 'PNP0C14'), ('clv0001', 'CLV0001'), ('clv0002', 'CLV0002')):
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rf'SYSTEM\CurrentControlSet\Enum\ACPI\{dev}'):
                status[key_name] = True
        except OSError:
            pass
    return status


def is_supported_clevo_host(smbios: Dict[str, str], pci_subsystems: List[str], acpi: Dict[str, bool]) -> bool:
    """Determine if this host matches Gigabyte G6 KF / Clevo-ODM RGB hardware."""
    if pci_subsystems:
        return True
    if acpi.get('pnp0c14') and (acpi.get('clv0001') or acpi.get('clv0002')):
        return True
    mfr = (smbios.get('manufacturer') or '').upper()
    prod = (smbios.get('product') or '').upper()
    return any(tag in mfr or tag in prod for tag in COMPATIBLE_HOST_TAGS)


def detect_host_hardware(
    *,
    is_admin_fn: Optional[Callable[[], bool]] = None,
    transport_available_fn: Optional[Callable[[], bool]] = None,
    smbios_override: Optional[Dict[str, str]] = None,
    pci_override: Optional[List[str]] = None,
    acpi_override: Optional[Dict[str, bool]] = None,
    keyboards_override: Optional[Tuple[List[Dict[str, str]], List[Dict[str, str]]]] = None,
) -> Tuple[List[DeviceInfo], List[Dict[str, str]], Dict[str, object]]:
    """Inspect host SMBIOS, PCI subsystem IDs, ACPI devices, and keyboards cleanly."""
    admin = bool(is_admin_fn() if is_admin_fn else is_admin())
    smbios = dict(smbios_override) if smbios_override is not None else read_smbios()
    pci_subsystems = list(pci_override) if pci_override is not None else scan_clevo_pci_subsystems()
    acpi = dict(acpi_override) if acpi_override is not None else scan_acpi_presence()
    internal_kbs, external_kbs = (
        keyboards_override if keyboards_override is not None else scan_keyboard_registry()
    )

    if transport_available_fn is not None:
        wmi_ok = bool(transport_available_fn())
    else:
        from engine.hardware.wmi_acpi_win32 import WmiAcpiWin32Transport
        wmi_ok = WmiAcpiWin32Transport().is_available()

    controllable: List[DeviceInfo] = []
    unsupported: List[Dict[str, str]] = []

    supported = is_supported_clevo_host(smbios, pci_subsystems, acpi)
    if supported:
        mfr = smbios.get('manufacturer') or 'GIGABYTE'
        prod = smbios.get('product') or 'G6 KF'
        full_name = f'{mfr} {prod} Keyboard'.strip()
        short_name = f'{prod} Keyboard'.strip() if prod else 'G6 KF Keyboard'
        inst = internal_kbs[0]['instance_id'] if internal_kbs else r'ACPI\MSFT0001'
        pci_id = pci_subsystems[0] if pci_subsystems else ''

        if not wmi_ok and os.name == 'nt':
            conn, st = False, 'Interface unavailable'
        elif not admin:
            conn, st = True, 'Needs admin'
        else:
            conn, st = True, 'Connected'

        controllable.append(
            DeviceInfo(
                device_id='clevo_internal_kb',
                name=full_name,
                short_name=short_name,
                manufacturer=mfr,
                product=prod,
                bios_version=smbios.get('bios_version', ''),
                pci_subsystem=pci_id,
                transport='Windows ACPI-WMI (WMBB)',
                zones='Single-Zone RGB',
                connected=conn,
                controllable=True,
                status=st,
                instance_id=inst,
                engine_target='keyboard',
                capabilities=G6_KF_CAPS,
            )
        )

    for ext in external_kbs:
        unsupported.append({
            'name': ext['name'],
            'instance_id': ext['instance_id'],
            'reason': 'Standard USB HID keyboard (no CLEVO ACPI-WMI RGB interface)',
        })

    summary: Dict[str, object] = {
        'smbios': smbios,
        'pci_subsystems': pci_subsystems,
        'acpi': acpi,
        'wmi_block_available': wmi_ok,
        'is_admin': admin,
        'internal_keyboards': internal_kbs,
        'external_keyboards': external_kbs,
    }
    return controllable, unsupported, summary
