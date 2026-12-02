"""Shared ACPI bus helpers for OEM laptop drivers (re-exporting discovery & Clevo EC safety helpers)."""

from engine.discovery.acpi_wmi_enum import KNOWN_ACPI_PREFIXES, scan_acpi_nodes
from engine.protocols.acpi_wmi import CLEVO_WMI_METHOD_GUID

__all__ = ['CLEVO_WMI_METHOD_GUID', 'KNOWN_ACPI_PREFIXES', 'scan_acpi_nodes']
