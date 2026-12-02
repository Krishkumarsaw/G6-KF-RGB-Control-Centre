"""Multi-bus hardware discovery pipeline (SMBIOS, ACPI/WMI, USB HID, WinRT LampArray)."""

from .acpi_wmi_enum import KNOWN_ACPI_PREFIXES, scan_acpi_nodes
from .hid_enum import enumerate_hid_dicts, scan_pnp_keyboards, summarize_unmatched_keyboards
from .pipeline import DiscoveryPipeline
from .smbios import normalize_vendor, read_smbios, scan_pci_subsystems
from .usb_ids import PROTOCOL_CATALOG_SUMMARY, USB_VENDORS

__all__ = [
    'DiscoveryPipeline',
    'KNOWN_ACPI_PREFIXES',
    'PROTOCOL_CATALOG_SUMMARY',
    'USB_VENDORS',
    'enumerate_hid_dicts',
    'normalize_vendor',
    'read_smbios',
    'scan_acpi_nodes',
    'scan_pci_subsystems',
    'scan_pnp_keyboards',
    'summarize_unmatched_keyboards',
]
