"""Minimal luminous waves background (assets/g6kf_waves_bg.jpg) on ONE fixed root/window layer.

Architectural contract:
  * A single cached window-sized image field (`_FIELD_CACHE` + `_PHOTO_CACHE`) spans the ENTIRE
    application window (`ui.shell`: sidebar, structural divider, top header and every page viewport)
    uniformly in both Dark Mode and Light Mode.
  * Stationary/fixed during scrolling: scrollable pages move ONLY foreground Card/control widgets via
    `place_configure(y=y0 - scroll_y)` over the stationary viewport canvas `'bg'` image. The wallpaper
    is never attached to any scrollable container, never moved, and never repainted during scrolling.
  * Dark Mode: preserves obsidian-navy luminous waves (56% blend on #080C14) seamlessly across the
    full window. Light Mode: adapted ~30%-prominence cool-blue/lavender luminous curves on #F5F6F9.
"""
import os
import sys
import weakref
import tkinter as tk

from PIL import Image, ImageChops, ImageOps

try:
    from PIL import ImageTk
except Exception:          # pragma: no cover - headless environments without Tk support
    ImageTk = None

RESAMPLE = getattr(Image, 'Resampling', Image).LANCZOS

LARGE_AREA = 40000
LARGE_MIN = (200, 48)

_MASTER_CACHE = {}                         # (mode, base_rgb) -> RGB PIL Image at source aspect (1024x576)
_FIELD_CACHE = {}                          # (width, height, total_h, base_rgb, mode) -> RGB PIL Image


def _asset_path():
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        return os.path.join(meipass, 'assets', 'g6kf_waves_bg.jpg')
    here = os.path.dirname(os.path.abspath(__file__))
    for base in (here, os.path.dirname(here)):
        candidate = os.path.join(base, 'assets', 'g6kf_waves_bg.jpg')
        if os.path.exists(candidate):
            return candidate
    return os.path.join(here, 'assets', 'g6kf_waves_bg.jpg')


def _get_master(mode, base_rgb):
    """Load assets/g6kf_waves_bg.jpg once and cache Dark & adapted ~30%-prominence Light masters."""
    mode_key = (mode, tuple(base_rgb))
    cached = _MASTER_CACHE.get(mode_key)
    if cached is not None:
        return cached
    path = _asset_path()
    if os.path.exists(path):
        with Image.open(path) as im:
            src = im.convert('RGB')
    else:
        src = Image.new('RGB', (1024, 576), tuple(base_rgb))

    base_img = Image.new('RGB', src.size, tuple(base_rgb))
    if mode == 'light':
        r, _g, b = src.split()
        thresh, gamma, depth_r, depth_g = 38, 1.38, 46, 26
        span = float(255 - thresh)
        dep_r = b.point([max(0, min(255, int(((max(0, v - thresh) / span) ** gamma) * depth_r))) for v in range(256)])
        dep_g = b.point([max(0, min(255, int(((max(0, v - thresh) / span) ** gamma) * depth_g))) for v in range(256)])
        dep_v = r.point([max(0, min(255, int(((max(0, v - 40) / 215.0) ** 1.15) * 12))) for v in range(256)])
        br, bg, bb = (int(base_rgb[0]), int(base_rgb[1]), int(base_rgb[2]))
        rb_r = ImageChops.subtract(Image.new('L', src.size, br), ImageChops.subtract(dep_r, dep_v))
        rb_g = ImageChops.subtract(Image.new('L', src.size, bg), dep_g)
        rb_b = Image.new('L', src.size, bb)
        master = Image.merge('RGB', (rb_r, rb_g, rb_b))
    else:
        master = Image.blend(base_img, src, 0.74)

    _MASTER_CACHE[mode_key] = master
    return master


def preload_masters():
    """Preload both Dark and Light wave masters into memory once."""
    import theme as T
    _get_master('dark', T.rgb(T.DARK['BG']))
    _get_master('light', T.rgb(T.LIGHT['BG']))


