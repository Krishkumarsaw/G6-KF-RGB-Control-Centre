"""Widget kit for the Premium Minimal design system.

Every colour comes from theme tokens, so a theme switch is a data change: widgets either
register their option->token map with `Theme.bind` or implement `restyle()`.
Rounded shapes are drawn on canvases from small cached anti-aliased corner images.
"""
import os
import time
import tkinter as tk
import tkinter.font as tkfont
import weakref

from PIL import Image, ImageDraw

try:                                  # ImageTk needs a real Tk; degrade to flat shapes without it
    from PIL import ImageTk
except Exception:                     # pragma: no cover - exercised only on broken installs
    ImageTk = None

import icons
import theme as T

__all__ = ['Theme', 'RButton', 'Toggle', 'Slider', 'Segmented', 'Field', 'Card', 'ScrollArea', 'SlimScrollbar',
           'Tooltip', 'Dialog', 'label', 'frame', 'separator', 'draw_round', 'icon_canvas', 'autowrap', 'ease_out', 'ease_out_expo']


def ease_out(progress):
    progress = max(0.0, min(1.0, progress))
    return 1.0 - (1.0 - progress) ** 3


def ease_out_expo(progress):
    """Fast-attack exponential ease-out so 1000ms transitions arrive briskly and settle silkily."""
    progress = max(0.0, min(1.0, progress))
    if progress >= 1.0:
        return 1.0
    if progress <= 0.0:
        return 0.0
    raw = 1.0 - (2.0 ** (-9.0 * progress))
    norm = 1.0 - (2.0 ** (-9.0))
    return min(1.0, raw / norm)


# --------------------------------------------------------------------------------------- theme
class Theme:
    """Active palette + scale + font cache + live-widget registry."""

    def __init__(self, root, mode='dark'):
        self.root = root
        self.mode = mode if mode in T.PALETTES else 'dark'
        self.p = T.palette(self.mode)
        try:
            self.scale = max(1.0, float(root.winfo_fpixels('1i')) / 96.0)
        except (tk.TclError, TypeError, ValueError, AttributeError):
            self.scale = 1.0
        self._bound = weakref.WeakKeyDictionary()
        self._live = weakref.WeakSet()
        self._listeners = []
        self._fonts = {}
        self._corner_cache = {}
        self._circle_cache = {}
        self.antialias = ImageTk is not None
        self.atmosphere = None      # ui_atmosphere.Atmosphere (dark-theme gradient field), set by the shell

    # -- geometry / type
    def px(self, value):
        return max(1, int(round(value * self.scale))) if value else 0

    def font(self, role='body'):
        size, weight = T.TYPE[role]
        family = T.MONO if role == 'mono' else T.FONT
        return (family, size, weight)

    def measure(self, text, role='body'):
        try:
            if role not in self._fonts:
                size, weight = T.TYPE[role]
                self._fonts[role] = tkfont.Font(root=self.root, family=T.MONO if role == 'mono' else T.FONT, size=size, weight=weight)
            return self._fonts[role].measure(text)
        except (tk.TclError, AttributeError):
            return int(len(text) * 7 * self.scale)

    # -- colour registry
    def colour(self, token):
        return self.p.get(token, token)

    def bind(self, widget, **options):
        """Apply {option: token} now and again after every theme switch."""
        self._bound.setdefault(widget, {}).update(options)
        self._apply_one(widget, options)
        bg_tok = options.get('bg')
        if self.atmosphere is not None and bg_tok in ('BG', 'SIDEBAR'):
            widget._atmo_token = bg_tok
            self.atmosphere.register(widget)
        return widget

    def _apply_one(self, widget, options):
        try:
            widget.configure(**{key: self.colour(token) for key, token in options.items()})
        except tk.TclError:
            pass

    def register(self, widget):
        """Custom widgets implement restyle() and are redrawn on every switch."""
        self._live.add(widget)

    def on_change(self, callback):
        self._listeners.append(callback)

    def apply(self, mode):
        self.mode = mode if mode in T.PALETTES else 'dark'
        self.p = T.palette(self.mode)
        self._corner_cache.clear()
        self._circle_cache.clear()
        if self.atmosphere is not None:
            # Synchronously prepare the new theme's wave field BEFORE restyling any rounded widgets
            self.atmosphere.prepare_for_theme()
        for widget, options in list(self._bound.items()):
            self._apply_one(widget, options)
        for widget in list(self._live):
            try:
                widget.restyle()
            except tk.TclError:
                pass
        if self.atmosphere is not None:
            # Update all BG backdrop labels & sampled BG widgets atomically in the same pass
            self.atmosphere.run_now(skip_redraw=True)
        for callback in list(self._listeners):
            try:
                callback()
            except tk.TclError:
                pass

    # -- cached anti-aliased shapes
    def corners(self, radius, fill, outline, bg):
        """Four opaque, anti-aliased corner images composited on `bg` (the colour behind the widget).
        Opaque on purpose: alpha corners were drawn as Tk's default grey on Windows."""
        if ImageTk is None:
            return None
        key = (radius, fill, outline, bg)
        cached = self._corner_cache.get(key)
        if cached is not None:
            return cached
        if len(self._corner_cache) > 1500:
            self._corner_cache.clear()
        try:
            scale = 4
            side = radius * 2
            image = Image.new('RGB', (side * scale, side * scale), bg)
            draw = ImageDraw.Draw(image)
            draw.ellipse((0, 0, side * scale - 1, side * scale - 1), fill=outline or fill)
            if outline:
                inset = scale
                draw.ellipse((inset, inset, side * scale - 1 - inset, side * scale - 1 - inset), fill=fill)
            resample = getattr(Image, 'Resampling', Image).LANCZOS
            image = image.resize((side, side), resample)
            boxes = ((0, 0, radius, radius), (radius, 0, side, radius), (0, radius, radius, side), (radius, radius, side, side))
            photos = tuple(ImageTk.PhotoImage(image.crop(box), master=self.root) for box in boxes)
        except Exception:
            return None
        self._corner_cache[key] = photos
        return photos

    def corners4(self, radius, fill, outline, backgrounds):
        """Corner images where every corner may sit on a different background colour (the blue gradient)."""
        if len(set(backgrounds)) == 1:
            return self.corners(radius, fill, outline, backgrounds[0])
        photos = []
        for index, background in enumerate(backgrounds):
            quad = self.corners(radius, fill, outline, background)
            if quad is None:
                return None
            photos.append(quad[index])
        return tuple(photos)

    def corner_surfaces(self, canvas, width, height, radius, surface):
        """Colours behind the four corners of a rounded widget: the wave field's local colour when the widget sits
        on the unified root wallpaper, otherwise the flat surface colour."""
        atmosphere = self.atmosphere
        surf_low = str(surface).lower()
        is_bg = surf_low in (str(self.p['BG']).lower(), str(self.p['SIDEBAR']).lower())
        if is_bg:
            canvas._atmo_round = True
            if atmosphere is not None and atmosphere.enabled:
                colours = atmosphere.corner_colours(canvas, width, height, radius)
                if colours is not None:
                    return colours
        return (surface,) * 4

    def refresh_corners(self, canvas):
        """Update only the 4 anti-aliased corner PhotoImages if a scrolling rounded widget crossed waves."""
        spec = getattr(canvas, '_round_spec', None)
        atmosphere = self.atmosphere
        if spec is None or atmosphere is None or not atmosphere.enabled:
            return
        w, h, radius, fill, outline, prev_bgs, corner_ids = spec
        new_bgs = atmosphere.corner_colours(canvas, w, h, radius)
        if new_bgs is None or new_bgs == prev_bgs:
            return
        photos = self.corners4(radius, fill, outline, new_bgs)
        if photos is None:
            return
        try:
            for cid, ph in zip(corner_ids, photos):
                canvas.itemconfigure(cid, image=ph)
            canvas._kit_images = photos
            canvas._round_spec = (w, h, radius, fill, outline, new_bgs, corner_ids)
        except tk.TclError:
            pass

    def circle(self, diameter, fill, ring=None, ring_width=2):
        if ImageTk is None:
            return None
        key = (diameter, fill, ring, ring_width)
        cached = self._circle_cache.get(key)
        if cached is not None:
            return cached
        if len(self._circle_cache) > 300:
            self._circle_cache.clear()
        try:
            scale = 4
            side = diameter * scale
            image = Image.new('RGBA', (side, side), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image)
            if ring:
                draw.ellipse((0, 0, side - 1, side - 1), fill=T.rgb(ring) + (255,))
                inset = ring_width * scale
                draw.ellipse((inset, inset, side - 1 - inset, side - 1 - inset), fill=T.rgb(fill) + (255,))
            else:
                draw.ellipse((0, 0, side - 1, side - 1), fill=T.rgb(fill) + (255,))
            resample = getattr(Image, 'Resampling', Image).LANCZOS
            photo = ImageTk.PhotoImage(image.resize((diameter, diameter), resample), master=self.root)
        except Exception:
            return None
        self._circle_cache[key] = photo
        return photo


