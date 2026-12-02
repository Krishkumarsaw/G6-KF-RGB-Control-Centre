"""Cached 3D mesh renderer for the live keyboard preview.

Pipeline (Pillow only, so the EXE stays small):
  * build (once per preview size): a real 3D model - chassis with bevelled frame and recessed deck, plus one
    multi-ring rounded keycap per key (tapered walls, bevelled shoulder, dished top) - is projected through a
    three-quarter perspective camera and shaded per face (Lambert + hemisphere ambient + Blinn-Phong highlight)
    with painter's algorithm at 2-3x supersampling. Legends are rendered flat and perspective-warped onto each
    keycap top. Contact shadows, material grain and edge highlights are baked into the static image.
  * the same pass produces light-emission masks: a tight, bright band along every key base and gap, a medium
    spill, a wide diffuse glow over the deck and chassis, a soft halo on the surrounding surface, and a gradient up
    the keycap sides / bevels (brightest at the base).  Keycaps occlude the glow, so it reads as coming from below.
  * per frame (animations): only the masks are tone-mapped with the current colour and added to the cached image.

The glow boost is purely visual: the preview never touches hardware brightness or any saved setting.
"""

from __future__ import annotations
import math
import os
import threading
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

try:  # ImageTk needs tkinter; the headless render helpers below work without it
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

KEY_ROWS = ((('ESC', 1.2), ('F1', 1), ('F2', 1), ('F3', 1), ('F4', 1), ('F5', 1), ('F6', 1), ('F7', 1), ('F8', 1), ('F9', 1), ('F10', 1), ('F11', 1), ('F12', 1), ('DEL', 1.2)), (('~', 1), ('1', 1), ('2', 1), ('3', 1), ('4', 1), ('5', 1), ('6', 1), ('7', 1), ('8', 1), ('9', 1), ('0', 1), ('-', 1), ('=', 1), ('⌫', 1.6)), (('TAB', 1.5), ('Q', 1), ('W', 1), ('E', 1), ('R', 1), ('T', 1), ('Y', 1), ('U', 1), ('I', 1), ('O', 1), ('P', 1), ('[', 1), (']', 1), ('\\', 1.5)), (('CAPS', 1.8), ('A', 1), ('S', 1), ('D', 1), ('F', 1), ('G', 1), ('H', 1), ('J', 1), ('K', 1), ('L', 1), (';', 1), ("'", 1), ('ENTER', 1.8)), (('SHIFT', 2.3), ('Z', 1), ('X', 1), ('C', 1), ('V', 1), ('B', 1), ('N', 1), ('M', 1), (',', 1), ('.', 1), ('/', 1), ('SHIFT', 2.1)), (('CTRL', 1.35), ('FN', 1), ('WIN', 1), ('ALT', 1.2), ('SPACE', 5.5), ('ALT', 1.2), ('←', 1), ('↓', 1), ('↑', 1), ('→', 1.2)))
BOARD_WIDTH = 16.55
BOARD_DEPTH = 7.0
_MODEL = None
ROW_STARTS = (0.34, 1.28, 2.22, 3.16, 4.1, 5.04)

DECK_Z = 0.655            # top of the key plate the keycaps stand on
CAMERA_ELEVATION = 41.0   # degrees above the desk
CAMERA_YAW = -13.0        # degrees: three-quarter view from the front-left
CAMERA_FOCAL = 30.0
LIGHT_DIR = (-0.50, 0.28, 0.82)     # key light: above, from the left
VIEW_DIR = (0.05, 0.62, 0.78)
HEMI = 0.30

# Keycap profile, bottom to top: (height above deck, shrink of width/depth, corner radius)
KEY_PROFILE = ((0.0, -0.045, 0.105), (0.012, 0.0, 0.112), (0.085, 0.018, 0.118), (0.165, 0.045, 0.124), (0.235, 0.090, 0.132), (0.282, 0.150, 0.150), (0.298, 0.190, 0.165))
# Emission that leaks onto each wall band of a keycap (0-255), bright at the base and fading upwards
KEY_GLOW = (255, 215, 130, 62, 26, 8)
DISH_DEPTH = 0.013