def render_field(width, height, need_height, base, mode='dark'):
    """Aspect-preserving cover-cropped Minimal Luminous Waves image for (width, max(height, need_height))."""
    total_h = max(height, need_height)
    base_rgb = tuple(base)
    key = (width, height, total_h, base_rgb, mode)
    cached = _FIELD_CACHE.get(key)
    if cached is not None:
        return cached

    master = _get_master(mode, base_rgb)
    viewport = ImageOps.fit(master, (width, height), method=RESAMPLE, centering=(0.5, 0.5))

    if total_h <= height:
        field = viewport
    else:
        field = Image.new('RGB', (width, total_h), base_rgb)
        field.paste(viewport, (0, 0))
        fade_h = min(72, height)
        if fade_h > 1:
            strip = viewport.crop((0, height - fade_h, width, height))
            solid = Image.new('RGB', (width, fade_h), base_rgb)
            ramp = Image.new('L', (1, fade_h))
            ramp.putdata([int(round(255 * (y / float(fade_h - 1)))) for y in range(fade_h)])
            mask = ramp.resize((width, fade_h))
            blended = Image.composite(solid, strip, mask)
            field.paste(blended, (0, height - fade_h))

    if len(_FIELD_CACHE) >= 8:
        _FIELD_CACHE.clear()
    _FIELD_CACHE[key] = field
    return field