def draw_round(canvas, theme, width, height, radius, fill, outline=None, bg=None, tag='shape'):
    """Rounded (optionally outlined) box covering exactly width x height pixels from (0, 0)."""
    width, height = int(width), int(height)
    if width < 2 or height < 2:
        return
    radius = max(0, min(int(radius), width // 2, height // 2))
    tags = (tag,)
    surf_bgs = theme.corner_surfaces(canvas, width, height, radius, bg or theme.p['BG']) if radius >= 2 else None
    photos = theme.corners4(radius, fill, outline, surf_bgs) if surf_bgs is not None else None
    if photos is None:
        if tag == 'shape':
            canvas._round_spec = None
        if outline:
            canvas.create_rectangle(0, 0, width, height, fill=outline, outline='', tags=tags)
            canvas.create_rectangle(1, 1, width - 1, height - 1, fill=fill, outline='', tags=tags)
        else:
            canvas.create_rectangle(0, 0, width, height, fill=fill, outline='', tags=tags)
        return
    if outline:
        canvas.create_rectangle(radius, 0, width - radius, height, fill=outline, outline='', tags=tags)
        canvas.create_rectangle(0, radius, width, height - radius, fill=outline, outline='', tags=tags)
        canvas.create_rectangle(radius, 1, width - radius, height - 1, fill=fill, outline='', tags=tags)
        canvas.create_rectangle(1, radius, width - 1, height - radius, fill=fill, outline='', tags=tags)
    else:
        canvas.create_rectangle(radius, 0, width - radius, height, fill=fill, outline='', tags=tags)
        canvas.create_rectangle(0, radius, width, height - radius, fill=fill, outline='', tags=tags)
    corner_ids = []
    for photo, x, y in ((photos[0], 0, 0), (photos[1], width - radius, 0), (photos[2], 0, height - radius), (photos[3], width - radius, height - radius)):
        corner_ids.append(canvas.create_image(x, y, image=photo, anchor='nw', tags=tags))
    canvas._kit_images = photos          # keep the images alive for as long as the canvas draws them
    if tag == 'shape':
        canvas._round_spec = (width, height, radius, fill, outline, surf_bgs, tuple(corner_ids))


# --------------------------------------------------------------------------------------- factories
def label(theme, parent, text='', role='body', fg='TEXT', bg='CARD', **options):
    widget = tk.Label(parent, text=text, font=theme.font(role), bd=0, highlightthickness=0, **options)
    theme.bind(widget, fg=fg, bg=bg)
    return widget


def frame(theme, parent, bg='CARD', **options):
    widget = tk.Frame(parent, bd=0, highlightthickness=0, **options)
    theme.bind(widget, bg=bg)
    return widget


def separator(theme, parent, bg='BORDER', vertical=False):
    widget = tk.Frame(parent, bd=0, highlightthickness=0, **({'width': 1} if vertical else {'height': 1}))
    theme.bind(widget, bg=bg)
    return widget


def autowrap(widget, margin=0, minimum=120):
    """Keep a wrapping label's wraplength in step with its own width."""
    def update(event):
        try:
            widget.configure(wraplength=max(minimum, event.width - margin))
        except tk.TclError:
            pass
    widget.bind('<Configure>', update, add='+')
    return widget


def icon_canvas(theme, parent, name, size=18, fg='TEXT2', bg='CARD'):
    """A small canvas that draws one icon in theme colours."""
    side = theme.px(size)
    canvas = tk.Canvas(parent, width=side, height=side, bd=0, highlightthickness=0)
    theme.bind(canvas, bg=bg)

    def draw():
        canvas.delete('icon')
        icons.draw(canvas, name, side / 2.0, side / 2.0, side * 0.86, theme.colour(fg), surface=theme.colour(bg))

    canvas.restyle = draw
    theme.register(canvas)
    draw()
    return canvas


# --------------------------------------------------------------------------------------- buttons
class RButton(tk.Canvas):
    """Rounded flat command button.  kind: primary | secondary | subtle | ghost | danger | chip | icon."""
    HEIGHTS = {'small': 30, 'normal': 36, 'large': 42}

    def __init__(self, parent, theme, text='', command=None, kind='secondary', icon=None, size='normal', surface='CARD', width=None, selected=False, state='normal', tooltip=None):
        self.theme = theme
        self.kind, self.text, self.command, self.icon = kind, text, command, icon
        self.size, self.surface, self.selected = size, surface, bool(selected)
        self._state = state
        self._hover = self._pressed = self._focus = False
        self._fixed_width = width
        height = theme.px(self.HEIGHTS.get(size, 36))
        super().__init__(parent, width=self._wanted_width(), height=height, bd=0, highlightthickness=0, takefocus=1, cursor='hand2' if state == 'normal' else '')
        self._cw, self._ch = self._wanted_width(), height
        theme.bind(self, bg=surface)
        theme.register(self)
        self.bind('<Enter>', self._on_enter, add='+')
        self.bind('<Leave>', self._on_leave, add='+')
        self.bind('<ButtonPress-1>', self._on_press, add='+')
        self.bind('<ButtonRelease-1>', self._on_release, add='+')
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<FocusIn>', self._on_focus, add='+')
        self.bind('<FocusOut>', self._on_blur, add='+')
        self.bind('<space>', self._on_key, add='+')
        self.bind('<Return>', self._on_key, add='+')
        if tooltip:
            Tooltip(self, tooltip, theme)
        self._draw()

    # -- sizing
    def _wanted_width(self):
        theme, height = self.theme, self.theme.px(self.HEIGHTS.get(self.size, 36))
        if self._fixed_width:
            return theme.px(self._fixed_width)
        if self.kind == 'icon':
            return height
        pad = theme.px(11 if self.size == 'small' else 15)
        glyph = (theme.px(15 if self.size == 'small' else 16) + (theme.px(7) if self.text else 0)) if self.icon else 0
        role = 'small_b' if self.size == 'small' else 'body_b'
        return pad * 2 + glyph + theme.measure(self.text, role)

    # -- public API (Tk-style)
    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        changed = resize = False
        for key in ('text', 'command', 'icon', 'kind', 'selected'):
            if key in options:
                setattr(self, key, options.pop(key))
                changed = True
                resize = resize or key in ('text', 'icon', 'kind')
        if 'state' in options:
            self._state = options.pop('state')
            super().configure(cursor='hand2' if self._state == 'normal' else '')
            changed = True
        if options:
            super().configure(**options)
        if resize:
            try:
                super().configure(width=self._wanted_width())
            except tk.TclError:
                pass
        if changed:
            self._draw()

    config = configure

    def cget(self, key):
        if key in ('text', 'command', 'icon', 'kind', 'selected'):
            return getattr(self, key)
        if key == 'state':
            return self._state
        return super().cget(key)

    def invoke(self):
        if self._state == 'normal' and self.command:
            return self.command()

    def restyle(self):
        self._draw()

    # -- events
    def _on_enter(self, _event=None):
        self._hover = True
        self._draw()

    def _on_leave(self, _event=None):
        self._hover = self._pressed = False
        self._draw()

    def _on_press(self, _event=None):
        if self._state == 'normal':
            self._pressed = True
            self._draw()

    def _on_release(self, event=None):
        was_pressed, self._pressed = self._pressed, False
        self._draw()
        if was_pressed and self._state == 'normal':
            inside = event is None or (0 <= getattr(event, 'x', 0) <= self._cw and 0 <= getattr(event, 'y', 0) <= self._ch)
            if inside and self.command:
                self.command()

    def _on_configure(self, event):
        if event.width > 1 and (event.width, event.height) != (self._cw, self._ch):
            self._cw, self._ch = event.width, event.height
            self._draw()

    def _on_focus(self, _event=None):
        self._focus = True
        self._draw()

    def _on_blur(self, _event=None):
        self._focus = False
        self._draw()

    def _on_key(self, _event=None):
        self.invoke()
        return 'break'

    # -- painting
    def _colours(self):
        p, kind = self.theme.p, self.kind
        surface = p[self.surface] if self.surface in p else self.surface
        if self._state != 'normal':
            if kind in ('ghost', 'icon'):
                return surface, None, p['TEXT3']
            return p['FIELD'], p['BORDER'], p['TEXT3']
        hot, down = self._hover, self._pressed
        if kind == 'primary':
            fill = p['ACCENT_LOW'] if down else (p['ACCENT_HI'] if hot else p['ACCENT'])
            border = p['ACCENT_HI'] if hot and not down else p['ACCENT_LOW']
            return fill, border, p['ACCENT_TEXT']
        if kind == 'danger':
            base = p['ERROR_SOFT']
            return (T.mix(base, p['ERROR'], 0.30 if down else 0.18) if hot or down else base), T.mix(base, p['ERROR'], 0.55 if hot else 0.38), p['ERROR']
        if kind == 'chip':
            if self.selected:
                fill = T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.14 if hot else 0.0)
                return fill, T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.65), p['ACCENT']
            return (p['CARD_HI'] if hot or down else p['CARD_SUB']), (p['BORDER_HI'] if hot else p['BORDER']), (p['TEXT'] if hot else p['TEXT2'])
        if kind == 'subtle':
            return (p['CARD_HI'] if down else p['FIELD'] if hot else p['CARD_SUB']), (p['BORDER_HI'] if hot else p['BORDER']), (p['TEXT'] if hot else p['TEXT2'])
        if kind in ('ghost', 'icon'):
            return (p['CARD_HI'] if down else p['FIELD'] if hot else surface), (p['BORDER'] if hot else None), (p['TEXT'] if hot else p['TEXT2'])
        return (p['CARD_HI'] if hot or down else p['FIELD']), (p['BORDER_HI'] if hot else p['BORDER']), p['TEXT']

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            width, height = max(self._cw, 4), max(self._ch, 4)
            fill, border, ink = self._colours()
            if self._focus and self._state == 'normal':
                border = p['ACCENT']
            surface = p[self.surface] if self.surface in p else self.surface
            super().configure(bg=surface)
            radius = theme.px(9 if self.kind != 'chip' else 10)
            atmo = theme.atmosphere
            surf_low = str(surface).lower()
            is_bg = surf_low in (str(p['BG']).lower(), str(p['SIDEBAR']).lower())
            crop = (atmo.crop_for(self, width, height)
                    if (atmo is not None and atmo.enabled and ImageTk is not None
                        and str(fill).lower() == surf_low and is_bg)
                    else None)
            if crop is not None:
                self._atmo_redraw = self._draw
                self._bg_photo = ImageTk.PhotoImage(crop, master=self)
                self.create_image(0, 0, image=self._bg_photo, anchor='nw', tags=('bg',))
                if border:
                    draw_round(self, theme, width, height, radius, fill, border, surface)
            else:
                draw_round(self, theme, width, height, radius, fill, border, surface)
            role = 'small_b' if self.size == 'small' else 'body_b'
            glyph = theme.px(15 if self.size == 'small' else 16)
            gap = theme.px(7) if self.text else 0
            text_w = theme.measure(self.text, role) if self.text else 0
            total = (glyph if self.icon else 0) + (gap if self.icon and self.text else 0) + text_w
            x = (width - total) / 2.0
            centre_y = height / 2.0
            if self.icon:
                icons.draw(self, self.icon, x + glyph / 2.0, centre_y, glyph, ink, surface=fill)
                x += glyph + (gap if self.text else 0)
            if self.text:
                self.create_text(x, centre_y, text=self.text, anchor='w', fill=ink, font=theme.font(role))
        except tk.TclError:
            pass


