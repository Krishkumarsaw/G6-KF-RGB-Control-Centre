"""Dedicated hardware diagnostic reporter for G6 KF RGB Control Centre."""

from datetime import datetime
from typing import Dict, List, Optional

from engine.core.types import HardwareDiagnostics
from engine.devices.detector import detect_host_hardware
from engine.devices.g6kf import SUPPORTED_OPERATIONS, UNSUPPORTED_OPERATIONS
from engine.protocols.clevo_ec import KB_BACKLIGHT_TYPE_NAMES


def build_diagnostics_report(
    *,
    engine_mode: str,
    active_interface: str,
    initialized: bool,
    last_command: str = 'None',
    last_command_time: Optional[float] = None,
    last_error: str = '',
    communication_status: str = 'Idle',
    commands_sent: int = 0,
    commands_failed: int = 0,
    coalesced_frames: int = 0,
    bios_features_1: Optional[int] = None,
    keyboard_type_code: Optional[int] = None,
    detector_result: Optional[tuple] = None,
) -> HardwareDiagnostics:
    """Assemble a complete structured HardwareDiagnostics report."""
    if detector_result is None:
        devices, _unsupported, summary = detect_host_hardware()
    else:
        devices, _unsupported, summary = detector_result

    smbios = summary.get('smbios', {})
    pci = summary.get('pci_subsystems', [])
    acpi = summary.get('acpi', {})
    primary = devices[0] if devices else None

    interfaces: List[str] = []
    if summary.get('wmi_block_available'):
        interfaces.append('Windows ACPI-WMI (ACPI\\PNP0C14\\0, ABBC0F6D-...)')
    if acpi.get('clv0001'):
        interfaces.append('ACPI DCHU Node (ACPI\\CLV0001\\1)')
    if acpi.get('clv0002'):
        interfaces.append('ACPI DCHU Node 1 (ACPI\\CLV0002\\1)')
    if not interfaces:
        interfaces.append('None detected')

    kb_type_desc = 'Unknown (not queried)'
    if keyboard_type_code is not None and keyboard_type_code >= 0:
        kb_type_desc = KB_BACKLIGHT_TYPE_NAMES.get(
            keyboard_type_code, f'Code 0x{keyboard_type_code:02X}'
        )
    elif primary is not None:
        kb_type_desc = primary.zones

    ts_text = 'Never'
    if last_command_time:
        ts_text = datetime.fromtimestamp(last_command_time).strftime('%Y-%m-%d %H:%M:%S')

    return HardwareDiagnostics(
        engine_mode=engine_mode,
        laptop_manufacturer=str(smbios.get('manufacturer') or 'Unknown'),
        laptop_model=str(smbios.get('product') or 'Unknown'),
        bios_version=str(smbios.get('bios_version') or 'Unknown'),
        pci_subsystem=', '.join(pci) if pci else 'None (1558)',
        keyboard_device=primary.name if primary else 'None detected',
        keyboard_instance_id=primary.instance_id if primary else '',
        keyboard_type_desc=kb_type_desc,
        available_interfaces=tuple(interfaces),
        active_interface=active_interface,
        is_admin=bool(summary.get('is_admin', False)),
        initialized=bool(initialized),
        supported_operations=SUPPORTED_OPERATIONS,
        unsupported_operations=UNSUPPORTED_OPERATIONS,
        last_command=last_command or 'None',
        last_command_time=ts_text,
        last_error=last_error or 'None',
        communication_status=communication_status,
        commands_sent=int(commands_sent),
        commands_failed=int(commands_failed),
        coalesced_frames=int(coalesced_frames),
        bios_features_1=bios_features_1,
        keyboard_type_code=keyboard_type_code,
    )


def format_diagnostics_text(diag: HardwareDiagnostics) -> str:
    """Format HardwareDiagnostics into a clean human-readable multi-line report."""
    lines = [
        f'Engine Mode: {diag.engine_mode}',
        f'Active Interface: {diag.active_interface}',
        f'Initialization Status: {"Initialized" if diag.initialized else "Not initialized"}',
        f'Communication Status: {diag.communication_status}',
        f'Administrator Access: {"Yes" if diag.is_admin else "No"}',
        f'Laptop Model: {diag.laptop_manufacturer} {diag.laptop_model} (BIOS {diag.bios_version})',
        f'PCI Subsystem: {diag.pci_subsystem}',
        f'Keyboard Hardware: {diag.keyboard_device} [{diag.keyboard_instance_id}]',
        f'Keyboard Type: {diag.keyboard_type_desc}',
        f'Available Interfaces: {"; ".join(diag.available_interfaces)}',
        f'Commands Sent / Failed / Coalesced: {diag.commands_sent} / {diag.commands_failed} / {diag.coalesced_frames}',
        f'Last Executed Command: {diag.last_command} ({diag.last_command_time})',
        f'Last Communication Error: {diag.last_error}',
    ]
    if diag.bios_features_1 is not None:
        lines.append(f'BIOS Features 1 (0x52): 0x{diag.bios_features_1:08X}')
    lines.append('')
    lines.append('Supported Operations:')
    lines.extend(f'  + {op}' for op in diag.supported_operations)
    lines.append('Unsupported / Unavailable Features:')
    lines.extend(f'  - {op}' for op in diag.unsupported_operations)
    return '\n'.join(lines)