def _rounded_ring(cx, cy, z, width, depth, radius, steps=2):
    """Return a rounded-rectangle ring in the keyboard's XY plane (counter-clockwise seen from above)."""
    radius = max(0.001, min(radius, (width * 0.49), (depth * 0.49)))
    corners = ((((cx + (width / 2)) - radius), ((cy - (depth / 2)) + radius), -90), (((cx + (width / 2)) - radius), ((cy + (depth / 2)) - radius), 0), (((cx - (width / 2)) + radius), ((cy + (depth / 2)) - radius), 90), (((cx - (width / 2)) + radius), ((cy - (depth / 2)) + radius), 180))
    points = []
    for x, y, start in corners:
        for step in range((steps + 1)):
            angle = math.radians((start + ((90 * step) / steps)))
            points.append(((x + (radius * math.cos(angle))), (y + (radius * math.sin(angle))), z))
    return points


def _cross(a, b):
    return (((a[1] * b[2]) - (a[2] * b[1])), ((a[2] * b[0]) - (a[0] * b[2])), ((a[0] * b[1]) - (a[1] * b[0])))


def _sub(a, b):
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _unit(v):
    length = (math.sqrt(sum(((x * x) for x in v))) or 1.0)
    return tuple(((x / length) for x in v))


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _rgb(value):
    return tuple((int(value[i:(i + 2)], 16) for i in (1, 3, 5)))


_L = _unit(LIGHT_DIR)
_V = _unit(VIEW_DIR)
_H = _unit((_L[0] + _V[0], _L[1] + _V[1], _L[2] + _V[2]))


def _shade(color, normal, gloss=0.35, power=26, fill=1.0):
    """Lambert + hemisphere ambient + Blinn-Phong highlight; `color` is an (r,g,b) tuple, result an int tuple."""
    diffuse = max(0.0, _dot(normal, _L))
    ambient = (1.0 - HEMI) + HEMI * normal[2]
    level = ambient * 0.52 + diffuse * 0.78 * fill
    spec = (max(0.0, _dot(normal, _H)) ** power) * gloss
    return tuple(max(0, min(255, int(round(c * level + 255 * spec)))) for c in color)


def _solve(matrix, vector):
    """Gaussian elimination for the small 8x8 perspective systems."""
    n = len(vector)
    rows = [list(matrix[i]) + [vector[i]] for i in range(n)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(rows[r][col]))
        rows[col], rows[pivot] = rows[pivot], rows[col]
        if abs(rows[col][col]) < 1e-12:
            return None
        for r in range(n):
            if r != col:
                factor = rows[r][col] / rows[col][col]
                for c in range(col, n + 1):
                    rows[r][c] -= factor * rows[col][c]
    return [rows[i][n] / rows[i][i] for i in range(n)]


def _perspective_coeffs(dst, src):
    """Coefficients for Image.transform(PERSPECTIVE): output pixel (dst corners) -> source pixel (src corners)."""
    matrix, vector = [], []
    for (x, y), (u, v) in zip(dst, src):
        matrix.append([x, y, 1, 0, 0, 0, -u * x, -u * y])
        vector.append(u)
        matrix.append([0, 0, 0, x, y, 1, -v * x, -v * y])
        vector.append(v)
    return _solve(matrix, vector)


