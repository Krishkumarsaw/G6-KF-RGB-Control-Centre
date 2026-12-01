"""Anti-aliased hue/saturation colour wheel image (Pillow only, no Tk)."""
import colorsys
import math

from PIL import Image

_CACHE = {}


def make_wheel_image(size, supersample=2):
    """Return an RGBA wheel of `size` px: angle = hue, radius = saturation, transparent outside the disc."""
    key = (int(size), int(supersample))
    if key in _CACHE:
        return _CACHE[key].copy()
    big = key[0] * key[1]
    radius = big / 2.0
    pixels = []
    for y in range(big):
        dy = y + 0.5 - radius
        for x in range(big):
            dx = x + 0.5 - radius
            distance = math.sqrt(dx * dx + dy * dy)
            if distance > radius - 0.5:
                pixels.append((0, 0, 0, 0))
                continue
            hue = (math.degrees(math.atan2(dy, dx)) / 360.0) % 1.0
            red, green, blue = colorsys.hsv_to_rgb(hue, min(1.0, distance / radius), 1.0)
            pixels.append((int(red * 255), int(green * 255), int(blue * 255), 255))
    image = Image.new('RGBA', (big, big))
    image.putdata(pixels)
    if supersample > 1:
        resample = getattr(Image, 'Resampling', Image).LANCZOS
        image = image.resize((key[0], key[0]), resample)
    _CACHE[key] = image
    return image.copy()


def hsv_at(x, y, size):
    """Hue/saturation (0..1) for a click at (x, y) on a wheel of `size` px; saturation is clamped to the rim."""
    radius = size / 2.0
    dx, dy = x - radius, y - radius
    distance = min(math.sqrt(dx * dx + dy * dy), radius - 1)
    hue = (math.degrees(math.atan2(dy, dx)) / 360.0) % 1.0
    return hue, max(0.0, distance / radius)


def wheel_position(hue, saturation, size, margin=3):
    """Pixel position of the pointer for the given hue/saturation."""
    radius = size / 2.0 - margin
    angle = hue * 2 * math.pi
    return size / 2.0 + math.cos(angle) * radius * saturation, size / 2.0 + math.sin(angle) * radius * saturation


