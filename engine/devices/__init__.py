"""Hardware detection and model profiles for Gigabyte G6 KF and Clevo-ODM systems."""

from .detector import (
    detect_host_hardware,
    is_admin,
    read_smbios,
    scan_acpi_presence,
    scan_clevo_pci_subsystems,
    scan_keyboard_registry,
)
from .g6kf import (
    CLEVO_OEM_VENDOR_ID,
    G6_KF_CAPS,
    G6_KF_PCI_SUBSYS,
    SUPPORTED_OPERATIONS,
    UNSUPPORTED_OPERATIONS,
)

__all__ = [
    'CLEVO_OEM_VENDOR_ID',
    'G6_KF_CAPS',
    'G6_KF_PCI_SUBSYS',
    'SUPPORTED_OPERATIONS',
    'UNSUPPORTED_OPERATIONS',
    'detect_host_hardware',
    'is_admin',
    'read_smbios',
    'scan_acpi_presence',
    'scan_clevo_pci_subsystems',
    'scan_keyboard_registry',
]