class Keyboard3DRenderer:
    """One canvas-local scene: a cached photoreal assembly plus cheap per-frame RGB light compositing."""

    def __init__(self, canvas):
        self.canvas = canvas
        self.size = None
        self.base = None            # RGBA, fully shaded, unlit
        self.near_mask = None       # L: bright emission at key bases, gaps, keycap sides
        self.far_mask = None        # L: diffuse glow across the deck and chassis, plus halo outside
        self.halo_mask = None       # L: faint glow on the surface around the keyboard
        self.key_mask = None
        self.photo = None
        self.image_id = None
        self.last_state = None
        self._font_cache = {}
        self._cam = {}
        self.async_build = False    # True: size changes are built on a worker thread (UI never blocks)
        self.on_ready = None        # callback(renderer) on the UI thread when a background build was installed
        self._worker = None
        self._result = None
        self._wanted = None
        self._poll_job = None
        self._photo_size = None
        self._lock = threading.Lock()

    # ------------------------------------------------------------------ camera
    def _camera(self, point):
        cached = self._cam.get(point)
        if cached is not None:
            return cached
        x, y, z = point
        elevation = math.radians(CAMERA_ELEVATION)
        yaw = math.radians(CAMERA_YAW)
        relative_y = (y - (BOARD_DEPTH / 2))
        cx = ((x * math.cos(yaw)) - (relative_y * math.sin(yaw)))
        cy = ((x * math.sin(yaw)) + (relative_y * math.cos(yaw)))
        depth = ((cy * math.cos(elevation)) + (z * math.sin(elevation)))
        vertical = ((z * math.cos(elevation)) - (cy * math.sin(elevation)))
        scale = (CAMERA_FOCAL / max(4.0, (CAMERA_FOCAL - depth)))
        result = ((cx * scale), ((-vertical) * scale), depth)
        self._cam[point] = result
        return result

    def _font(self, size, bold=True):
        size = max(7, int(size))
        key = (size, bold)
        if key not in self._font_cache:
            windir = os.environ.get('WINDIR', 'C:\\Windows')
            names = (os.path.join(windir, 'Fonts', 'segoeuib.ttf' if bold else 'segoeui.ttf'), 'DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', 'arialbd.ttf' if bold else 'arial.ttf')
            font = None
            for path in names:
                try:
                    font = ImageFont.truetype(path, size)
                except OSError:
                    continue
                break
            if font is None:
                try:
                    font = ImageFont.load_default(size)
                except TypeError:  # very old Pillow
                    font = ImageFont.load_default()
            self._font_cache[key] = font
        return self._font_cache[key]

    # ------------------------------------------------------------------ geometry
    def _prism_faces(self, cx, cy, layers, materials, roles, glows, gloss):
        """Return (visible-candidate faces) of a stack of rounded rings: bands plus a top polygon."""
        rings = [_rounded_ring(cx, cy, z, w, d, r, steps=2) for z, w, d, r in layers]
        count = len(rings[0])
        faces = []
        for band in range(len(rings) - 1):
            low, high = rings[band], rings[band + 1]
            for i in range(count):
                j = (i + 1) % count
                quad = [low[i], low[j], high[j], high[i]]
                n = _cross(_sub(quad[1], quad[0]), _sub(quad[3], quad[0]))
                mid = (sum(p[0] for p in quad) / 4 - cx, sum(p[1] for p in quad) / 4 - cy, 0.0)
                if n[0] * mid[0] + n[1] * mid[1] < 0:
                    quad.reverse()
                    n = (-n[0], -n[1], -n[2])
                faces.append((quad, _unit(n), materials[band], roles[band], glows[band], gloss[band]))
        top = list(rings[-1])
        faces.append((top, (0.0, 0.0, 1.0), materials[-1], 'top', glows[-1], gloss[-1]))
        return faces

    def _make_model(self):
        global _MODEL
        if _MODEL is None:      # the geometry never depends on the preview size, so build it once per process
            _MODEL = self._make_model_uncached()
        return _MODEL

    def _make_model_uncached(self):
        body, keys, specs, points = [], [], [], []
        cy0 = BOARD_DEPTH / 2
        # --- chassis: skirt, bevelled shoulder, frame top and recessed key deck
        layers = ((0.0, BOARD_WIDTH - 0.30, BOARD_DEPTH - 0.30, 0.32), (0.06, BOARD_WIDTH - 0.04, BOARD_DEPTH - 0.04, 0.38), (0.12, BOARD_WIDTH, BOARD_DEPTH, 0.40),
                  (0.58, BOARD_WIDTH, BOARD_DEPTH, 0.40), (0.69, BOARD_WIDTH - 0.07, BOARD_DEPTH - 0.07, 0.385), (0.735, BOARD_WIDTH - 0.17, BOARD_DEPTH - 0.17, 0.36), (0.745, BOARD_WIDTH - 0.34, BOARD_DEPTH - 0.34, 0.33))
        mats = ((14, 17, 22), (24, 28, 36), (21, 25, 32), (21, 25, 32), (44, 50, 62), (36, 41, 51), (30, 34, 43))
        roles = ('side',) * 6 + ('top',)
        glows = (0, 0, 0, 0, 0, 0, 0)
        gloss = (0.05, 0.12, 0.08, 0.08, 0.30, 0.22, 0.10)
        body.extend(self._prism_faces(0, cy0, layers, mats, roles[:7], glows, gloss))
        # recess wall and deck floor
        outer = _rounded_ring(0, cy0, 0.745, BOARD_WIDTH - 0.50, BOARD_DEPTH - 0.50, 0.30, steps=2)
        floor = _rounded_ring(0, cy0, DECK_Z, BOARD_WIDTH - 0.78, BOARD_DEPTH - 0.78, 0.25, steps=2)
        for i in range(len(outer)):
            j = (i + 1) % len(outer)
            quad = [floor[i], floor[j], outer[j], outer[i]]
            n = _cross(_sub(quad[1], quad[0]), _sub(quad[3], quad[0]))
            mid = (sum(p[0] for p in quad) / 4, sum(p[1] for p in quad) / 4 - cy0, 0.0)
            if n[0] * mid[0] + n[1] * mid[1] > 0:       # recess walls face the centre
                quad.reverse()
                n = (-n[0], -n[1], -n[2])
            body.append((quad, _unit(n), (11, 13, 18), 'recess', 70, 0.10))
        body.append((list(floor), (0.0, 0.0, 1.0), (6, 8, 11), 'floor', 0, 0.02))
        # --- keycaps
        for row_index, row in enumerate(KEY_ROWS):
            total = sum(width for _, width in row)
            cursor = (16.2 - total) / 2
            for label, unit in row:
                key_w = max(0.45, unit * 0.88)
                key_d = 0.58 if row_index == 0 else 0.72
                key_cx = cursor + unit / 2 - 8.1
                key_cy = ROW_STARTS[row_index] + key_d / 2
                rings = tuple((DECK_Z + h, key_w - s, key_d - s, r) for h, s, r in KEY_PROFILE)
                wall = (22, 25, 32)
                cap = (33, 37, 46)
                mats = ((10, 12, 16), (18, 20, 26), wall, wall, (28, 31, 39), cap, cap)
                roles_k = ('foot', 'wall', 'wall', 'wall', 'wall', 'shoulder', 'top')
                glows_k = KEY_GLOW + (0,)
                gloss_k = (0.05, 0.10, 0.14, 0.18, 0.30, 0.42, 0.34)
                faces = self._prism_faces(key_cx, key_cy, rings, mats, roles_k, glows_k, gloss_k)
                # dished top: replace the flat top polygon by an outer rim, sloping inner wall and a lower centre
                top_ring = rings[-1]
                faces.pop()
                dish = (top_ring[0] - DISH_DEPTH, top_ring[1] - 0.17, top_ring[2] - 0.17, 0.14)
                dish_layers = (top_ring, dish)
                for quad, n, m, role, glow, gl in self._prism_faces(key_cx, key_cy, dish_layers, (cap, cap), ('shoulder', 'top'), (8, 0), (0.45, 0.45)):
                    if role != 'top':
                        faces.append((quad, n, cap, 'dish', 5, 0.38))
                    else:
                        faces.append((quad, n, cap, 'top', 0, 0.40))
                keys.extend(faces)
                specs.append((label, key_cx, key_cy, key_w, key_d, top_ring[0], top_ring[1], top_ring[2]))
                cursor += unit
        for quad, *_rest in body + keys:
            points.extend(quad)
        for x in (-BOARD_WIDTH / 2, BOARD_WIDTH / 2):
            for y in (0, BOARD_DEPTH):
                points.append((x, y, -0.05))
        return body, keys, specs, points

    def _fit(self, points, width, height):
        projected = [self._camera(p) for p in points]
        min_x = min(p[0] for p in projected)
        max_x = max(p[0] for p in projected)
        min_y = min(p[1] for p in projected)
        max_y = max(p[1] for p in projected)
        pad_x = max(14, width * 0.045)
        pad_y = max(10, height * 0.075)
        scale = min((width - 2 * pad_x) / max(0.01, max_x - min_x), (height - 2 * pad_y) / max(0.01, max_y - min_y))
        ox = ((width - (max_x - min_x) * scale) / 2) - min_x * scale
        oy = ((height - (max_y - min_y) * scale) / 2) - min_y * scale
        return scale, ox, oy

    # ------------------------------------------------------------------ rasterising
    def _raster(self, faces, project, ss, color_draw, mask_draw, reference_sign):
        painter = []
        for quad, normal, material, role, glow, gloss in faces:
            screen = [project(p) for p in quad]
            area = 0.0
            for k in range(len(screen)):
                x0, y0, _ = screen[k]
                x1, y1, _ = screen[(k + 1) % len(screen)]
                area += x0 * y1 - x1 * y0
            if area * reference_sign <= 0 and role not in ('floor', 'recess'):
                continue            # back face
            depth = sum(p[2] for p in screen) / len(screen)
            painter.append((depth, screen, normal, material, role, glow, gloss))
        painter.sort(key=lambda item: item[0])
        for _depth, screen, normal, material, role, glow, gloss in painter:
            coords = [(round(p[0] * ss), round(p[1] * ss)) for p in screen]
            if role == 'wall':
                color = _shade(material, normal, gloss, 14, 0.95)
            elif role in ('shoulder', 'dish'):
                color = _shade(material, normal, gloss, 22, 1.05)
            elif role == 'top':
                color = _shade(material, normal, gloss, 30, 1.0)
            elif role == 'floor':
                color = material
            else:
                color = _shade(material, normal, gloss, 18, 0.9)
            if color_draw is not None:
                color_draw.polygon(coords, fill=color + (255,))
            if mask_draw is not None:
                mask_draw.polygon(coords, fill=int(glow))

    def _legend_tile(self, label, width_px, height_px):
        """Flat legend (L mask) for one key, drawn upright in the key's own plane."""
        tile = Image.new('L', (max(8, width_px), max(8, height_px)), 0)
        draw = ImageDraw.Draw(tile)
        w, h = tile.size
        cx, cy = w / 2.0, h / 2.0
        arrows = {'←': ((-1, 0),), '→': ((1, 0),), '↑': ((0, -1),), '↓': ((0, 1),)}
        if label in arrows or label == '⌫':
            size = min(w, h) * 0.20
            if label == '⌫':
                dx, dy = -1, 0
                draw.line((cx - size * 1.7, cy, cx + size * 1.5, cy), fill=255, width=max(2, round(h * 0.07)))
                label = '←'
            else:
                dx, dy = arrows[label][0]
            tip = (cx + dx * size * (1.7 if label == '←' and dx else 1.1) if dx else cx, cy + dy * size * 1.1 if dy else cy)
            if label == '←' and dx:
                tip = (cx - size * 1.7, cy)
            px, py = -dy, dx
            base = (tip[0] - dx * size * 1.5, tip[1] - dy * size * 1.5)
            draw.polygon([tip, (base[0] + px * size * 0.95, base[1] + py * size * 0.95), (base[0] - px * size * 0.95, base[1] - py * size * 0.95)], fill=255)
            return tile
        size = int(h * (0.50 if len(label) == 1 else 0.36))
        font = self._font(size)
        while size > 6:
            box = draw.textbbox((0, 0), label, font=font)
            if box[2] - box[0] <= w * 0.82:
                break
            size -= 1
            font = self._font(size)
        box = draw.textbbox((0, 0), label, font=font)
        draw.text((cx - (box[2] + box[0]) / 2.0, cy - (box[3] + box[1]) / 2.0), label, font=font, fill=255)
        return tile

    def _paste_legends(self, image, specs, project, ss, scale):
        for label, cx, cy, key_w, key_d, top_z, top_w, top_d in specs:
            z = top_z - DISH_DEPTH * 0.6
            half_w, half_d = top_w * 0.5, top_d * 0.5
            corners = [project((cx - half_w, cy - half_d, z)), project((cx + half_w, cy - half_d, z)), project((cx + half_w, cy + half_d, z)), project((cx - half_w, cy + half_d, z))]
            dst = [(p[0] * ss, p[1] * ss) for p in corners]
            min_x, max_x = int(min(p[0] for p in dst)) - 2, int(max(p[0] for p in dst)) + 3
            min_y, max_y = int(min(p[1] for p in dst)) - 2, int(max(p[1] for p in dst)) + 3
            tile_w, tile_h = max(16, int(top_w * scale * ss * 1.4)), max(10, int(top_d * scale * ss * 1.4))
            tile = self._legend_tile(label, tile_w, tile_h)
            local = [(x - min_x, y - min_y) for x, y in dst]
            coeffs = _perspective_coeffs(local, [(0, 0), (tile_w, 0), (tile_w, tile_h), (0, tile_h)])
            if coeffs is None:
                continue
            mask = tile.transform((max_x - min_x, max_y - min_y), Image.PERSPECTIVE, coeffs, Image.BICUBIC)
            mask = mask.point(lambda v: int(v * 0.86))
            image.paste((214, 219, 229, 255), (min_x, min_y), mask)

    def _build(self, width, height):
        """Synchronous build + install (tests, screenshots, the blocking fallback)."""
        self._install(self._compute(width, height))

    def _compute(self, width, height):
        """Pure computation: touches no Tk object and no shared renderer state except the private caches,
        so it can run on a worker thread; the result is installed atomically by _install()."""
        ss = 3 if width * height <= 560_000 else 2
        self._cam = {}
        body, keys, specs, points = self._make_model()
        fit = self._fit(points, width, height)
        fscale, ox, oy = fit

        def project(p):
            x, y, depth = self._camera(p)
            return (x * fscale + ox, y * fscale + oy, depth)

        # which screen winding is "front facing"? take a counter-clockwise triangle seen from above.
        tri = [project((0, 0, 0)), project((1, 0, 0)), project((0, 1, 0))]
        reference = ((tri[1][0] - tri[0][0]) * (tri[2][1] - tri[0][1]) - (tri[2][0] - tri[0][0]) * (tri[1][1] - tri[0][1]))
        reference_sign = 1.0 if reference > 0 else -1.0
        sw, sh = width * ss, height * ss
        resample = getattr(Image, 'Resampling', Image).LANCZOS

        # --- soft ground shadow under the whole board
        shadow = Image.new('L', (sw, sh), 0)
        ground = [project((x, y, -0.05)) for x, y in ((-BOARD_WIDTH / 2, 0), (BOARD_WIDTH / 2, 0), (BOARD_WIDTH / 2, BOARD_DEPTH), (-BOARD_WIDTH / 2, BOARD_DEPTH))]
        ImageDraw.Draw(shadow).polygon([(round(p[0] * ss + 2 * ss), round(p[1] * ss + 5 * ss)) for p in ground], fill=210)
        shadow = shadow.filter(ImageFilter.GaussianBlur(9 * ss))
        base_hi = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
        base_hi.putalpha(shadow)

        # --- chassis (no glow bookkeeping needed except the recess wall)
        recess_mask = Image.new('L', (sw, sh), 0)
        self._raster(body, project, ss, ImageDraw.Draw(base_hi), ImageDraw.Draw(recess_mask), reference_sign)
        chassis_alpha = Image.new('L', (sw, sh), 0)
        board_outline = [project(p) for p in _rounded_ring(0, BOARD_DEPTH / 2, 0.745, BOARD_WIDTH, BOARD_DEPTH, 0.40, steps=4)] + [project(p) for p in _rounded_ring(0, BOARD_DEPTH / 2, 0.0, BOARD_WIDTH, BOARD_DEPTH, 0.40, steps=4)]
        hull = _convex_hull([(p[0] * ss, p[1] * ss) for p in board_outline])
        ImageDraw.Draw(chassis_alpha).polygon(hull, fill=255)

        # --- contact shadows of the keycaps on the deck (soft ambient occlusion, light from the left)
        ao = Image.new('L', (sw, sh), 0)
        ao_draw = ImageDraw.Draw(ao)
        for label, cx, cy, key_w, key_d, top_z, top_w, top_d in specs:
            ring = _rounded_ring(cx + 0.05, cy + 0.07, DECK_Z + 0.004, key_w + 0.10, key_d + 0.10, 0.13, steps=2)
            ao_draw.polygon([(round(project(p)[0] * ss), round(project(p)[1] * ss)) for p in ring], fill=225)
        ao = ao.filter(ImageFilter.GaussianBlur(max(1.0, 0.07 * fscale * ss)))
        ao_rgba = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
        ao_rgba.putalpha(ao.point(lambda v: int(v * 0.8)))
        base_hi = Image.alpha_composite(base_hi, ao_rgba)

        # --- keycaps (colour + light-leak mask in the same depth order)
        keys_hi = Image.new('RGBA', (sw, sh), (0, 0, 0, 0))
        side_mask = Image.new('L', (sw, sh), 0)
        self._raster(keys, project, ss, ImageDraw.Draw(keys_hi), ImageDraw.Draw(side_mask), reference_sign)
        self._paste_legends(keys_hi, specs, project, ss, fscale)

        # --- emission masks, built from the key footprints at deck level
        def footprint(cx, cy, w, d, grow, radius):
            ring = _rounded_ring(cx, cy, DECK_Z + 0.004, w + grow, d + grow, radius, steps=2)
            return [(round(project(p)[0] * ss), round(project(p)[1] * ss)) for p in ring]

        def band(grow, radius):
            layer = Image.new('L', (sw, sh), 0)
            draw = ImageDraw.Draw(layer)
            for label, cx, cy, key_w, key_d, *_ in specs:
                draw.polygon(footprint(cx, cy, key_w, key_d, grow, radius), fill=255)
            for label, cx, cy, key_w, key_d, *_ in specs:
                draw.polygon(footprint(cx, cy, key_w, key_d, 0.02, 0.10), fill=0)
            return layer

        def shrink(layer):
            return layer.resize((width, height), resample)

        px_unit = fscale
        core = shrink(band(0.13, 0.16)).filter(ImageFilter.GaussianBlur(max(0.8, 0.03 * px_unit)))
        mid = shrink(band(0.40, 0.26)).filter(ImageFilter.GaussianBlur(max(1.5, 0.11 * px_unit)))
        wide_src = Image.new('L', (sw, sh), 0)
        wide_draw = ImageDraw.Draw(wide_src)
        for label, cx, cy, key_w, key_d, *_ in specs:
            wide_draw.polygon(footprint(cx, cy, key_w, key_d, 1.0, 0.45), fill=255)
        wide = shrink(wide_src).filter(ImageFilter.GaussianBlur(max(2.5, 0.55 * px_unit)))

        keys_small = keys_hi.resize((width, height), resample)
        base_small = base_hi.resize((width, height), resample)
        chassis_small = chassis_alpha.resize((width, height), resample)
        keys_alpha = keys_small.getchannel('A')
        free = ImageChops.invert(keys_alpha)                  # where light is not blocked by a keycap
        recess_small = recess_mask.resize((width, height), resample)
        side_small = side_mask.resize((width, height), resample)

        near = ImageChops.add(core.point(lambda v: min(255, int(v * 1.0))), mid.point(lambda v: int(v * 0.20)))
        near = ImageChops.multiply(near, free)
        near = ImageChops.add(near, side_small)
        near = ImageChops.add(near, ImageChops.multiply(recess_small, free).point(lambda v: int(v * 0.55)))
        far = ImageChops.multiply(wide.point(lambda v: int(v * 0.30)), free)
        halo = chassis_small.filter(ImageFilter.GaussianBlur(max(6.0, 1.15 * px_unit)))
        halo = ImageChops.multiply(halo, ImageChops.invert(chassis_small)).point(lambda v: min(255, int(v * 1.6)))

        # keep glow on the board: far light must not paint beyond the chassis outline except as the halo
        far = ImageChops.multiply(far, chassis_small)

        # --- compose the static image: chassis, shadows, keys, then material grain
        composed = Image.alpha_composite(base_small, keys_small)
        composed = _grain(composed, 1.6)
        self._cam = {}
        return {'size': (width, height), 'base': composed, 'near': near, 'far': far, 'halo': halo, 'keys': keys_alpha}

    def _install(self, built):
        self.base, self.near_mask, self.far_mask = built['base'], built['near'], built['far']
        self.halo_mask, self.key_mask = built['halo'], built['keys']
        self.size = built['size']
        self.last_state = None
        self._lut_cache = {}
        self._zero = Image.new('L', self.size, 0)
        self._frame_cache = {}

    # ------------------------------------------------------------------ background builds
    def request(self, width, height):
        """Make sure a build for (width, height) is installed or on its way. Latest request wins; at most one
        worker runs at a time. Returns True when the current build already matches."""
        if self.size == (width, height):
            self._wanted = None
            return True
        self._wanted = (width, height)
        if not self.async_build:
            self._build(width, height)
            self._wanted = None
            return True
        self._start_worker()
        return False

    def _start_worker(self):
        with self._lock:
            if self._worker is not None and self._worker.is_alive():
                return
            target = self._wanted
            if target is None:
                return
            self._result = None

            def run(size=target):
                try:
                    built = self._compute(*size)
                except Exception:
                    built = None
                with self._lock:
                    self._result = (size, built)

            self._worker = threading.Thread(target=run, daemon=True, name='g6kf-kb-build')
            self._worker.start()
        self._schedule_poll()

    def _schedule_poll(self):
        if self._poll_job is not None:
            return
        try:
            self._poll_job = self.canvas.after(30, self._poll)
        except Exception:
            self._poll_job = None

    def _poll(self):
        self._poll_job = None
        with self._lock:
            result, self._result = self._result, None
            alive = self._worker is not None and self._worker.is_alive()
        if result is None:
            if alive:
                self._schedule_poll()
            return
        size, built = result
        if built is not None and size == self._wanted:
            self._install(built)
            self._wanted = None
            if self.on_ready:
                try:
                    self.on_ready(self)
                except Exception:
                    pass
        if self._wanted is not None and self._wanted != self.size:
            self._start_worker()          # the size changed while building: build the newest one next

    def wait_idle(self, timeout=10.0):
        """Test helper: block until the worker is finished, then install its result."""
        worker = self._worker
        if worker is not None:
            worker.join(timeout)
        self._poll()

    # ------------------------------------------------------------------ light compositing
    @staticmethod
    def _tone(strength, gain, ceiling):
        """LUT: soft-knee exposure curve so strong emission stays vivid without clipping to flat white."""
        table = []
        for value in range(256):
            x = value / 255.0
            table.append(int(round(255 * ceiling * (1.0 - math.exp(-gain * x * strength)))))
        return table

    @staticmethod
    def display_strength(rgb):
        """Visual-only boost: dim colours remain clearly visible. Never fed back to the hardware."""
        peak = max(rgb) / 255.0
        if peak <= 0:
            return 0.0
        return min(1.0, 0.30 + 0.70 * (peak ** 0.55)) if peak > 0.01 else peak * 30

    def _tone_cached(self, strength, gain, ceiling):
        key = (round(strength, 3), gain, ceiling)
        lut = self._lut_cache.get(key)
        if lut is None:
            lut = self._tone(strength, gain, ceiling)
            if len(self._lut_cache) >= 96:
                self._lut_cache.clear()
            self._lut_cache[key] = lut
        return lut

    def frame(self, color='#000000', lit=True):
        """Return the finished RGBA frame for a colour (used by update() and by the tests/screenshots)."""
        try:
            rgb = _rgb(color)
        except (ValueError, TypeError, IndexError):
            rgb = (129, 92, 255)
        peak = max(rgb)
        if not lit or peak <= 0:
            return self.base
        ckey = (rgb, True)
        cached = self._frame_cache.get(ckey) if hasattr(self, '_frame_cache') else None
        if cached is not None:
            return cached
        hue = tuple(round(channel * 255 / peak) for channel in rgb)       # exact chromaticity, full intensity
        strength = self.display_strength(rgb)
        w, h = self.size
        zero = getattr(self, '_zero', None) or Image.new('L', (w, h), 0)
        halo_alpha = self.halo_mask.point(self._tone_cached(strength, 2.2, 0.55))
        layer = Image.new('RGBA', (w, h), hue + (0,))
        layer.putalpha(halo_alpha)
        comp = Image.alpha_composite(layer, self.base)
        alpha = comp.getchannel('A')
        frame_rgb = comp.convert('RGB')
        for mask, gain, ceiling in ((self.far_mask, 2.4, 0.34), (self.near_mask, 3.4, 0.97)):
            lut = self._tone_cached(strength, gain, ceiling)
            channels = [zero if c == 0 else mask.point([int(v * c / 255) for v in lut]) for c in hue]
            frame_rgb = ImageChops.add(frame_rgb, Image.merge('RGB', channels))
        frame = frame_rgb.convert('RGBA')
        frame.putalpha(alpha)
        if hasattr(self, '_frame_cache'):
            if len(self._frame_cache) >= 32:
                self._frame_cache.pop(next(iter(self._frame_cache)))
            self._frame_cache[ckey] = frame
        return frame

    def update(self, color='#000000', lit=True):
        try:
            width = max(1, self.canvas.winfo_width())
            height = max(1, self.canvas.winfo_height())
            if (width < 10 or height < 10 or not self.canvas.winfo_exists()):
                return None
            state = (width, height, str(color).upper(), bool(lit))
            if self.size != (width, height):
                self.request(width, height)
                if self.size is None:
                    return None             # first build still running; on_ready() will repaint
                # an older build is still installed: keep painting it (centred) until the new one lands
                state = (self.size[0], self.size[1], state[2], state[3])
            if state == self.last_state:
                return None
            frame = self.frame(color, lit)
            if self.photo is not None and self._photo_size != self.size:
                # a new build has a different size: a pasted smaller image would leave stale pixels behind
                if self.image_id is not None:
                    self.canvas.delete(self.image_id)
                self.photo, self.image_id = None, None
            if self.photo is None:
                self._photo_size = self.size
                photo = ImageTk.PhotoImage(frame, master=self.canvas)
                self.photo = photo
            else:
                self.photo.paste(frame)
                photo = self.photo
            if self.image_id is None:
                self.image_id = self.canvas.create_image((width // 2), (height // 2), image=photo, anchor='center', tags=('keyboard3d',))
            else:
                self.canvas.coords(self.image_id, (width // 2), (height // 2))
            self.last_state = state
        except Exception:
            self.last_state = None
            return None


def _grain(image, amount):
    """Fine material grain on opaque pixels only (matte plastic / anodised deck)."""
    noise = Image.effect_noise(image.size, amount * 2.2)
    alpha = image.getchannel('A')
    rgb = image.convert('RGB')
    grained = ImageChops.add(rgb, noise.convert('RGB'), 1.0, -128)
    grained = Image.composite(grained, rgb, alpha.point(lambda v: 255 if v > 200 else 0))
    out = grained.convert('RGBA')
    out.putalpha(alpha)
    return out


def _convex_hull(points):
    pts = sorted(set((round(x), round(y)) for x, y in points))
    if len(pts) <= 2:
        return pts

    def turn(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    lower, upper = [], []
    for p in pts:
        while len(lower) >= 2 and turn(lower[-2], lower[-1], p) <= 0:
            lower.pop()
        lower.append(p)
    for p in reversed(pts):
        while len(upper) >= 2 and turn(upper[-2], upper[-1], p) <= 0:
            upper.pop()
        upper.append(p)
    return lower[:-1] + upper[:-1]
