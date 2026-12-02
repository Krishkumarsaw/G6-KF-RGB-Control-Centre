"""The live keyboard preview: a rounded 'stage' with the real 3-D keyboard renderer on top.

The stage keeps a fixed aspect ratio so the whole keyboard is always visible, re-renders only when its size
settles, and repaints only the cheap colour overlay while an animation plays.
"""
import tkinter as tk

from PIL import Image, ImageDraw

import theme as T
from keyboard_3d import Keyboard3DRenderer
from ui_inputs import clip_text

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

ASPECT = 2.55
RESIZE_DELAY_MS = 130


def stage_image(width, height, radius, top, bottom, border, surface):
    """Anti-aliased rounded gradient panel as an opaque RGB PIL image, composited on `surface`: a colour or an
    RGB image of the same size (the gradient field under the stage). Opaque on purpose: alpha corners were drawn as
    Tk's default grey on Windows."""
    ss = 2
    big_w, big_h = width * ss, height * ss
    if isinstance(surface, Image.Image):
        base = surface.convert('RGB').resize((big_w, big_h), getattr(Image, 'Resampling', Image).BILINEAR)
    else:
        base = Image.new('RGB', (big_w, big_h), surface)
    column = Image.new('RGB', (1, big_h))
    top_rgb, bottom_rgb = T.rgb(top), T.rgb(bottom)
    column.putdata([tuple(int(round(a + (b - a) * (y / max(1, big_h - 1)))) for a, b in zip(top_rgb, bottom_rgb)) for y in range(big_h)])
    gradient = column.resize((big_w, big_h))
    mask = Image.new('L', (big_w, big_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, big_w - 1, big_h - 1), radius=radius * ss, fill=255)
    base.paste(gradient, (0, 0), mask)
    ImageDraw.Draw(base).rounded_rectangle((0, 0, big_w - 1, big_h - 1), radius=radius * ss, outline=border, width=ss)
    resample = getattr(Image, 'Resampling', Image).LANCZOS
    return base.resize((width, height), resample)


