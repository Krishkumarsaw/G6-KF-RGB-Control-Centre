"""Verified Gigabyte G6 KF / Clevo WMBB & SCMD 0x67 protocol encoders and safety validators."""

from typing import Dict

from engine.core.color import clamp_channel
from engine.core.errors import CommandRejectedError, ValidationError
from engine.core.types import RgbColor

# WMBB / SCMD / GCMD / CC20 method IDs verified in G6 KF BIOS FD12 DSDT
CMD_GET_SPECS = 0x0D        # CC20 -> PK0D (256-byte hardware specs buffer)
CMD_BIOS_FEATURES_1 = 0x52  # GCMD -> PSF1 (read-only BIOS features bitmask)
CMD_EXT_FEATURES = 0x60     # GCMD -> PSF4 | ((EC.RINF & 0x10) << 16)
CMD_KB_LED = 0x67           # SCMD -> keyboard RGB LED controller (EC 0xC4 / 0xCA)

ALLOWED_QUERY_METHODS = frozenset({CMD_GET_SPECS, CMD_BIOS_FEATURES_1, CMD_EXT_FEATURES})

# Verified SCMD 0x67 control payloads
CMD_MASTER_ENABLE = 0xE007F001   # FDAT=0x0C, FBUF=0x3F, FCMD=0xC4
CMD_MASTER_DISABLE = 0xE0003001  # FDAT=0x0C, FBUF=0x20, FCMD=0xC4
CMD_POWER_ON = 0x40010000        # FDAT=0x0D, FCMD=0xC4
CMD_POWER_OFF = 0x40000000       # FDAT=0x0E, FCMD=0xC4

ZONE_MAIN = 0xF0
ZONE_BRIGHTNESS = 0xF4

# Allowlisted upper byte prefixes for SCMD 0x67 writes
ALLOWED_LED_PREFIXES = frozenset({ZONE_MAIN, ZONE_BRIGHTNESS})
_EXACT_SAFE_CONTROL_PAYLOADS = frozenset({
    CMD_MASTER_ENABLE,
    CMD_MASTER_DISABLE,
    CMD_POWER_ON,
    CMD_POWER_OFF,
})

# PK0D byte 0x0F (EC.KBTP) known keyboard backlight types
KB_BACKLIGHT_TYPE_NONE = 0x00
KB_BACKLIGHT_TYPE_WHITE = 0x01
KB_BACKLIGHT_TYPE_3ZONE_RGB = 0x02
KB_BACKLIGHT_TYPE_PER_KEY = 0x03
KB_BACKLIGHT_TYPE_1ZONE_RGB = 0x06

KB_BACKLIGHT_TYPE_NAMES = {
    KB_BACKLIGHT_TYPE_NONE: 'No Backlight',
    KB_BACKLIGHT_TYPE_WHITE: 'Single-Colour White',
    KB_BACKLIGHT_TYPE_3ZONE_RGB: '3-Zone RGB',
    KB_BACKLIGHT_TYPE_PER_KEY: 'Per-Key RGB',
    KB_BACKLIGHT_TYPE_1ZONE_RGB: '1-Zone RGB',
}


def encode_rgb_brg(rgb: RgbColor) -> int:
    """Encode RgbColor into verified G6 KF SCMD 0x67 uint32 payload: 0xF0BBRRGG.

    Note: Hardware expects (B << 16) | (R << 8) | G, not RGB.
    """
    if not isinstance(rgb, RgbColor):
        raise ValidationError(f'Expected RgbColor, got {type(rgb).__name__}')
    return (ZONE_MAIN << 24) | ((rgb.b & 0xFF) << 16) | ((rgb.r & 0xFF) << 8) | (rgb.g & 0xFF)


def decode_rgb_brg(payload: int) -> RgbColor:
    """Decode a 0xF0BBRRGG uint32 payload back into an RgbColor."""
    b = (payload >> 16) & 0xFF
    r = (payload >> 8) & 0xFF
    g = payload & 0xFF
    return RgbColor(r=r, g=g, b=b)


def encode_brightness_raw(level: int) -> int:
    """Encode raw 0..255 brightness into SCMD 0x67 payload 0xF40000xx."""
    lvl = clamp_channel(level)
    return (ZONE_BRIGHTNESS << 24) | lvl


def encode_brightness_pct(percent: int) -> int:
    """Scale 0..100% brightness to 0..255 and encode as 0xF40000xx."""
    if isinstance(percent, bool) or not isinstance(percent, (int, float)):
        raise ValidationError(f'Brightness must be numeric 0..100, got {percent!r}')
    pct = max(0, min(100, int(round(percent))))
    raw = int(round(pct * 255.0 / 100.0))
    return encode_brightness_raw(raw)


def validate_safe_led_payload(payload: int) -> int:
    """Enforce allowlist of verified G6 KF SCMD 0x67 LED commands before hardware dispatch."""
    if isinstance(payload, bool) or not isinstance(payload, int):
        raise CommandRejectedError(f'LED payload must be an integer, got {payload!r}')
    u32 = payload & 0xFFFFFFFF
    if u32 != payload:
        raise CommandRejectedError(f'LED payload out of 32-bit unsigned range: {payload!r}')
    if u32 in _EXACT_SAFE_CONTROL_PAYLOADS:
        return u32
    prefix = (u32 >> 24) & 0xFF
    if prefix == ZONE_MAIN:
        return u32
    if prefix == ZONE_BRIGHTNESS and (u32 & 0x00FFFF00) == 0:
        return u32
    raise CommandRejectedError(
        f'Blocked unverified or unsafe SCMD 0x67 payload: 0x{u32:08X}'
    )


def decode_specs_buffer(raw: bytes) -> Dict[str, object]:
    """Parse key capability fields from a PK0D (method 0x0D) 256-byte specs buffer."""
    data = bytes(raw or b'')
    kbtp = data[0x0F] if len(data) > 0x0F else None
    return {
        'raw_length': len(data),
        'keyboard_type_code': kbtp,
        'keyboard_type_name': KB_BACKLIGHT_TYPE_NAMES.get(kbtp, f'Unknown (0x{kbtp:02X})') if kbtp is not None else 'Unknown',
        'mirror_rgb': (data[2], data[3], data[4]) if len(data) > 4 else None,
        'mirror_brightness': data[0x0B] if len(data) > 0x0B else None,
    }
