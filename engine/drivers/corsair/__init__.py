"""Corsair iCUE / Bragi USB HID keyboard driver (Experimental discovery stub)."""

from engine.drivers.hid import ExperimentalHidVendorDriver
from engine.protocols.hid_packets import VID_CORSAIR


class CorsairHidDriver(ExperimentalHidVendorDriver):
    driver_id = 'corsair_hid'
    driver_name = 'Corsair CUE / Bragi USB HID Driver'
    driver_version = '0.1.0'
    supported_vendors = ('CORSAIR',)
    priority = 70
    vendor_vids = (VID_CORSAIR,)
    usage_pages = (0xFFC0, 0xFF42, 0xFF00)
    protocol_summary = 'Corsair Bragi vs Legacy CUE sub-protocols require per-PID handshake verification.'


__all__ = ['CorsairHidDriver']
