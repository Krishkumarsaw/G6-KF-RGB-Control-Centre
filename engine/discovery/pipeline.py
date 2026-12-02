"""Universal multi-bus hardware discovery pipeline."""

from __future__ import annotations

import os
from typing import Any, Callable, Dict, List, Optional, Tuple

from engine.core.types import CompatibilityStatus, DeviceInfo, DriverMatch
from engine.devices.detector import is_admin
from engine.drivers.registry import DriverRegistry
from engine.hardware.winrt_lamparray import probe_windows_dynamic_lighting
from engine.hardware.wmi_acpi_win32 import WmiAcpiWin32Transport

from .acpi_wmi_enum import scan_acpi_nodes
from .hid_enum import enumerate_hid_dicts, scan_pnp_keyboards, summarize_unmatched_keyboards
from .smbios import read_smbios, scan_pci_subsystems


class DiscoveryPipeline:
    """Collects non-intrusive OS/SMBIOS/ACPI/WMI/HID/WinRT evidence and matches RgbDrivers."""

    def __init__(self, registry: Optional[DriverRegistry] = None) -> None:
        if registry is None:
            from engine.drivers import create_default_registry
            registry = create_default_registry()
        self.registry = registry

    def build_context(
        self,
        *,
        is_admin_fn: Optional[Callable[[], bool]] = None,
        transport_available_fn: Optional[Callable[[], bool]] = None,
        smbios_override: Optional[Dict[str, str]] = None,
        pci_override: Optional[List[str]] = None,
        acpi_override: Optional[Dict[str, bool]] = None,
        keyboards_override: Optional[Tuple[List[Dict[str, str]], List[Dict[str, str]]]] = None,
        hid_override: Optional[List[Dict[str, Any]]] = None,
        g6kf_physically_verified: bool = True,
        allow_unavailable_match: bool = False,
    ) -> Dict[str, Any]:
        admin = bool(is_admin_fn() if is_admin_fn else is_admin())
        smbios = dict(smbios_override) if smbios_override is not None else read_smbios()
        pci_subsystems = list(pci_override) if pci_override is not None else scan_pci_subsystems('1558')
        acpi = dict(acpi_override) if acpi_override is not None else scan_acpi_nodes()
        internal_kbs, external_kbs = (
            keyboards_override if keyboards_override is not None else scan_pnp_keyboards()
        )
        hid_devices = list(hid_override) if hid_override is not None else enumerate_hid_dicts()

        if transport_available_fn is not None:
            wmi_ok = bool(transport_available_fn())
        else:
            wmi_ok = WmiAcpiWin32Transport().is_available()

        lamparray = probe_windows_dynamic_lighting(hid_devices)
        return {
            'is_admin': admin,
            'smbios': smbios,
            'pci_subsystems': pci_subsystems,
            'acpi': acpi,
            'internal_keyboards': internal_kbs,
            'external_keyboards': external_kbs,
            'hid_devices': hid_devices,
            'wmi_block_available': wmi_ok,
            'lamparray': lamparray,
            'g6kf_physically_verified': g6kf_physically_verified,
            'allow_unavailable_match': allow_unavailable_match,
        }

    def discover(
        self,
        *,
        context_overrides: Optional[Dict[str, Any]] = None,
        on_driver_error: Optional[Callable[[str, Exception], None]] = None,
    ) -> Dict[str, Any]:
        """Run full universal discovery and return matched DeviceInfo, DriverMatches, and diagnostics."""
        ctx = self.build_context(**(context_overrides or {}))
        matches, driver_errors = self.registry.discover_all(ctx, on_error=on_driver_error)

        devices: List[DeviceInfo] = []
        matched_vid_pids: set[tuple[int, int]] = set()
        admin = bool(ctx['is_admin'])

        for m in matches:
            if m.vid and m.pid:
                matched_vid_pids.add((int(m.vid), int(m.pid)))
            if m.requires_admin and not admin and os.name == 'nt':
                conn, st = True, 'Needs admin'
            else:
                conn, st = True, 'Connected'

            devices.append(
                DeviceInfo(
                    device_id=m.device_id,
                    name=m.name,
                    short_name=m.short_name,
                    manufacturer=m.vendor,
                    product=m.model,
                    bios_version=m.bios_version,
                    pci_subsystem=m.pci_subsystem,
                    transport=m.connection_type,
                    zones=m.capabilities.describe_zones(),
                    connected=conn,
                    controllable=m.capabilities.rgb_support or m.capabilities.brightness_adjustment,
                    status=st,
                    instance_id=m.instance_id,
                    engine_target=m.engine_target,
                    driver_id=m.driver_id,
                    compatibility_status=m.compatibility_status,
                    requires_admin=m.requires_admin,
                    capabilities=m.capabilities,
                )
            )

        unsupported = summarize_unmatched_keyboards(
            ctx['external_keyboards'],
            ctx['hid_devices'],
            matched_vid_pids,
        )
        return {
            'context': ctx,
            'matches': matches,
            'devices': devices,
            'unsupported': unsupported,
            'driver_errors': driver_errors,
        }
