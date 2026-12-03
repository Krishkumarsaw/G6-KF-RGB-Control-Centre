"""Validated RGB colour conversion and interpolation helpers."""

import re
from typing import Iterable, Literal, Optional, Tuple, overload

from .errors import ValidationError
from .types import RgbColor

HEX_RE = re.compile(r'^#?[0-9A-Fa-f]{6}$')


def clamp_channel(value: float | int) -> int:
    """Clamp a numeric colour channel cleanly to 0..255."""
    return max(0, min(255, int(round(float(value)))))


@overload
def normalize_hex(value: str, *, allow_none: Literal[False] = False) -> str: ...


@overload
def normalize_hex(value: Optional[str], *, allow_none: Literal[True]) -> Optional[str]: ...


def normalize_hex(value: Optional[str], *, allow_none: bool = False) -> Optional[str]:
    """Normalize a 6-digit HEX string to '#RRGGBB'; raises ValidationError on invalid input.

    With ``allow_none=True`` a missing/blank value yields ``None`` instead of raising,
    which is what callers use to mean "no colour configured".
    """
    if value is None or not str(value).strip():
        if allow_none:
            return None
    text = str(value or '').strip()
    if not HEX_RE.match(text):
        raise ValidationError(f'Colour must be a 6-digit HEX value, got {value!r}')
    return '#' + text.lstrip('#').upper()


def hex_to_rgb(value: str) -> RgbColor:
    """Parse '#RRGGBB' or 'RRGGBB' into an RgbColor."""
    clean = normalize_hex(value)
    r = int(clean[1:3], 16)
    g = int(clean[3:5], 16)
    b = int(clean[5:7], 16)
    return RgbColor(r, g, b)


def rgb_to_hex(rgb: RgbColor | Iterable[int], *, with_hash: bool = True) -> str:
    """Format an RgbColor or 3-tuple into '#RRGGBB' (or 'RRGGBB')."""
    if isinstance(rgb, RgbColor):
        hx = rgb.hex6
    else:
        vals = tuple(clamp_channel(c) for c in rgb)
        if len(vals) != 3:
            raise ValidationError(f'RGB sequence must have 3 channels, got {len(vals)}')
        hx = '%02X%02X%02X' % vals
    return ('#' + hx) if with_hash else hx


def scale_rgb(rgb: RgbColor | Tuple[int, int, int], brightness_pct: int) -> RgbColor:
    """Scale RGB channels by a 0..100% brightness percentage."""
    pct = max(0, min(100, int(brightness_pct)))
    factor = pct / 100.0
    t = rgb.as_tuple if isinstance(rgb, RgbColor) else rgb
    return RgbColor(*(clamp_channel(c * factor) for c in t))


def interpolate_rgb(
    start: RgbColor | Tuple[int, int, int],
    end: RgbColor | Tuple[int, int, int],
    ratio: float,
    *,
    smoothstep: bool = True,
) -> RgbColor:
    """Interpolate between two RGB colours with optional cubic smoothstep easing."""
    t = max(0.0, min(1.0, float(ratio)))
    if smoothstep:
        t = (t * t) * (3.0 - 2.0 * t)
    a = start.as_tuple if isinstance(start, RgbColor) else start
    b = end.as_tuple if isinstance(end, RgbColor) else end
    return RgbColor(*(clamp_channel(x + (y - x) * t) for x, y in zip(a, b)))


def rgb_delta(a: RgbColor | str | None, b: RgbColor | str | None) -> int:
    """Return max per-channel absolute difference (0..255), or 255 if either is None."""
    if a is None or b is None:
        return 255
    ca = hex_to_rgb(a) if isinstance(a, str) else a
    cb = hex_to_rgb(b) if isinstance(b, str) else b
    return max(abs(ca.r - cb.r), abs(ca.g - cb.g), abs(ca.b - cb.b))
