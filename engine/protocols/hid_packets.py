"""Documented open-source USB HID protocol packet encoders (QMK/VIA, ASUS Aura, Lenovo Legion, Razer Chroma)."""

from __future__ import annotations

import colorsys
from typing import Dict, Sequence, Tuple

from engine.core.types import RgbColor

# USB HID Vendor IDs
VID_LOGITECH = 0x046D
VID_ITE_LENOVO = 0x048D
VID_ASUS = 0x0B05
VID_STEELSERIES = 0x1038
VID_GIGABYTE = 0x1044
VID_RAZER = 0x1532
VID_MSI_SS = 0x1770
VID_DELL_ALIENWARE = 0x187C
VID_CORSAIR = 0x1B1C
VID_COOLER_MASTER = 0x2516
VID_GLORIOUS = 0x320F
VID_KEYCHRON = 0x3434
VID_QMK = 0xFEED


def rgb_to_qmk_hsv(rgb: RgbColor) -> Tuple[int, int, int]:
    """Convert 8-bit RgbColor into QMK 0..255 (Hue, Saturation, Value) tuple."""
    h, s, v = colorsys.rgb_to_hsv(rgb.r / 255.0, rgb.g / 255.0, rgb.b / 255.0)
    return (
        max(0, min(255, int(round(h * 255.0)))),
        max(0, min(255, int(round(s * 255.0)))),
        max(0, min(255, int(round(v * 255.0)))),
    )


def build_via_lighting_set_packets(
    rgb: RgbColor,
    *,
    brightness_pct: int = 100,
    effect_id: int = 1,
    channel_id: int = 0x03,
) -> list[bytes]:
    """Build 32-byte QMK VIA RawHID (UsagePage 0xFF60) packets for RGB Matrix brightness/effect/color.

    Returns 32-byte RawHID reports starting with 0x07 (id_lighting_set_value / id_custom_set_value).
    Note: Property IDs (1=brightness, 2=effect, 3=speed, 4=color HS) follow QMK VIA ChannelRGBMatrix.
    """
    h, s, v = rgb_to_qmk_hsv(rgb)
    scaled_val = max(0, min(255, int(round(v * max(0, min(100, brightness_pct)) / 100.0))))

    def _pkt(*payload: int) -> bytes:
        buf = bytearray(32)
        for idx, b in enumerate(payload[:32]):
            buf[idx] = b & 0xFF
        return bytes(buf)

    return [
        _pkt(0x07, channel_id, 0x02, effect_id),          # Mode (1 = Solid Color)
        _pkt(0x07, channel_id, 0x01, scaled_val),         # Brightness 0..255
        _pkt(0x07, channel_id, 0x04, h, s),               # Hue + Saturation
    ]


def build_asus_aura_packets(
    rgb: RgbColor,
    *,
    mode: int = 0x00,
    speed: int = 0xEB,
    brightness_pct: int = 100,
) -> Tuple[bytes, bytes, bytes]:
    """Build the 17-byte ASUS Aura 0x5D B3/B5/B4 HID feature transaction sequence.

    Reference: G-Helper / OpenRGB / rogauracore (VID 0x0B05, Report ID 0x5D).
    """
    scale = max(0.0, min(1.0, brightness_pct / 100.0))
    r = max(0, min(255, int(round(rgb.r * scale))))
    g = max(0, min(255, int(round(rgb.g * scale))))
    b = max(0, min(255, int(round(rgb.b * scale))))

    set_pkt = bytearray(17)
    set_pkt[0] = 0x5D
    set_pkt[1] = 0xB3
    set_pkt[2] = 0x00
    set_pkt[3] = mode & 0xFF
    set_pkt[4] = speed & 0xFF
    set_pkt[5] = r
    set_pkt[6] = g
    set_pkt[7] = b

    commit_pkt = bytearray(17)
    commit_pkt[0] = 0x5D
    commit_pkt[1] = 0xB5

    apply_pkt = bytearray(17)
    apply_pkt[0] = 0x5D
    apply_pkt[1] = 0xB4

    return bytes(set_pkt), bytes(commit_pkt), bytes(apply_pkt)


