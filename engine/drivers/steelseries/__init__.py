"""SteelSeries Apex USB HID RGB driver (Experimental)."""

from engine.drivers.hid import ExperimentalHidVendorDriver
from engine.protocols.hid_packets import VID_STEELSERIES


class SteelSeriesHidDriver(ExperimentalHidVendorDriver):
    driver_id = 'steelseries_hid'
    driver_name = 'SteelSeries Apex USB HID Driver'
    driver_version = '0.1.0'
    supported_vendors = ('STEELSERIES',)
    priority = 72
    vendor_vids = (VID_STEELSERIES,)
    usage_pages = (0xFFC0, 0xFF00)
    protocol_summary = 'SteelSeries PrismSync report length varies across Apex generations; unverified live.'


__all__ = ['SteelSeriesHidDriver']