class Toggle(tk.Canvas):
    """Animated switch bound to a BooleanVar (or its own state)."""

    def __init__(self, parent, theme, variable=None, command=None, surface='CARD', state='normal'):
        self.theme = theme
        self.variable = variable if variable is not None else tk.BooleanVar(value=False)
        self.command = command
        self.surface = surface
        self._state = state
        self._focus = False
        self._job = None
        self._width, self._height = theme.px(42), theme.px(24)
        super().__init__(parent, width=self._width, height=self._height, bd=0, highlightthickness=0, takefocus=1, cursor='hand2' if state == 'normal' else '')
        theme.bind(self, bg=surface)
        theme.register(self)
        self._pos = 1.0 if self.variable.get() else 0.0
        self.variable.trace_add('write', self._sync)
        self.bind('<ButtonPress-1>', self._activate, add='+')
        self.bind('<space>', self._activate, add='+')
        self.bind('<Return>', self._activate, add='+')
        self.bind('<FocusIn>', lambda e: self._set_focus(True), add='+')
        self.bind('<FocusOut>', lambda e: self._set_focus(False), add='+')
        self._draw()

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        if 'state' in options:
            self._state = options.pop('state')
            super().configure(cursor='hand2' if self._state == 'normal' else '')
            self._draw()
        if 'command' in options:
            self.command = options.pop('command')
        if options:
            super().configure(**options)

    config = configure

    def cget(self, key):
        return self._state if key == 'state' else super().cget(key)

    def restyle(self):
        self._draw()

    def _set_focus(self, value):
        self._focus = value
        self._draw()

    def _activate(self, _event=None):
        if self._state != 'normal':
            return 'break'
        self.variable.set(not bool(self.variable.get()))
        if self.command:
            self.command()
        return 'break'

    def _sync(self, *_args):
        target = 1.0 if self.variable.get() else 0.0
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
            self._job = None
        try:
            animate = self.winfo_ismapped()
        except tk.TclError:
            return
        if not animate:
            self._pos = target
            self._draw()
            return
        self._tween(self._pos, target, time.monotonic())

    def _tween(self, start, target, started):
        progress = (time.monotonic() - started) / 0.14
        self._pos = start + (target - start) * ease_out(progress)
        self._draw()
        if progress < 1.0:
            try:
                self._job = self.after(14, lambda: self._tween(start, target, started))
            except tk.TclError:
                self._job = None
        else:
            self._job = None
            self._pos = target
            self._draw()

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            surface = p[self.surface] if self.surface in p else self.surface
            on = bool(self.variable.get())
            disabled = self._state != 'normal'
            if disabled:
                track = p['FIELD']
                border = p['BORDER']
            else:
                track = T.mix(p['TRACK'], p['ACCENT'], max(0.0, min(1.0, self._pos)))
                border = T.mix(p['BORDER'], p['ACCENT'], max(0.0, min(1.0, self._pos)))
            if self._focus and not disabled:
                border = p['ACCENT_HI']
            super().configure(bg=surface)
            draw_round(self, theme, self._width, self._height, self._height // 2, track, border, surface)
            diameter = self._height - theme.px(6)
            travel = self._width - self._height
            x = theme.px(3) + travel * self._pos
            knob = p['TEXT3'] if disabled else ('#FFFFFF' if on or self._pos > 0.5 else p['TEXT2'] if theme.mode == 'dark' else '#FFFFFF')
            photo = theme.circle(diameter, knob)
            if photo is not None:
                self.create_image(x, (self._height - diameter) / 2.0, image=photo, anchor='nw')
                self._knob_photo = photo
            else:
                self.create_oval(x, (self._height - diameter) / 2.0, x + diameter, (self._height + diameter) / 2.0, fill=knob, outline='')
        except tk.TclError:
            pass


class Slider(tk.Canvas):
    """Precision horizontal slider with active electric-blue track fill and hover/focus thumb halo."""

    def __init__(self, parent, theme, from_=0, to=100, variable=None, command=None, surface='CARD', integer=True, state='normal'):
        self.theme = theme
        self.from_, self.to = float(from_), float(to)
        self.variable, self.command, self.surface, self.integer = variable, command, surface, integer
        self._state = state
        self._value = self.from_
        self._busy = False
        self._drag = self._focus = self._hover = False
        super().__init__(parent, height=theme.px(26), width=theme.px(120), bd=0, highlightthickness=0, takefocus=1, cursor='hand2' if state == 'normal' else '')
        self._cw = theme.px(120)
        theme.bind(self, bg=surface)
        theme.register(self)
        if variable is not None:
            try:
                self._value = self._clamp(float(variable.get()))
            except (tk.TclError, ValueError):
                pass
            variable.trace_add('write', self._from_variable)
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<Enter>', lambda e: self._set_hover(True), add='+')
        self.bind('<Leave>', lambda e: self._set_hover(False), add='+')
        self.bind('<ButtonPress-1>', self._on_press, add='+')
        self.bind('<B1-Motion>', self._on_motion, add='+')
        self.bind('<ButtonRelease-1>', self._on_release, add='+')
        self.bind('<Left>', lambda e: self._nudge(-1), add='+')
        self.bind('<Right>', lambda e: self._nudge(1), add='+')
        self.bind('<Down>', lambda e: self._nudge(-1), add='+')
        self.bind('<Up>', lambda e: self._nudge(1), add='+')
        self.bind('<FocusIn>', lambda e: self._set_focus(True), add='+')
        self.bind('<FocusOut>', lambda e: self._set_focus(False), add='+')
        self._draw()

    def _set_hover(self, value):
        if value != self._hover:
            self._hover = value
            self._draw()

    # -- value handling
    def _clamp(self, value):
        value = max(self.from_, min(self.to, value))
        return float(round(value)) if self.integer else value

    def get(self):
        return self._value

    def set(self, value):
        self._apply(self._clamp(float(value)), notify=False)

    def _apply(self, value, notify):
        changed = value != self._value
        self._value = value
        if self.variable is not None and (changed or notify):
            self._busy = True
            try:
                self.variable.set(int(value) if self.integer else value)
            except tk.TclError:
                pass
            finally:
                self._busy = False
        self._draw()
        if notify and changed and self.command:
            self.command(value)

    def _from_variable(self, *_args):
        if self._busy:
            return
        try:
            self._value = self._clamp(float(self.variable.get()))
        except (tk.TclError, ValueError):
            return
        self._draw()

    def _nudge(self, direction):
        if self._state == 'normal':
            span = self.to - self.from_
            step = max(1.0, round(span / 50.0)) if self.integer else span / 50.0
            self._apply(self._clamp(self._value + direction * step), notify=True)
        return 'break'

    def _x_to_value(self, x):
        margin = self._margin()
        span = max(1.0, self._cw - 2 * margin)
        return self._clamp(self.from_ + (self.to - self.from_) * (x - margin) / span)

    def _margin(self):
        return self.theme.px(10)

    def _on_press(self, event):
        if self._state != 'normal':
            return
        try:
            self.focus_set()
        except tk.TclError:
            pass
        self._drag = True
        self._apply(self._x_to_value(event.x), notify=True)

    def _on_motion(self, event):
        if self._drag and self._state == 'normal':
            self._apply(self._x_to_value(event.x), notify=True)

    def _on_release(self, _event=None):
        self._drag = False
        self._draw()

    def _set_focus(self, value):
        self._focus = value
        self._draw()

    def _on_configure(self, event):
        if event.width > 1 and event.width != self._cw:
            self._cw = event.width
            self._draw()

    # -- tk-style API
    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        if 'state' in options:
            self._state = options.pop('state')
            super().configure(cursor='hand2' if self._state == 'normal' else '')
            self._draw()
        if 'command' in options:
            self.command = options.pop('command')
        if 'from_' in options:
            self.from_ = float(options.pop('from_'))
        if 'to' in options:
            self.to = float(options.pop('to'))
        if options:
            super().configure(**options)

    config = configure

    def cget(self, key):
        return self._state if key == 'state' else super().cget(key)

    def restyle(self):
        self._draw()

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            surface = p[self.surface] if self.surface in p else self.surface
            super().configure(bg=surface)
            height = max(theme.px(26), int(self.winfo_height()))
            margin = self._margin()
            width = max(self._cw, margin * 2 + 10)
            centre = height / 2.0
            thickness = theme.px(5)
            disabled = self._state != 'normal'
            span = max(1e-9, self.to - self.from_)
            fraction = (self._value - self.from_) / span
            thumb_x = margin + (width - 2 * margin) * fraction
            track_fill = p['TRACK'] if not disabled else p['FIELD']
            draw_track = lambda x0, x1, colour: self._bar(x0, x1, centre, thickness, colour, surface)
            draw_track(margin, width - margin, track_fill)
            if thumb_x > margin + 1:
                draw_track(margin, thumb_x, p['TEXT3'] if disabled else (p['ACCENT_HI'] if (self._drag or self._hover) else p['ACCENT']))
            active = self._drag or self._focus or self._hover
            if active and not disabled:
                halo = theme.px(22)
                hphoto = theme.circle(halo, p['ACCENT_SOFT'])
                if hphoto is not None:
                    self.create_image(thumb_x - halo / 2.0, centre - halo / 2.0, image=hphoto, anchor='nw')
                    self._halo_photo = hphoto
            diameter = theme.px(18 if (self._drag or self._focus) else (17 if self._hover else 15))
            colour = p['TEXT3'] if disabled else (p['ACCENT_HI'] if active else p['ACCENT'])
            photo = theme.circle(diameter, colour, ring=surface, ring_width=max(1, theme.px(2)))
            if photo is not None:
                self.create_image(thumb_x - diameter / 2.0, centre - diameter / 2.0, image=photo, anchor='nw')
                self._thumb_photo = photo
            else:
                self.create_oval(thumb_x - diameter / 2.0, centre - diameter / 2.0, thumb_x + diameter / 2.0, centre + diameter / 2.0, fill=colour, outline=surface, width=2)
        except tk.TclError:
            pass

    def _bar(self, x0, x1, centre, thickness, colour, surface):
        top = centre - thickness / 2.0
        self.create_rectangle(x0 + thickness / 2.0, top, x1 - thickness / 2.0, top + thickness, fill=colour, outline='')
        for x in (x0, x1 - thickness):
            self.create_oval(x, top, x + thickness, top + thickness, fill=colour, outline='')


class Segmented(tk.Canvas):
    """Pill-shaped segmented control with a sliding indicator and optional count badges."""

    def __init__(self, parent, theme, items, command=None, selected=None, surface='BG', segment_width=120):
        self.theme = theme
        self.segments = [dict(item) for item in items]      # {'key', 'label', optional 'icon', 'count'}
        self.command, self.surface = command, surface
        self.selected = selected if selected is not None else self.segments[0]['key']
        self._segment = theme.px(segment_width)
        self._height = theme.px(40)
        self._x = self._target_x()
        self._job = None
        self._hover = None
        super().__init__(parent, width=self._segment * len(self.segments) + theme.px(8), height=self._height, bd=0, highlightthickness=0, cursor='hand2', takefocus=1)
        theme.bind(self, bg=surface)
        theme.register(self)
        self.bind('<ButtonPress-1>', self._on_click, add='+')
        self.bind('<Motion>', self._on_motion, add='+')
        self.bind('<Leave>', self._on_leave, add='+')
        self.bind('<Left>', lambda e: self._step(-1), add='+')
        self.bind('<Right>', lambda e: self._step(1), add='+')
        self._draw()

    def _index(self, key):
        return next((i for i, item in enumerate(self.segments) if item['key'] == key), 0)

    def _target_x(self):
        return self.theme.px(4) + self._segment * self._index(self.selected)

    def restyle(self):
        self._draw()

    def set_item(self, key, **fields):
        for item in self.segments:
            if item['key'] == key:
                item.update(fields)
        self._draw()

    def select(self, key, animate=True, notify=False):
        if key == self.selected:
            return
        self.selected = key
        target = self._target_x()
        if animate:
            self._tween(self._x, target, time.monotonic())
        else:
            self._x = target
            self._draw()
        if notify and self.command:
            self.command(key)

    def _tween(self, start, target, started):
        progress = (time.monotonic() - started) / 0.16
        self._x = start + (target - start) * ease_out(progress)
        self._draw()
        if progress < 1.0:
            try:
                self._job = self.after(14, lambda: self._tween(start, target, started))
            except tk.TclError:
                self._job = None
        else:
            self._x = target
            self._job = None
            self._draw()

    def _on_click(self, event):
        index = max(0, min(len(self.segments) - 1, int((event.x - self.theme.px(4)) // self._segment)))
        try:
            self.focus_set()
        except tk.TclError:
            pass
        key = self.segments[index]['key']
        if key != self.selected:
            self.select(key, notify=True)

    def _on_motion(self, event):
        index = max(0, min(len(self.segments) - 1, int((event.x - self.theme.px(4)) // self._segment)))
        if index != self._hover:
            self._hover = index
            self._draw()

    def _on_leave(self, _event=None):
        self._hover = None
        self._draw()

    def _step(self, direction):
        index = max(0, min(len(self.segments) - 1, self._index(self.selected) + direction))
        self.select(self.segments[index]['key'], notify=True)
        return 'break'

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            surface = p[self.surface] if self.surface in p else self.surface
            super().configure(bg=surface)
            total = self._segment * len(self.segments) + theme.px(8)
            track_fill = p['CARD_SUB']
            draw_round(self, theme, total, self._height, theme.px(11), track_fill, p['BORDER'], surface)
            inset = theme.px(4)
            self.delete('indicator')
            draw_round(self, theme, self._segment, self._height - inset * 2, theme.px(8), p['ACCENT_SOFT'], T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.65), track_fill, tag='indicator')
            self.move('indicator', self._x, inset)
            for index, item in enumerate(self.segments):
                active = item['key'] == self.selected
                hot = index == self._hover and not active
                ink = p['ACCENT'] if active else (p['TEXT'] if hot else p['TEXT2'])
                centre = inset + self._segment * index + self._segment / 2.0
                text = item['label']
                count = item.get('count')
                glyph = theme.px(15) if item.get('icon') else 0
                gap = theme.px(7) if glyph else 0
                text_w = theme.measure(text, 'body_b')
                badge = theme.measure(str(count), 'caption') + theme.px(14) if count is not None else 0
                badge_gap = theme.px(7) if badge else 0
                total_w = glyph + gap + text_w + badge_gap + badge
                x = centre - total_w / 2.0
                y = self._height / 2.0
                if glyph:
                    icons.draw(self, item['icon'], x + glyph / 2.0, y, glyph, ink, surface=track_fill)
                    x += glyph + gap
                self.create_text(x, y, text=text, anchor='w', fill=ink, font=theme.font('body_b'))
                x += text_w + badge_gap
                if badge:
                    bh = theme.px(18)
                    badge_bg = T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.22) if active else p['FIELD']
                    draw_round(self, theme, badge, bh, bh // 2, badge_bg, None, p['ACCENT_SOFT'] if active else track_fill, tag='b_%d' % index)
                    self.move('b_%d' % index, x, y - bh / 2.0)
                    self.create_text(x + badge / 2.0, y, text=str(count), fill=ink, font=theme.font('caption'))
        except tk.TclError:
            pass


# --------------------------------------------------------------------------------------- inputs
class Field(tk.Frame):
    """Bordered text input: leading icon, hint text, optional clear button, focus ring. Use `.entry` for bindings."""

    def __init__(self, parent, theme, textvariable=None, width=18, icon=None, mono=False, hint=None, justify='left', surface=None, clearable=False):
        super().__init__(parent, bd=0, highlightthickness=1)
        self.theme = theme
        self._focus = False
        self._hover = False
        self._enabled = True
        self._clearable = bool(clearable)
        theme.bind(self, bg='FIELD', highlightbackground='BORDER', highlightcolor='BORDER')
        theme.register(self)
        if icon:
            self.icon = icon_canvas(theme, self, icon, 16, 'TEXT3', 'FIELD')
            self.icon.pack(side='left', padx=(theme.px(10), 0))
        role = 'mono' if mono else 'body'
        self.entry = tk.Entry(self, textvariable=textvariable, width=width, bd=0, relief='flat', highlightthickness=0, justify=justify, font=theme.font(role))
        theme.bind(self.entry, bg='FIELD', fg='TEXT', insertbackground='TEXT', disabledbackground='FIELD', disabledforeground='TEXT3', readonlybackground='FIELD', selectbackground='ACCENT', selectforeground='ACCENT_TEXT')
        self.entry.pack(side='left', fill='x', expand=True, padx=theme.px(9), pady=theme.px(7))
        self._clear_btn = None
        self._clear_shown = False
        if self._clearable:
            side = theme.px(22)
            self._clear_btn = tk.Canvas(self, width=side, height=side, bd=0, highlightthickness=0, cursor='hand2')
            theme.bind(self._clear_btn, bg='FIELD')
            self._clear_btn.restyle = self._draw_clear
            theme.register(self._clear_btn)
            self._clear_btn.bind('<ButtonRelease-1>', lambda e: self._clear_text(), add='+')
        self.variable = textvariable
        self._hint = None
        if hint:
            self._hint = tk.Label(self, text=hint, bd=0, highlightthickness=0, font=theme.font(role), anchor='w')
            theme.bind(self._hint, bg='FIELD', fg='TEXT3')
            self._hint.place(in_=self.entry, x=0, rely=0.5, anchor='w')
            self._hint.bind('<Button-1>', lambda e: self.entry.focus_set(), add='+')
        if textvariable is not None:
            textvariable.trace_add('write', lambda *a: self._sync_state())
        self.entry.bind('<KeyRelease>', lambda e: self._sync_state(), add='+')
        self.entry.bind('<FocusIn>', self._focus_in, add='+')
        self.entry.bind('<FocusOut>', self._focus_out, add='+')
        self.bind('<Enter>', lambda e: self._set_hover(True), add='+')
        self.bind('<Leave>', lambda e: self._set_hover(False), add='+')
        self._sync_state()

    def _draw_clear(self):
        if self._clear_btn is None:
            return
        try:
            c, theme = self._clear_btn, self.theme
            c.delete('all')
            side = theme.px(22)
            icons.draw(c, 'x', side / 2.0, side / 2.0, theme.px(12), theme.p['TEXT3'], surface=theme.p['FIELD'])
        except tk.TclError:
            pass

    def _clear_text(self):
        if not self._enabled:
            return
        if self.variable is not None:
            self.variable.set('')
        else:
            self.entry.delete(0, 'end')
        self._sync_state()
        try:
            self.entry.focus_set()
        except tk.TclError:
            pass

    def _sync_state(self):
        self._update_hint()
        if self._clear_btn is not None:
            try:
                has_text = bool(self.entry.get())
                if has_text and not self._clear_shown:
                    self._clear_shown = True
                    self._clear_btn.pack(side='right', padx=(0, self.theme.px(6)))
                    self._draw_clear()
                elif not has_text and self._clear_shown:
                    self._clear_shown = False
                    self._clear_btn.pack_forget()
            except tk.TclError:
                pass

    def _set_hover(self, value):
        if value != self._hover:
            self._hover = value
            self.restyle()

    def _update_hint(self):
        if self._hint is None:
            return
        try:
            show = not self.entry.get()
            if show:
                self._hint.place(in_=self.entry, x=0, rely=0.5, anchor='w')
            else:
                self._hint.place_forget()
        except tk.TclError:
            pass

    def _focus_in(self, _event=None):
        self._focus = True
        self.restyle()

    def _focus_out(self, _event=None):
        self._focus = False
        self.restyle()

    def restyle(self):
        p = self.theme.p
        try:
            colour = p['ACCENT'] if self._focus else (p['BORDER_HI'] if self._hover else p['BORDER'])
            super().configure(highlightbackground=colour, highlightcolor=colour)
        except tk.TclError:
            pass

    def get(self):
        return self.entry.get()

    def set(self, value):
        self.entry.delete(0, 'end')
        self.entry.insert(0, value)
        self._update_hint()

    def focus_set(self):
        self.entry.focus_set()

    def set_enabled(self, enabled):
        self._enabled = bool(enabled)
        self.entry.configure(state='normal' if enabled else 'disabled')


# --------------------------------------------------------------------------------------- containers
class Card(tk.Frame):
    """Rounded, bordered surface. Put content in `.body`."""

    def __init__(self, parent, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=14, hoverable=False, accent=None):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.theme = theme
        self.surface, self.fill, self.border, self.radius, self.accent = surface, fill, border, radius, accent
        self._size = (0, 0)
        self._hover = False
        self._hoverable = bool(hoverable)
        self._selected = False
        self._outline_override = None
        self._atmo_skip = True          # completely covered by its canvas and body: needs no gradient backdrop
        theme.bind(self, bg=surface)
        theme.register(self)
        self._canvas = tk.Canvas(self, bd=0, highlightthickness=0)
        self._canvas._atmo_redraw = self._draw
        theme.bind(self._canvas, bg=surface)
        self._canvas.place(x=0, y=0, relwidth=1, relheight=1)
        self.body = tk.Frame(self, bd=0, highlightthickness=0)
        theme.bind(self.body, bg=fill)
        inset = theme.px(4)
        self.body.pack(fill='both', expand=True, padx=inset, pady=(inset + (theme.px(2) if accent else 0), inset))
        if pad:
            self.body.configure(padx=theme.px(pad), pady=theme.px(pad))
        self._canvas.bind('<Configure>', self._on_configure, add='+')
        if self._hoverable:
            self.bind('<Enter>', lambda e: self._set_hover(True), add='+')
            self.bind('<Leave>', lambda e: self._set_hover(False), add='+')

    def _set_hover(self, value):
        if value != self._hover:
            self._hover = value
            self._draw()

    def _on_configure(self, event):
        if (event.width, event.height) != self._size and event.width > 4 and event.height > 4:
            self._size = (event.width, event.height)
            self._draw()

    def set_outline(self, token):
        """Override the border colour (selected / hover states); None restores the default."""
        self._outline_override = token
        self._draw()

    def restyle(self):
        self._draw()

    def refresh_corners(self):
        self.theme.refresh_corners(self._canvas)

    def _draw(self):
        try:
            p = self.theme.p
            width, height = self._size
            if width < 5:
                return
            self._canvas.delete('all')
            surface = p[self.surface] if self.surface in p else self.surface
            fill = p[self.fill] if self.fill in p else self.fill
            token = self._outline_override or ('BORDER_HI' if (self._hoverable and self._hover) else self.border)
            border = p[token] if token in p else token
            self._canvas.configure(bg=surface)
            rad = self.theme.px(self.radius)
            draw_round(self._canvas, self.theme, width, height, rad, fill, border, surface)
            if self.accent:
                acc = p[self.accent] if self.accent in p else self.accent
                pad = max(rad, self.theme.px(12))
                if width > pad * 2 + 8:
                    self._canvas.create_rectangle(pad, 1, width - pad, max(2, self.theme.px(2)), fill=acc, outline='')
        except tk.TclError:
            pass


class SlimScrollbar(tk.Canvas):
    """Overlay scrollbar that only draws a thumb when there is something to scroll."""

    def __init__(self, parent, theme, command, surface='BG'):
        super().__init__(parent, width=theme.px(10), bd=0, highlightthickness=0)
        self.theme, self.command, self.surface = theme, command, surface
        self._first, self._last = 0.0, 1.0
        self._drawn = None          # ((thumb px height, bar width, theme mode), thumb top) of the shapes on the canvas
        self._drag_offset = None
        theme.bind(self, bg=surface)
        theme.register(self)
        self.bind('<ButtonPress-1>', self._press, add='+')
        self.bind('<B1-Motion>', self._motion, add='+')
        self.bind('<ButtonRelease-1>', lambda e: setattr(self, '_drag_offset', None), add='+')
        self.bind('<Configure>', lambda e: self._draw(), add='+')

    def set(self, first, last):
        first, last = float(first), float(last)
        if abs(first - self._first) < 1e-5 and abs(last - self._last) < 1e-5 and self._drawn is not None:
            return
        self._first, self._last = first, last
        if self._drawn is not None and self.needed():
            # same thumb size: slide the existing shapes instead of deleting and recreating them on every wheel step
            top, bottom = self._thumb()
            key = (int(bottom - top), self.winfo_width(), self.theme.mode)
            if key == self._drawn[0]:
                try:
                    self.move('shape', 0, top - self._drawn[1])
                    self._drawn = (key, top)
                    return
                except tk.TclError:
                    pass
        self._draw()

    def needed(self):
        return self._last - self._first < 0.999

    def restyle(self):
        self._draw()

    def _thumb(self):
        height = max(1, self.winfo_height())
        top = self._first * height
        bottom = max(top + self.theme.px(28), self._last * height)
        return top, min(height, bottom)

    def _press(self, event):
        top, bottom = self._thumb()
        height = max(1, self.winfo_height())
        if top <= event.y <= bottom:
            self._drag_offset = event.y - top
        else:
            span = self._last - self._first
            self.command('moveto', max(0.0, min(1.0 - span, event.y / height - span / 2.0)))
            self._drag_offset = (bottom - top) / 2.0

    def _motion(self, event):
        if self._drag_offset is None:
            return
        height = max(1, self.winfo_height())
        span = self._last - self._first
        self.command('moveto', max(0.0, min(1.0 - span, (event.y - self._drag_offset) / height)))

    def _draw(self):
        try:
            self.delete('all')
            self._drawn = None
            p = self.theme.p
            width = max(4, self.winfo_width())
            height = max(4, self.winfo_height())
            surface = p[self.surface] if self.surface in p else self.surface
            super().configure(bg=surface)
            atmo = self.theme.atmosphere
            surf_low = str(surface).lower()
            is_bg = surf_low in (str(p['BG']).lower(), str(p['SIDEBAR']).lower())
            if atmo is not None and atmo.enabled and ImageTk is not None and is_bg:
                crop = atmo.crop_for(self, width, height)
                if crop is not None:
                    self._atmo_redraw = self._draw
                    self._bg_photo = ImageTk.PhotoImage(crop, master=self)
                    self.create_image(0, 0, image=self._bg_photo, anchor='nw', tags=('bg',))
            if not self.needed():
                return
            top, bottom = self._thumb()
            inset = self.theme.px(2)
            draw_round(self, self.theme, width - inset * 2, max(4, int(bottom - top)), (width - inset * 2) // 2, p['BORDER_HI'], None, surface)
            self.move('shape', inset, top)
            self._drawn = ((int(bottom - top), self.winfo_width(), self.theme.mode), top)
        except tk.TclError:
            pass


class ScrollArea(tk.Frame):
    """Vertically scrolling container.

    - `flow=False`: wraps a solid surface (`CARD` scrollers & dialogs) using a child `.inner` Frame.
    - `flow=True`: page-level transparent scroller on the fixed root wallpaper (`inner is canvas`); only
      foreground items move via `place_configure(y=y0 - scroll_y)` while `'bg'` remains stationary.
    """

    def __init__(self, parent, theme, surface='BG', padx=0, pady=0, width=None, height=None, flow=False):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.theme = theme
        self.flow = bool(flow)
        self._padx, self._pady = int(padx), int(pady)
        self._scroll_y = 0
        self._content_h = 0
        self._vp_w = 0
        self._vp_h = 0
        self._slide_dx = 0
        self._flow_items = []
        self._layout_fn = None
        self._layout_job = None
        self._yscroll_unit = 0
        theme.bind(self, bg=surface)
        opts = {}
        if width:
            opts['width'] = width
        if height:
            opts['height'] = height
        self.canvas = tk.Canvas(self, bd=0, highlightthickness=0, **opts)
        theme.bind(self.canvas, bg=surface)
        self.canvas.pack(side='left', fill='both', expand=True)
        self._bar_shown = False

        if self.flow:
            self.inner = self.canvas
            if theme.atmosphere is not None:
                theme.atmosphere.register_canvas(self.canvas, tag='bg')
            self._orig_canvas_cfg = self.canvas.configure
            self.canvas.configure = self._flow_canvas_configure
            self.canvas.config = self._flow_canvas_configure
            self.canvas.yview = self._flow_yview
            self.canvas.yview_moveto = self._flow_yview_moveto
            self.canvas.yview_scroll = self._flow_yview_scroll
            self.canvas.canvasy = lambda y=0: self._scroll_y + float(y)
            self.scrollbar = SlimScrollbar(self, theme, self._flow_yview, surface)
            self.canvas.bind('<Configure>', self._flow_canvas_changed, add='+')
        else:
            self.inner = tk.Frame(self.canvas, bd=0, highlightthickness=0)
            theme.bind(self.inner, bg=surface)
            if padx or pady:
                self.inner.configure(padx=padx, pady=pady)
            self._window = self.canvas.create_window((0, 0), window=self.inner, anchor='nw')
            self.scrollbar = SlimScrollbar(self, theme, self.canvas.yview, surface)
            self.canvas.configure(yscrollcommand=self._scrolled)
            self.inner.bind('<Configure>', self._inner_changed, add='+')
            self.canvas.bind('<Configure>', self._canvas_changed, add='+')

    # -- flow (zero-container fixed wallpaper scrolling)
    def _flow_canvas_configure(self, cnf=None, **kw):
        opts = dict(cnf or {}, **kw)
        if 'yscrollincrement' in opts:
            try:
                self._yscroll_unit = int(opts.pop('yscrollincrement'))
            except (TypeError, ValueError):
                pass
        if opts:
            return self._orig_canvas_cfg(**opts)
        return None

    def set_layout(self, fn):
        """Register layout callback `fn(content_w, padx, pady) -> (total_h, [(widget, x, y0, w, h_or_none), ...])`."""
        self._layout_fn = fn
        self.relayout(force=True)

    def relayout(self, force=False):
        if not self.flow or self._layout_fn is None:
            return
        if force:
            if self._layout_job is not None:
                try:
                    self.after_cancel(self._layout_job)
                except tk.TclError:
                    pass
                self._layout_job = None
            self._do_layout()
            return
        if self._layout_job is not None:
            return
        try:
            self._layout_job = self.after(15, self._do_layout)
        except tk.TclError:
            self._layout_job = None

    def _do_layout(self):
        self._layout_job = None
        if not self.flow or self._layout_fn is None:
            return
        try:
            vw = int(self.canvas.winfo_width())
            vh = int(self.canvas.winfo_height())
        except tk.TclError:
            return
        if vw < 20:
            vw = max(400, int(self.winfo_width() or 800))
        if vh < 20:
            vh = max(300, int(self.winfo_height() or 600))
        self._vp_w, self._vp_h = vw, vh
        cw = max(120, vw - 2 * self._padx)
        total_h, items = self._layout_fn(cw, self._padx, self._pady)
        self._content_h = max(0, int(total_h))
        self._flow_items = list(items)
        self._apply_flow_scroll()

    def set_slide_offset(self, dx):
        dx = int(dx)
        if dx == self._slide_dx:
            return
        self._slide_dx = dx
        if self.flow:
            sy = self._scroll_y
            for w, x, y0, _wd, _ht in self._flow_items:
                try:
                    w.place_configure(x=x + dx, y=y0 - sy)
                except tk.TclError:
                    pass

    def _apply_flow_scroll(self):
        sy = max(0, min(max(0, self._content_h - self._vp_h), int(self._scroll_y)))
        self._scroll_y = sy
        dx = self._slide_dx
        for w, x, y0, wd, ht in self._flow_items:
            try:
                kw = {'x': x + dx, 'y': y0 - sy, 'width': wd}
                if ht is not None:
                    kw['height'] = ht
                w.place(**kw)
                if hasattr(w, 'refresh_corners'):
                    w.refresh_corners()
                elif isinstance(w, tk.Canvas):
                    self.theme.refresh_corners(w)
            except tk.TclError:
                pass
        first, last = self._flow_fraction()
        self._scrolled(first, last)

    def _flow_fraction(self):
        total = max(1, self._content_h, self._vp_h)
        if self._content_h <= self._vp_h or self._vp_h <= 0:
            return (0.0, 1.0)
        first = max(0.0, min(1.0, self._scroll_y / float(total)))
        last = max(first, min(1.0, (self._scroll_y + self._vp_h) / float(total)))
        return (first, last)

    def _flow_yview(self, *args):
        if not args:
            return self._flow_fraction()
        cmd = args[0]
        if cmd == 'moveto':
            self._flow_yview_moveto(args[1])
        elif cmd == 'scroll':
            self._flow_yview_scroll(args[1], args[2])
        return None

    def _flow_yview_moveto(self, fraction):
        try:
            frac = float(fraction)
        except (TypeError, ValueError):
            return
        total = max(1, self._content_h)
        self._scroll_y = int(round(max(0.0, min(1.0, frac)) * total))
        self._apply_flow_scroll()

    def _flow_yview_scroll(self, n, what):
        try:
            amount = int(n)
        except (TypeError, ValueError):
            return
        if what == 'pages':
            step = amount * max(40, int(self._vp_h * 0.85))
        elif self._yscroll_unit == 1:
            step = amount
        else:
            step = amount * self.theme.px(28)
        self._scroll_y += step
        self._apply_flow_scroll()

    def _flow_canvas_changed(self, event):
        if event.width > 10 and (event.width != self._vp_w or event.height != self._vp_h):
            self._vp_w, self._vp_h = event.width, event.height
            self._do_layout()

    def scroll_y(self):
        """Current vertical scroll offset in pixels (>= 0)."""
        if self.flow:
            return max(0, int(self._scroll_y))
        try:
            return max(0, int(round(float(self.canvas.canvasy(0)))))
        except (tk.TclError, AttributeError, ValueError, TypeError):
            return 0

    def _scrolled(self, first, last):
        needed = float(last) - float(first) < 0.999
        try:
            if needed != self._bar_shown:
                self._bar_shown = needed          # place()/place_forget() only when visibility really changes
                if needed:
                    self.scrollbar.place(relx=1.0, rely=0.0, relheight=1.0, anchor='ne')
                else:
                    self.scrollbar.place_forget()
        except tk.TclError:
            pass
        self.scrollbar.set(first, last)

    def _inner_changed(self, _event=None):
        try:
            self._sync_window_height()
            self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        except tk.TclError:
            pass

    def _canvas_changed(self, event):
        try:
            self.canvas.itemconfigure(self._window, width=event.width)
            self._sync_window_height(event.height)
            self.canvas.configure(scrollregion=self.canvas.bbox('all'))
        except tk.TclError:
            pass

    def _sync_window_height(self, canvas_h=None):
        try:
            cv_h = canvas_h if canvas_h is not None else int(self.canvas.winfo_height())
            req_h = int(self.inner.winfo_reqheight())
            if cv_h > 10 and req_h < cv_h:
                self.canvas.itemconfigure(self._window, height=cv_h)
            else:
                self.canvas.itemconfigure(self._window, height=0)
        except tk.TclError:
            pass

    def fit(self, max_height):
        """Size the viewport to its content (up to max_height); used by dialogs."""
        if self.flow:
            self._do_layout()
            try:
                self.canvas.configure(height=min(max(1, self._content_h), max_height))
            except tk.TclError:
                pass
            return
        try:
            self.inner.update_idletasks()
            self.canvas.configure(height=min(max(1, self.inner.winfo_reqheight()), max_height))
        except tk.TclError:
            pass

    def scroll_top(self):
        if self.flow:
            self._flow_yview_moveto(0.0)
            return
        try:
            self.canvas.yview_moveto(0)
        except tk.TclError:
            pass


# --------------------------------------------------------------------------------------- tooltip
class Tooltip:
    """Delayed, theme-aware hover hint."""

    def __init__(self, widget, text, theme):
        self.widget, self.text, self.theme = widget, text, theme
        self.job = self.tip = None
        widget.bind('<Enter>', self._schedule, add='+')
        widget.bind('<Leave>', self._hide, add='+')
        widget.bind('<ButtonPress>', self._hide, add='+')

    def _schedule(self, _event=None):
        self._hide()
        try:
            self.job = self.widget.after(500, self._show)
        except tk.TclError:
            self.job = None

    def _show(self):
        self.job = None
        try:
            theme, p = self.theme, self.theme.p
            tip = tk.Toplevel(self.widget)
            tip._no_round = True
            tip.withdraw()
            tip.overrideredirect(True)
            tip.configure(bg=p['BORDER_HI'])
            body = tk.Label(tip, text=self.text, bg=p['CARD_HI'], fg=p['TEXT'], font=theme.font('small'), padx=theme.px(11), pady=theme.px(7), justify='left', wraplength=theme.px(300), bd=0, highlightthickness=0)
            body.pack(padx=1, pady=1)
            tip.update_idletasks()
            sw, sh = self.widget.winfo_screenwidth(), self.widget.winfo_screenheight()
            tw, th = tip.winfo_reqwidth(), tip.winfo_reqheight()
            x = self.widget.winfo_pointerx() + theme.px(14)
            y = self.widget.winfo_pointery() + theme.px(18)
            if x + tw > sw - theme.px(12):
                x = max(theme.px(8), self.widget.winfo_pointerx() - tw - theme.px(10))
            if y + th > sh - theme.px(44):
                y = max(theme.px(8), self.widget.winfo_pointery() - th - theme.px(10))
            tip.geometry('+%d+%d' % (x, y))
            tip.deiconify()
            self.tip = tip
        except tk.TclError:
            self.tip = None

    def _hide(self, _event=None):
        if self.job:
            try:
                self.widget.after_cancel(self.job)
            except tk.TclError:
                pass
            self.job = None
        if self.tip is not None:
            try:
                self.tip.destroy()
            except tk.TclError:
                pass
            self.tip = None


# --------------------------------------------------------------------------------------- dialog
class Dialog:
    """Modal window: header strip, scrolling body, always-visible footer, fade-in, Esc to close."""

    def __init__(self, ui, title, width=480, subtitle=None, max_height=None):
        self.ui, self.theme = ui, ui.theme
        theme = self.theme
        self.result = None
        self.closed = False
        root = ui.root
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        self.width = min(theme.px(width), max(theme.px(340), screen_w - theme.px(48)))
        self.max_height = max_height or max(theme.px(260), screen_h - theme.px(220))
        self.top = tk.Toplevel(root)
        self.top._no_round = True
        self.top.withdraw()
        self.top.title(title)
        theme.bind(self.top, bg='BG')
        try:
            self.top.transient(root)
            self.top.resizable(False, False)
        except tk.TclError:
            pass
        self.top.bind('<Escape>', lambda e: self.close(None), add='+')
        self.top.protocol('WM_DELETE_WINDOW', lambda: self.close(None))

        head_wrap = frame(theme, self.top, 'CARD_SUB')
        head_wrap.pack(side='top', fill='x')
        head = frame(theme, head_wrap, 'CARD_SUB')
        head.pack(fill='x', padx=theme.px(22), pady=(theme.px(16), theme.px(14)))
        title_row = frame(theme, head, 'CARD_SUB')
        title_row.pack(fill='x')
        label(theme, title_row, title, 'h2', 'TEXT', 'CARD_SUB', anchor='w').pack(side='left', fill='x', expand=True)
        RButton(title_row, theme, '', lambda: self.close(None), kind='icon', icon='x', size='small', surface='CARD_SUB', tooltip='Close (Esc)').pack(side='right')
        if subtitle:
            sub = label(theme, head, subtitle, 'small', 'TEXT2', 'CARD_SUB', justify='left', anchor='w')
            sub.pack(anchor='w', fill='x', pady=(theme.px(4), 0))
            autowrap(sub, 0, 200)
        separator(theme, head_wrap, 'BORDER').pack(fill='x')

        footer_wrap = frame(theme, self.top, 'CARD_SUB')
        footer_wrap.pack(side='bottom', fill='x')
        separator(theme, footer_wrap, 'BORDER').pack(fill='x')
        self.footer = frame(theme, footer_wrap, 'CARD_SUB')
        self.footer.pack(fill='x', padx=theme.px(22), pady=theme.px(14))

        self.scroll = ScrollArea(self.top, theme, 'BG', width=self.width - theme.px(44))
        self.scroll.pack(side='top', fill='both', expand=True, padx=(theme.px(22), theme.px(10)), pady=(theme.px(12), theme.px(12)))
        self.body = self.scroll.inner
        self.body.configure(padx=0, pady=0)
        self._extra_registered = False
        self.primary = None
        self._parent_dialog = None
        self.top.bind('<Return>', self._on_return, add='+')

    def add_button(self, text, command, kind='secondary', icon=None):
        button = RButton(self.footer, self.theme, text, command, kind=kind, icon=icon, surface='CARD_SUB')
        button.pack(side='right', padx=(self.theme.px(8), 0))
        if kind in ('primary', 'danger') and self.primary is None:
            self.primary = button
        return button

    def _on_return(self, event=None):
        widget = getattr(event, 'widget', None)
        if widget is not None and str(widget.winfo_class()) in ('Text',):
            return None
        if self.primary is not None and self.primary.cget('state') == 'normal':
            self.primary.invoke()
            return 'break'
        return None

    def show(self, focus=None):
        theme = self.theme
        root = self.ui.root
        try:
            screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
            self.scroll.fit(self.max_height)
            self.top.update_idletasks()
            width = min(screen_w - theme.px(32), max(self.top.winfo_reqwidth(), self.width))
            max_win_h = max(theme.px(280), screen_h - theme.px(76))
            height = min(self.top.winfo_reqheight(), self.max_height + theme.px(160), max_win_h)
            x = root.winfo_rootx() + (root.winfo_width() - width) // 2
            y = root.winfo_rooty() + (root.winfo_height() - height) // 2
            x = max(0, min(x, screen_w - width))
            y = max(0, min(y, screen_h - height - theme.px(40)))
            self.top.geometry('%dx%d+%d+%d' % (width, height, x, y))
        except tk.TclError:
            pass
        self.ui.register_scroll(self.scroll.canvas)
        self._extra_registered = True
        animate = self.ui.animations_enabled() and os.name == 'nt'
        try:
            if animate:
                self.top.attributes('-alpha', 0.0)
            self.top.deiconify()
            self.ui._apply_window_icon(self.top)
            self.ui.style_titlebar(self.top)
            if animate:
                self._fade(time.monotonic())
        except tk.TclError:
            pass
        stack = self.ui.dialog_stack
        self._parent_dialog = stack[-1] if stack else None
        stack.append(self)
        try:
            self.top.wait_visibility()
            self.top.grab_set()
        except tk.TclError:
            pass
        try:
            (focus or self.top).focus_set()
        except tk.TclError:
            pass

    def _fade(self, started):
        progress = (time.monotonic() - started) / 0.14
        try:
            self.top.attributes('-alpha', min(1.0, ease_out(progress)))
            if progress < 1.0 and not self.closed:
                self.top.after(14, lambda: self._fade(started))
        except tk.TclError:
            pass

    def wait(self):
        try:
            self.top.wait_window()
        except tk.TclError:
            pass
        return self.result

    def close(self, result=None):
        if self.closed:
            return
        self.closed = True
        self.result = result
        if self._extra_registered:
            self.ui.unregister_scroll(self.scroll.canvas)
        try:
            self.top.grab_release()
        except tk.TclError:
            pass
        stack = self.ui.dialog_stack
        if self in stack:
            stack.remove(self)
        try:
            self.top.destroy()
        except tk.TclError:
            pass
        parent = self._parent_dialog
        if parent is not None and not parent.closed:
            try:
                parent.top.grab_set()
                parent.top.focus_set()
            except tk.TclError:
                pass
        else:
            try:
                self.ui.root.focus_set()
            except tk.TclError:
                pass
        callback, self._on_closed = getattr(self, '_on_closed', None), None
        if callback:
            callback(result)

    def on_closed(self, callback):
        """Call callback(result) after the dialog closes (any way: button, Esc, window close)."""
        self._on_closed = callback

    @property
    def dead(self):
        return self.closed