def build_lenovo_legion_4zone_packet(
    zones: Sequence[RgbColor],
    *,
    brightness_pct: int = 100,
    effect: int = 0x01,
    speed: int = 0x02,
) -> bytes:
    """Build 33-byte Lenovo Legion ITE 8295 4-zone packet (VID 0x048D, 0xCC 0x16 header)."""
    if len(zones) == 0:
        four = [RgbColor(0, 0, 0)] * 4
    elif len(zones) < 4:
        four = list(zones) + [zones[-1]] * (4 - len(zones))
    else:
        four = list(zones[:4])

    # ITE Legion brightness encoding: 0x01 (50% low) / 0x02 (100% high); scale RGB cleanly as well
    scale = max(0.0, min(1.0, brightness_pct / 100.0))
    hw_bright = 0x00 if brightness_pct <= 0 else (0x01 if brightness_pct <= 50 else 0x02)

    pkt = bytearray(33)
    pkt[0] = 0xCC
    pkt[1] = 0x16
    pkt[2] = effect & 0xFF
    pkt[3] = max(1, min(4, int(speed)))
    pkt[4] = hw_bright

    pos = 5
    for c in four:
        pkt[pos] = max(0, min(255, int(round(c.r * scale))))
        pkt[pos + 1] = max(0, min(255, int(round(c.g * scale))))
        pkt[pos + 2] = max(0, min(255, int(round(c.b * scale))))
        pos += 3

    return bytes(pkt)


def compute_razer_crc(report: bytes | bytearray) -> int:
    """Compute Razer 90-byte Chroma XOR checksum over byte offsets 2..87 inclusive."""
    if len(report) < 88:
        raise ValueError(f'Razer report must be at least 88 bytes, got {len(report)}')
    crc = 0
    for idx in range(2, 88):
        crc ^= report[idx]
    return crc & 0xFF


def build_razer_chroma_report(
    command_class: int,
    command_id: int,
    arguments: bytes | Sequence[int] = b'',
    *,
    transaction_id: int = 0x3F,
) -> bytes:
    """Build a standard 90-byte Razer Chroma USB HID Feature Report with valid XOR CRC."""
    pkt = bytearray(90)
    args = bytes(arguments)[:80]
    pkt[0] = 0x00  # Status: new request
    pkt[1] = transaction_id & 0xFF
    pkt[2] = 0x00  # remaining_packets_high
    pkt[3] = 0x00  # remaining_packets_low
    pkt[4] = 0x00  # protocol_type
    pkt[5] = len(args) & 0xFF
    pkt[6] = command_class & 0xFF
    pkt[7] = command_id & 0xFF
    pkt[8:8 + len(args)] = args
    pkt[88] = 0x00
    pkt[89] = compute_razer_crc(pkt)
    return bytes(pkt)


def build_dell_alienfx_color_packet(rgb: RgbColor, *, light_id: int = 0x00, report_id: int = 0x02) -> bytes:
    """Build documented 34-byte Dell AlienFX API v4 direct zone color report (EXPERIMENTAL)."""
    pkt = bytearray(34)
    pkt[0] = report_id & 0xFF
    pkt[1] = 0x03
    pkt[2] = 0x26
    pkt[3] = light_id & 0xFF
    pkt[4] = rgb.r
    pkt[5] = rgb.g
    pkt[6] = rgb.b
    return bytes(pkt)


def build_hp_omen_4zone_buffer(zones: Dict[str, RgbColor], fallback: RgbColor) -> bytes:
    """Build 12-byte (4 zones * RGB) buffer matching HP Omen zone_colors layout."""
    out = bytearray(12)
    names = ('Zone1', 'Zone2', 'Zone3', 'Zone4')
    for idx, zname in enumerate(names):
        c = zones.get(zname, fallback)
        base = idx * 3
        out[base] = c.r
        out[base + 1] = c.g
        out[base + 2] = c.b
    return bytes(out)
