"""Logitech HID++ 2.0 (Features 0x8070 / 0x8071 / 0x8081) keyboard driver (Experimental)."""

from engine.drivers.hid import ExperimentalHidVendorDriver
from engine.protocols.hid_packets import VID_LOGITECH


class LogitechHidPlusPlusDriver(ExperimentalHidVendorDriver):
    driver_id = 'logitech_hidpp'
    driver_name = 'Logitech HID++ RGB Driver'
    driver_version = '0.1.0'
    supported_vendors = ('LOGITECH',)
    priority = 71
    vendor_vids = (VID_LOGITECH,)
    usage_pages = (0xFF00,)
    protocol_summary = 'HID++ Root feature index resolution (0x8070/0x8071) requires live device testing.'


__all__ = ['LogitechHidPlusPlusDriver']