class Atmosphere:
    def __init__(self, ui):
        self.ui = ui
        self.theme = ui.theme
        self.enabled = False
        self._widgets = weakref.WeakSet()        # foreground Canvas widgets & cornered controls
        self._canvases = weakref.WeakKeyDictionary()   # root/viewport Canvas -> {'tag': 'wallpaper'|'bg', ...}
        self._job = None
        self._field = None
        self._field_key = None
        self._pixels = None
        self._skip_redraw = False
        self._photo_cache = {}                   # (field_key, x, y, w, h) -> ImageTk.PhotoImage (kept across themes)
        self._in_main = weakref.WeakKeyDictionary()

    # ------------------------------------------------------------------ registration
    def register(self, widget):
        """Register foreground widget bound to background so corner/crop widgets refresh on resize/theme."""
        if getattr(widget, '_atmo_skip', False):
            return
        if getattr(widget, '_atmo_redraw', None) is not None or getattr(widget, '_atmo_token', None) in ('BG', 'SIDEBAR'):
            widget._atmo_round = True
        self._widgets.add(widget)

    def register_canvas(self, canvas, tag='bg'):
        """Register a fixed background layer Canvas (ui.shell or stationary page viewport)."""
        self._canvases[canvas] = {'tag': tag, 'item': None, 'key': None}
        if not getattr(canvas, '_atmo_bound', False):
            canvas._atmo_bound = True
            canvas.bind('<Configure>', lambda _e, c=canvas: self._paint_one_canvas(c), add='+')

    def set_enabled(self, enabled):
        enabled = bool(enabled)
        if enabled == self.enabled:
            if enabled:
                self.schedule(0)
            return
        self.enabled = enabled
        if not enabled:
            self._clear_all()
        self.schedule(0)

    def schedule(self, delay=50):
        if self._job is not None:
            return
        try:
            self._job = self.ui.root.after(max(0, int(delay)), self._run)
        except (tk.TclError, AttributeError):
            self._job = None

    def _cancel_job(self):
        if self._job is not None:
            try:
                self.ui.root.after_cancel(self._job)
            except (tk.TclError, AttributeError):
                pass
            self._job = None

    # ------------------------------------------------------------------ geometry helpers
    def _main(self):
        return getattr(self.ui, 'shell', None) or getattr(self.ui, 'main', None)

    def _inside_main(self, widget):
        cached = self._in_main.get(widget)
        if cached is not None:
            return cached
        main, node, found = self._main(), widget, False
        while node is not None:
            if node is main:
                found = True
                break
            node = getattr(node, 'master', None)
        if main is not None and found:
            self._in_main[widget] = True
        return found

    def _origin(self, widget, main):
        """Current position of `widget` in the root `shell` coordinate system."""
        x = y = 0
        node = widget
        while node is not None and node is not main:
            if not getattr(node, '_atmo_origin_zero', False):
                x += int(node.winfo_x())
                y += int(node.winfo_y())
            node = getattr(node, 'master', None)
        return x, y

    # ------------------------------------------------------------------ rendering
    def _ensure_field(self, width, height, need_height=None):
        del need_height  # fixed root background always matches exact window dimensions (width x height)
        mode = self.theme.mode
        key = (width, height, height, self.theme.p['BG'], mode)
        if key == self._field_key:
            return
        old_size = self._field_key[:2] if self._field_key else None
        if old_size is not None and old_size != (width, height):
            self._photo_cache.clear()
        base = self._rgb(self.theme.p['BG'])
        self._field = render_field(width, height, height, base, mode=mode)
        self._pixels = self._field.load()
        self._field_key = key

    def prepare_for_theme(self):
        """Synchronously prepare the new theme's root field BEFORE widgets restyle."""
        self._cancel_job()
        self._in_main.clear()
        if not self.enabled:
            return
        main = self._main()
        if main is None:
            return
        try:
            width, height = int(main.winfo_width()), int(main.winfo_height())
        except tk.TclError:
            return
        if width < 50 or height < 50:
            return
        self._ensure_field(width, height, height)
        # Immediately update registered root/page wallpaper canvas layers first so redraws align
        for canvas in list(self._canvases.keys()):
            try:
                if canvas.winfo_exists():
                    self._paint_one_canvas(canvas, ensure=False)
            except tk.TclError:
                pass

    @staticmethod
    def _rgb(value):
        value = value.lstrip('#')
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))

    def _colour_at(self, x, y):
        w, h = self._field.size
        x = min(w - 1, max(0, int(x)))
        y = min(h - 1, max(0, int(y)))
        r, g, b = self._pixels[x, y][:3]
        return '#%02x%02x%02x' % (r, g, b)

    # ------------------------------------------------------------------ queries used by drawing code
    @staticmethod
    def _hex(rgb, step=12):
        # Bucket to step=12 so scrolling cards hit cached rounded corners (<0.02ms)
        return '#%02x%02x%02x' % tuple(min(255, (int(v) // step) * step + (step // 2 if step > 1 else 0)) for v in rgb)

    def _widget_origin(self, widget):
        main = self._main()
        if main is None or not self._inside_main(widget):
            return None
        try:
            return self._origin(widget, main)
        except tk.TclError:
            return None

    def corner_colours(self, widget, width, height, radius):
        """Field colour behind the four corners (tl, tr, bl, br) of a rounded widget, or None when unavailable."""
        if self._field is None or not self.enabled:
            return None
        origin = self._widget_origin(widget)
        if origin is None:
            return None
        ox, oy = origin
        r = max(1, int(radius) // 2)
        return tuple(self._hex(self._pixel(ox + x, oy + y)) for x, y in ((r, r), (width - r, r), (r, height - r), (width - r, height - r)))

    def crop_for(self, widget, width, height):
        """RGB crop of the fixed root field under `widget`, or None."""
        if self._field is None or not self.enabled:
            return None
        origin = self._widget_origin(widget)
        if origin is None:
            return None
        widget._atmo_round = True
        return self._safe_crop(origin[0], origin[1], int(width), int(height))

    def signature(self, widget):
        """(field id, origin) identifying what is currently behind `widget`."""
        if self._field is None or not self.enabled:
            return None
        origin = self._widget_origin(widget)
        return None if origin is None else (self._field_key, origin)

    def run_now(self, skip_redraw=False, force=False):
        """Paint/sync fixed canvas layers immediately (used on initial reveal, page switch, resize, theme toggle)."""
        self._cancel_job()
        self._skip_redraw = bool(skip_redraw)
        self._force_redraw = bool(force)
        try:
            self._run()
        finally:
            self._skip_redraw = False
            self._force_redraw = False

    def _pixel(self, x, y):
        w, h = self._field.size
        return self._pixels[min(w - 1, max(0, int(x))), min(h - 1, max(0, int(y)))][:3]

    # ------------------------------------------------------------------ stationary canvas layers
    def _photo_for(self, canvas, x, y, w, h):
        pkey = (self._field_key, int(x), int(y), int(w), int(h))
        cached = self._photo_cache.get(pkey)
        if cached is not None:
            return pkey, cached
        while len(self._photo_cache) >= 96:
            self._photo_cache.pop(next(iter(self._photo_cache)))
        crop = self._safe_crop(x, y, w, h)
        photo = ImageTk.PhotoImage(crop, master=self.ui.root)
        self._photo_cache[pkey] = photo
        return pkey, photo

    def _paint_one_canvas(self, canvas, ensure=True, force_paint=False):
        """Ensure stationary canvas layer shows its exact aligned slice of the single cached root field."""
        if not self.enabled or ImageTk is None:
            return
        state = self._canvases.get(canvas)
        if state is None:
            return
        root = getattr(self.ui, 'root', None)
        if root is not None:
            try:
                if hasattr(root, 'state') and root.state() == 'iconic':
                    return
            except tk.TclError:
                pass
        if not getattr(self.ui, '_window_visible', True):
            return
        main = self._main()
        if main is None:
            return
        try:
            if not main.winfo_exists() or not canvas.winfo_exists():
                return
            mw, mh = int(main.winfo_width()), int(main.winfo_height())
            cw, ch = int(canvas.winfo_width()), int(canvas.winfo_height())
            if mw < 50 or mh < 50:
                return
            if not force_paint and not canvas.winfo_viewable() and canvas is not main:
                return
            if (cw < 2 or ch < 2) and force_paint:
                canvas.update_idletasks()
                cw, ch = int(canvas.winfo_width()), int(canvas.winfo_height())
            if cw < 2 or ch < 2:
                return
            if ensure or self._field is None:
                self._ensure_field(mw, mh, mh)
            cx, cy = (0, 0) if canvas is main else self._origin(canvas, main)
        except tk.TclError:
            return

        pkey, photo = self._photo_for(canvas, cx, cy, cw, ch)
        if state['key'] == pkey and state['item'] is not None:
            try:
                if canvas.coords(state['item']):
                    return
            except tk.TclError:
                pass
        tag = state['tag']
        state['photo'] = photo
        state['key'] = pkey
        try:
            item = state.get('item')
            if item is not None:
                try:
                    if canvas.coords(item):
                        canvas.itemconfigure(item, image=photo)
                        canvas.tag_lower(tag)
                        return
                except tk.TclError:
                    pass
            state['item'] = canvas.create_image(0, 0, image=photo, anchor='nw', tags=(tag,))
            canvas.tag_lower(tag)
        except tk.TclError:
            state['item'] = None

    def _run(self):
        self._job = None
        skip_redraw = getattr(self, '_skip_redraw', False)
        force_redraw = getattr(self, '_force_redraw', False)
        if not self.enabled:
            return
        root = getattr(self.ui, 'root', None)
        if root is not None:
            try:
                if hasattr(root, 'state') and root.state() == 'iconic':
                    return
            except tk.TclError:
                pass
        if not getattr(self.ui, '_window_visible', True):
            return
        main = self._main()
        try:
            if main is None or not main.winfo_exists():
                return
            width, height = int(main.winfo_width()), int(main.winfo_height())
        except tk.TclError:
            return
        if width < 50 or height < 50:
            return

        self._ensure_field(width, height, height)
        for canvas in list(self._canvases.keys()):
            self._paint_one_canvas(canvas, ensure=False)

        if not skip_redraw:
            for widget in list(self._widgets):
                try:
                    if not self._inside_main(widget) or not widget.winfo_viewable():
                        continue
                    has_redraw = getattr(widget, '_atmo_redraw', None) is not None
                    if not getattr(widget, '_atmo_round', False) and not has_redraw:
                        continue
                    x, y = self._origin(widget, main)
                    w, h = int(widget.winfo_width()), int(widget.winfo_height())
                    if w < 2 or h < 2:
                        continue
                    sig = (self._field_key, x, y, w, h)
                    if force_redraw or getattr(widget, '_atmo_seen', None) != sig:
                        widget._atmo_seen = sig
                        redraw = getattr(widget, '_atmo_redraw', None) or getattr(widget, 'restyle', None)
                        if redraw is not None:
                            redraw()
                except tk.TclError:
                    continue

    def _safe_crop(self, x, y, w, h):
        """Crop that may cross field edges: edge pixels replicate cleanly instead of black padding."""
        w, h = max(1, int(w)), max(1, int(h))
        fw, fh = self._field.size
        base_px = self._field.getpixel((min(fw - 1, max(0, int(x))), min(fh - 1, max(0, int(y)))))
        out = Image.new('RGB', (w, h), base_px)
        sx0, sy0 = max(0, int(x)), max(0, int(y))
        sx1, sy1 = min(fw, int(x) + w), min(fh, int(y) + h)
        if sx1 > sx0 and sy1 > sy0:
            out.paste(self._field.crop((sx0, sy0, sx1, sy1)), (sx0 - int(x), sy0 - int(y)))
        return out

    def _clear_all(self):
        """Remove stationary canvas backdrop items (when atmosphere disabled)."""
        for canvas, state in list(self._canvases.items()):
            try:
                if state.get('item') is not None and canvas.winfo_exists():
                    canvas.delete(state['tag'])
            except tk.TclError:
                pass
            state['item'] = None
            state['key'] = None
            state.pop('photo', None)
        self._photo_cache.clear()
        self._in_main.clear()
        self._field = self._pixels = self._field_key = None