class KeyboardStage(tk.Frame):
    """Frame that owns one preview canvas. Use .refresh() after a colour change, .refresh_caption() after a mode change."""

    def __init__(self, parent, ui, page, max_height=380, min_height=150, surface='BG'):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.ui, self.page, self.surface = ui, page, surface
        theme = ui.theme
        self.theme = theme
        self.max_height, self.min_height = theme.px(max_height), theme.px(min_height)
        theme.bind(self, bg=surface)
        theme.register(self)
        self.canvas = tk.Canvas(self, height=self.min_height, bd=0, highlightthickness=0)
        self.canvas._atmo_redraw = self._field_changed      # re-composite the panel when the gradient behind it changes
        theme.bind(self.canvas, bg=surface)
        self.canvas.pack(fill='x')
        self._renderer = None
        self._requested = None
        self._stage_key = None
        self._caption_sig = None
        self._stage_photo = None
        self._job = None
        self._size = (0, 0)
        self.bind('<Configure>', self._on_frame, add='+')
        self.canvas.bind('<Configure>', self._on_canvas, add='+')
        page.stages.append(self)

    # -- sizing
    def _on_frame(self, event):
        if event.width < 40:
            return
        target = int(max(self.min_height, min(self.max_height, event.width / ASPECT)))
        try:
            if abs(target - int(self.canvas.winfo_reqheight())) > 1:
                self.canvas.configure(height=target)
        except tk.TclError:
            pass

    def _on_canvas(self, event):
        size = (event.width, event.height)
        if size == self._size or event.width < 60 or event.height < 60:
            return
        self._size = size
        if self._job:
            try:
                self.after_cancel(self._job)
            except tk.TclError:
                pass
        self._job = self.after(RESIZE_DELAY_MS, self.render)

    # -- painting
    def restyle(self):
        self._stage_key = None
        if self._size[0] >= 60:
            self._draw_stage()
            self.refresh_caption()

    def render(self):
        """Full repaint at the current size (stage, keyboard mesh, caption). Cheap no-op while hidden."""
        self._job = None
        canvas = self.canvas
        try:
            if not canvas.winfo_exists():
                return
            width, height = int(canvas.winfo_width()), int(canvas.winfo_height())
        except tk.TclError:
            return
        if width < 60 or height < 60 or not self.ui.preview_active(self):
            return
        self._size = (width, height)
        self._draw_stage()
        if self._renderer is None:
            self._renderer = Keyboard3DRenderer(canvas)
            self._renderer.async_build = True          # heavy 3D build runs on a worker thread, never on the UI thread
            self._renderer.on_ready = self._build_ready
        self._renderer.request(width, height)          # no-op when the size is unchanged
        self._requested = (width, height)
        self.refresh()
        self.refresh_caption()
        canvas.tag_lower('stage')
        canvas.tag_raise('caption')

    def show(self):
        """Called when the page becomes visible: repaint if the size changed while hidden."""
        try:
            self.canvas.update_idletasks()
            width, height = int(self.canvas.winfo_width()), int(self.canvas.winfo_height())
        except tk.TclError:
            return
        if self._renderer is None or (width, height) != self._requested:
            self._size = (0, 0)
            self.render()
        else:
            self.refresh()
            self.refresh_caption()

    def refresh(self):
        renderer = self._renderer
        if renderer is None or not self.ui.preview_active(self):
            return
        app = self.ui.app
        try:
            renderer.update(app.preview_color, app.light_on)
            self.canvas.tag_lower('stage')
        except tk.TclError:
            pass

    def _field_changed(self):
        self._stage_key = None
        self._draw_stage()
        try:
            self.canvas.tag_raise('caption')
        except tk.TclError:
            pass

    def _build_ready(self, _renderer):
        """A background build finished: paint it with the app's *current* colour/lighting (never a stale one)."""
        self.refresh()
        try:
            self.canvas.tag_lower('stage')
            self.canvas.tag_raise('caption')
        except tk.TclError:
            pass

    def _draw_stage(self):
        canvas, theme, p = self.canvas, self.theme, self.theme.p
        width, height = int(canvas.winfo_width()), int(canvas.winfo_height())
        if width < 60 or height < 60:
            return
        surface = p[self.surface] if self.surface in p else self.surface
        atmosphere = theme.atmosphere
        backdrop, where = None, None
        if atmosphere is not None and surface.lower() == p['BG'].lower():
            where = atmosphere.signature(canvas)
            if where is not None:
                backdrop = atmosphere.crop_for(canvas, width, height)   # the gradient field under the stage
        key = (width, height, theme.mode, where)
        if backdrop is None:
            canvas.configure(bg=surface)
        if key == self._stage_key and canvas.find_withtag('stage'):
            return
        self._stage_key = key
        from ui_kit import swap_begin, swap_end
        swap_begin(canvas, scope='stage', old_tag='_old_stage', clear_tags=('stage',))
        try:
            photo = None
            if ImageTk is not None:
                try:
                    photo = ImageTk.PhotoImage(stage_image(width, height, theme.px(14), p['STAGE_HI'], p['STAGE'], p['BORDER'], backdrop if backdrop is not None else surface), master=canvas)
                except Exception:
                    photo = None
            if photo is not None:
                self._stage_photo = photo
                canvas.create_image(0, 0, image=photo, anchor='nw', tags=('stage',))
            else:
                canvas.create_rectangle(0, 0, width, height, fill=p['STAGE'], outline=p['BORDER'], tags=('stage',))
            canvas.tag_lower('stage')
        finally:
            swap_end(canvas, '_old_stage')

    def refresh_caption(self):
        canvas, theme, p = self.canvas, self.theme, self.theme.p
        try:
            width = int(canvas.winfo_width())
            if width < 120:
                return
            title, detail = self.ui.stage_caption()
            sig = (width, title, detail, bool(self.ui.app.light_on), theme.mode)
            if sig == self._caption_sig and canvas.find_withtag('caption'):
                return
            self._caption_sig = sig
            font_b, font_s = theme.font('small_b'), theme.font('small')
            pad_x, height = theme.px(12), theme.px(28)
            title = clip_text(theme, title, 'small_b', width // 2)
            detail = clip_text(theme, detail, 'small', width // 3)
            title_w, detail_w = theme.measure(title, 'small_b'), theme.measure(detail, 'small') if detail else 0
            gap = theme.px(8) if detail else 0
            total = theme.px(14) + pad_x * 2 + title_w + gap + detail_w
            x0, y0 = theme.px(14), theme.px(14)
            from ui_kit import draw_round, swap_begin, swap_end
            swap_begin(canvas, scope='caption', old_tag='_old_cap', clear_tags=('caption', 'shape'))
            try:
                draw_round(canvas, theme, total, height, height // 2, p['CARD'], p['BORDER'], p['STAGE_HI'], tag='caption')
                canvas.move('caption', x0, y0)
                dot = p['OK'] if self.ui.app.light_on else p['TEXT3']
                r = theme.px(4)
                canvas.create_oval(x0 + pad_x, y0 + height / 2.0 - r, x0 + pad_x + 2 * r, y0 + height / 2.0 + r, fill=dot, outline='', tags=('caption',))
                tx = x0 + pad_x + 2 * r + theme.px(8)
                canvas.create_text(tx, y0 + height / 2.0, text=title, anchor='w', fill=p['TEXT'], font=font_b, tags=('caption',))
                if detail:
                    canvas.create_text(tx + title_w + gap, y0 + height / 2.0, text=detail, anchor='w', fill=p['TEXT2'], font=font_s, tags=('caption',))
                canvas.tag_raise('caption')
            finally:
                swap_end(canvas, '_old_cap')
        except tk.TclError:
            pass
