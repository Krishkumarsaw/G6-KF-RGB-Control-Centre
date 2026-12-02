"""MSI Mystic Light / SteelSeries laptop keyboard HID driver (Experimental)."""

from engine.drivers.hid import ExperimentalHidVendorDriver
from engine.protocols.hid_packets import VID_MSI_SS


class MsiSteelSeriesHidDriver(ExperimentalHidVendorDriver):
    driver_id = 'msi_hid'
    driver_name = 'MSI Laptop SteelSeries / Mystic Light HID Driver'
    driver_version = '0.1.0'
    supported_vendors = ('MSI', 'MICRO-STAR')
    priority = 73
    vendor_vids = (0x1462, VID_MSI_SS)
    usage_pages = (0xFF00, 0xFFC0)
    protocol_summary = 'MSI laptop per-key SS HID (0x1770) and Mystic Light USB (0x1462) require live capture validation.'


__all__ = ['MsiSteelSeriesHidDriver']
