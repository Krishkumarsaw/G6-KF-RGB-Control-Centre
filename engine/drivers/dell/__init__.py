"""Dell Alienware AlienFX USB HID driver (VID 0x187C, Experimental)."""

from engine.drivers.hid import ExperimentalHidVendorDriver
from engine.protocols.hid_packets import VID_DELL_ALIENWARE, build_dell_alienfx_color_packet


class DellAlienwareDriver(ExperimentalHidVendorDriver):
    driver_id = 'dell_alienfx_hid'
    driver_name = 'Dell Alienware AlienFX USB HID Driver'
    driver_version = '0.1.0'
    supported_vendors = ('DELL', 'ALIENWARE')
    priority = 75
    vendor_vids = (VID_DELL_ALIENWARE,)
    known_pids = (0x0550, 0x0551, 0x0552, 0x0553)
    protocol_summary = 'AlienFX API v4 34-byte HID report supported in packet encoder; live controller verification pending.'
    packet_encoder = staticmethod(build_dell_alienfx_color_packet)


__all__ = ['DellAlienwareDriver']
