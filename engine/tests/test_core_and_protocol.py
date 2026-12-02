"""Unit tests for colour utilities, Clevo WMBB/SCMD 0x67 protocol, and USB HID packet builders."""

from __future__ import annotations

import os
from pathlib import Path
import sys
import unittest

_ROOT = str(Path(__file__).resolve().parents[2])
if _ROOT not in sys.path:
    sys.path.insert(0, _ROOT)

from engine.core.color import hex_to_rgb, interpolate_rgb, normalize_hex, rgb_delta, rgb_to_hex, scale_rgb
from engine.core.errors import CommandRejectedError, ValidationError
from engine.core.types import RgbColor
from engine.protocols.clevo_ec import (
    CMD_MASTER_DISABLE,
    CMD_MASTER_ENABLE,
    CMD_POWER_OFF,
    CMD_POWER_ON,
    KB_BACKLIGHT_TYPE_1ZONE_RGB,
    decode_rgb_brg,
    decode_specs_buffer,
    encode_brightness_pct,
    encode_brightness_raw,
    encode_rgb_brg,
    validate_safe_led_payload,
)
from engine.protocols.hid_packets import (
    build_asus_aura_packets,
    build_dell_alienfx_color_packet,
    build_hp_omen_4zone_buffer,
    build_lenovo_legion_4zone_packet,
    build_razer_chroma_report,
    build_via_lighting_set_packets,
    compute_razer_crc,
)


class TestColorAndProtocol(unittest.TestCase):
    def test_hex_and_rgb_conversions(self):
        c = hex_to_rgb('815cff')
        self.assertEqual(c, RgbColor(129, 92, 255))
        self.assertEqual(c.hex6, '815CFF')
        self.assertEqual(c.hex_hash, '#815CFF')
        self.assertEqual(normalize_hex('  #00ff88 '), '#00FF88')
        self.assertEqual(rgb_to_hex((255, 16, 0), with_hash=False), 'FF1000')
        with self.assertRaises(ValidationError):
            hex_to_rgb('not_hex')
        with self.assertRaises(ValueError):
            RgbColor(256, 0, 0)

    def test_scale_and_interpolate(self):
        c = RgbColor(200, 100, 50)
        self.assertEqual(scale_rgb(c, 50), RgbColor(100, 50, 25))
        self.assertEqual(scale_rgb(c, 0), RgbColor(0, 0, 0))
        mid = interpolate_rgb(RgbColor(0, 0, 0), RgbColor(100, 200, 50), 0.5, smoothstep=False)
        self.assertEqual(mid, RgbColor(50, 100, 25))
        self.assertEqual(rgb_delta('#102030', '#105030'), 0x30)

    def test_clevo_brg_encoding_and_roundtrip(self):
        # G6 KF firmware expects 0xF0_BB_RR_GG (not RGB)
        self.assertEqual(encode_rgb_brg(RgbColor(255, 0, 0)), 0xF000FF00)
        self.assertEqual(encode_rgb_brg(RgbColor(0, 255, 0)), 0xF00000FF)
        self.assertEqual(encode_rgb_brg(RgbColor(0, 0, 255)), 0xF0FF0000)
        accent = RgbColor(129, 92, 255)
        payload = encode_rgb_brg(accent)
        self.assertEqual(payload, 0xF0FF815C)
        self.assertEqual(decode_rgb_brg(payload), accent)

    def test_brightness_and_safety_allowlist(self):
        self.assertEqual(encode_brightness_raw(0), 0xF4000000)
        self.assertEqual(encode_brightness_raw(255), 0xF40000FF)
        self.assertEqual(encode_brightness_pct(50), 0xF4000080)
        for safe in (CMD_MASTER_ENABLE, CMD_MASTER_DISABLE, CMD_POWER_ON, CMD_POWER_OFF, 0xF0112233, 0xF400007F):
            self.assertEqual(validate_safe_led_payload(safe), safe)
        for unsafe in (0xF1000000, 0xF4010000, 0x12345678, -1, 0x1FFFFFFFF, True):
            with self.assertRaises(CommandRejectedError):
                validate_safe_led_payload(unsafe)

    def test_specs_buffer_decoding(self):
        buf = bytearray(256)
        buf[0x0F] = KB_BACKLIGHT_TYPE_1ZONE_RGB
        buf[0x15] = 0xAA
        buf[0x16] = 0xBB
        decoded = decode_specs_buffer(bytes(buf))
        self.assertEqual(decoded['keyboard_type_code'], KB_BACKLIGHT_TYPE_1ZONE_RGB)
        self.assertEqual(decoded['keyboard_type_name'], '1-Zone RGB')

    def test_multi_vendor_hid_packet_encoders(self):
        via_pkts = build_via_lighting_set_packets(RgbColor(255, 0, 0), brightness_pct=100)
        self.assertEqual(len(via_pkts), 3)
        self.assertTrue(all(len(p) == 32 for p in via_pkts))
        self.assertEqual(via_pkts[0][:4], bytes([0x07, 0x03, 0x02, 0x01]))

        s_pkt, c_pkt, a_pkt = build_asus_aura_packets(RgbColor(200, 100, 50), brightness_pct=50)
        self.assertEqual((len(s_pkt), len(c_pkt), len(a_pkt)), (17, 17, 17))
        self.assertEqual(s_pkt[:8], bytes([0x5D, 0xB3, 0x00, 0x00, 0xEB, 100, 50, 25]))
        self.assertEqual(c_pkt[:2], b'\x5d\xb5')
        self.assertEqual(a_pkt[:2], b'\x5d\xb4')

        l_pkt = build_lenovo_legion_4zone_packet(
            [RgbColor(255, 0, 0), RgbColor(0, 255, 0), RgbColor(0, 0, 255), RgbColor(255, 255, 0)],
            brightness_pct=100,
        )
        self.assertEqual(len(l_pkt), 33)
        self.assertEqual(l_pkt[:5], bytes([0xCC, 0x16, 0x01, 0x02, 0x02]))
        self.assertEqual(list(l_pkt[5:17]), [255, 0, 0, 0, 255, 0, 0, 0, 255, 255, 255, 0])

        r_pkt = build_razer_chroma_report(0x0F, 0x02, [0x01, 0x05, 0x01, 0x00, 0x01, 10, 20, 30], transaction_id=0x1F)
        self.assertEqual(len(r_pkt), 90)
        self.assertEqual(r_pkt[89], compute_razer_crc(r_pkt))

        fx_pkt = build_dell_alienfx_color_packet(RgbColor(12, 34, 56), light_id=2)
        self.assertEqual(len(fx_pkt), 34)
        self.assertEqual(list(fx_pkt[:7]), [0x02, 0x03, 0x26, 0x02, 12, 34, 56])

        hp_buf = build_hp_omen_4zone_buffer({'Zone1': RgbColor(1, 2, 3)}, RgbColor(9, 8, 7))
        self.assertEqual(len(hp_buf), 12)
        self.assertEqual(list(hp_buf[:6]), [1, 2, 3, 9, 8, 7])


if __name__ == '__main__':
    unittest.main()
