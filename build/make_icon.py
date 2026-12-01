"""Generates the official RGB Wave (#5) application icon (assets/g6kf_icon.ico + PNG previews).

Uses the official G6 RGB Wave reference artwork (assets/g6kf_icon_source.jpg), crops tightly to the
rounded-square neon rim with zero outer margins or reflection clutter, applies an anti-aliased rounded
alpha mask, and exports a canonical Windows multi-resolution ICO:
  * 16, 20, 24, 32, 40, 48, 64, 128 px -> 32-bit BGRA DIB (BMP) frames for Tk & all Win32 icon APIs
  * 256 px -> PNG-encoded frame for Explorer / high-DPI taskbar / shortcuts

Run:  python make_icon.py          (writes into ./assets)
"""
import ctypes
import io
import os
import struct
import sys

from PIL import Image, ImageDraw, ImageEnhance, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__))
OUT = os.path.join(HERE, 'assets') if os.path.isdir(os.path.join(HERE, 'assets')) else os.path.join(os.path.dirname(HERE), 'assets')
SOURCE = os.path.join(OUT, 'g6kf_icon_source.jpg')
ICO_SIZES = (16, 20, 24, 32, 40, 48, 64, 128, 256)
CROP_BOX = (58, 55, 966, 953)   # exact outer rim of the rounded-square tile (no black margins or floor reflection)
RADIUS_FRAC = 0.245
RESAMPLE = getattr(Image, 'Resampling', Image).LANCZOS
_BASE_TILE = None


def _base_tile():
    """Load, tightly crop, square and alpha-mask the official RGB Wave reference artwork once."""
    global _BASE_TILE
    if _BASE_TILE is not None:
        return _BASE_TILE
    if not os.path.exists(SOURCE):
        raise FileNotFoundError(f'Missing icon reference asset: {SOURCE}')
    with Image.open(SOURCE) as src:
        tile = src.convert('RGBA').crop(CROP_BOX).resize((1024, 1024), RESAMPLE)
    # 2x supersampled rounded-square alpha mask matching the neon border curvature
    mask = Image.new('L', (2048, 2048), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, 2047, 2047), radius=int(round(2048 * RADIUS_FRAC)), fill=255)
    tile.putalpha(mask.resize((1024, 1024), RESAMPLE))
    _BASE_TILE = tile
    return _BASE_TILE


def render(size):
    """Render one crisp icon frame at `size` px with size-tuned sharpening for small taskbar/titlebar sizes."""
    frame = _base_tile().resize((size, size), RESAMPLE)
    if size <= 48:
        rgb = frame.convert('RGB').filter(
            ImageFilter.UnsharpMask(radius=1.0, percent=140 if size <= 24 else 110, threshold=3)
        )
        rgb = ImageEnhance.Contrast(rgb).enhance(1.12 if size <= 24 else 1.06)
        r, g, b = rgb.split()
        frame = Image.merge('RGBA', (r, g, b, frame.getchannel('A')))
    return frame


def _encode_dib(image):
    """Encode a square RGBA image as a 32-bit BGRA Windows ICO DIB (BITMAPINFOHEADER + XOR + 1bpp AND mask)."""
    w, h = image.size
    rgba = image.convert('RGBA')
    # Bottom-up BGRA XOR mask
    flipped = rgba.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
    xor_bytes = flipped.tobytes('raw', 'BGRA')
    # Bottom-up 1-bpp AND mask (DWORD-aligned rows)
    row_stride = ((w + 31) // 32) * 4
    and_buf = bytearray(row_stride * h)
    alpha = flipped.getchannel('A').tobytes()
    for y in range(h):
        row_off = y * row_stride
        src_off = y * w
        for x in range(w):
            if alpha[src_off + x] < 128:
                and_buf[row_off + (x >> 3)] |= 0x80 >> (x & 7)
    header = struct.pack('<IIIHHIIIIII', 40, w, h * 2, 1, 32, 0, len(xor_bytes) + len(and_buf), 0, 0, 0, 0)
    return header + xor_bytes + bytes(and_buf)


def _encode_png(image):
    buf = io.BytesIO()
    image.convert('RGBA').save(buf, format='PNG')
    return buf.getvalue()


def _write_canonical_ico(ico_path, frames):
    """Write a canonical Windows ICO: 32-bit DIB for 16..128 px, PNG for 256 px."""
    ordered = [s for s in ICO_SIZES if s in frames]
    payloads = [(_encode_png(frames[s]) if s >= 256 else _encode_dib(frames[s])) for s in ordered]
    offset = 6 + 16 * len(ordered)
    dir_entries = []
    for size, data in zip(ordered, payloads):
        dim = 0 if size >= 256 else size
        dir_entries.append(struct.pack('<BBBBHHII', dim, dim, 0, 0, 1, 32, len(data), offset))
        offset += len(data)
    with open(ico_path, 'wb') as f:
        f.write(struct.pack('<HHH', 0, 1, len(ordered)))
        for entry in dir_entries:
            f.write(entry)
        for data in payloads:
            f.write(data)


def _notify_shell_icon_cache():
    """Ask Windows Explorer to refresh cached executable/shortcut icons after rebuild."""
    if os.name != 'nt':
        return
    try:
        ctypes.windll.shell32.SHChangeNotify(0x08000000, 0x0000, None, None)
    except Exception:
        pass


def build(out_dir=OUT):
    os.makedirs(out_dir, exist_ok=True)
    frames = {s: render(s) for s in ICO_SIZES}
    ico = os.path.join(out_dir, 'g6kf_icon.ico')
    _write_canonical_ico(ico, frames)
    frames[256].save(os.path.join(out_dir, 'g6kf_icon_256.png'))
    frames[64].save(os.path.join(out_dir, 'g6kf_icon_64.png'))
    _notify_shell_icon_cache()
    return ico, frames


if __name__ == '__main__':
    path, _ = build(sys.argv[1] if len(sys.argv) > 1 else OUT)
    print('wrote', path, os.path.getsize(path), 'bytes')
