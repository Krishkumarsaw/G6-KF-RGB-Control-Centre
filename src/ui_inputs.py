"""Input widgets for the Premium Minimal kit: dropdown, number field, colour wheel, swatches, pill, colour editor.

Everything draws from theme tokens (see ui_kit.Theme), so a theme switch is a data change.
"""
import colorsys
import time
import tkinter as tk

import colorwheel
import icons
import theme as T
from ui_kit import Tooltip, draw_round, ease_out, frame, label, RButton, Field, swap_begin, swap_end, workarea_for

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

__all__ = ['Select', 'NumberField', 'ColorWheel', 'SwatchRow', 'Pill', 'ColorEditor', 'ListButton', 'Reflow', 'clip_text']


def clip_text(theme, text, role, max_width):
    """Shorten `text` with an ellipsis so it fits max_width pixels."""
    text = str(text)
    if max_width <= 0 or theme.measure(text, role) <= max_width:
        return text
    low, high = 0, len(text)
    while low < high:
        mid = (low + high + 1) // 2
        if theme.measure(text[:mid].rstrip() + '…', role) <= max_width:
            low = mid
        else:
            high = mid - 1
    return text[:low].rstrip() + '…' if low else '…'


def _surface(theme, token):
    return theme.p[token] if token in theme.p else token


# ------------------------------------------------------------------------------------------ Select
class Select(tk.Canvas):
    """Dropdown. Shows the current value; a click opens a themed list popup (scrolls when long)."""
    ROW = 30
    _OPEN = None

    @classmethod
    def close_all(cls, exclude=None):
        current = cls._OPEN
        if current is not None and current is not exclude:
            cls._OPEN = None
            try:
                current.close()
            except Exception:
                pass

    @classmethod
    def _on_theme_interaction(cls, widget=None):
        current = cls._OPEN
        if current is None or widget is current:
            return
        if widget is getattr(current, '_list', None) or widget is getattr(current, '_popup', None):
            return
        cls.close_all()

    @classmethod
    def _on_global_press(cls, widget=None, event=None):
        current = cls._OPEN
        if current is None:
            return
        if widget is current:
            return
        pop = getattr(current, '_popup', None)
        lst = getattr(current, '_list', None)
        if widget is lst or widget is pop or (widget is not None and pop is not None and getattr(widget, 'winfo_toplevel', lambda: None)() is pop):
            if event is not None and pop is not None and getattr(event, 'x_root', None) is not None:
                try:
                    px, py = pop.winfo_rootx(), pop.winfo_rooty()
                    pw, ph = pop.winfo_width(), pop.winfo_height()
                    if not (px <= event.x_root <= px + pw and py <= event.y_root <= py + ph):
                        cls.close_all()
                except tk.TclError:
                    cls.close_all()
            return
        cls.close_all()

    @classmethod
    def wheel_at(cls, event, direction=None):
        current = cls._OPEN
        if current is None:
            return False
        pop = getattr(current, '_popup', None)
        if pop is None:
            return False
        try:
            rx, ry = int(pop.winfo_rootx()), int(pop.winfo_rooty())
            rw, rh = int(pop.winfo_width()), int(pop.winfo_height())
            if rx <= int(event.x_root) <= rx + rw and ry <= int(event.y_root) <= ry + rh:
                current._list_wheel(event, direction)
                return True
        except (tk.TclError, TypeError, ValueError):
            pass
        return False

    def __init__(self, parent, theme, values=(), variable=None, command=None, surface='CARD', width=180, placeholder='Select…', max_rows=8, icon=None, tooltip=None, direction='auto'):
        self.theme = theme
        self.values = list(values)
        self.variable = variable if variable is not None else tk.StringVar(value='')
        self.command, self.surface, self.placeholder, self.max_rows, self.icon = command, surface, placeholder, max_rows, icon
        self.direction = direction if direction in ('auto', 'up', 'down') else 'auto'
        self._state = 'normal'
        self._hover = self._focus = False
        self._popup = self._list = None
        self._hot = -1
        self._offset = 0
        self._visible_count = 0
        self._open_upward = False
        self._prev_grab = None
        self._focus_loss_job = None
        self._anim_job = None
        self._outside = self._moved = self._esc_bind = self._unmap_bind = self._deact_bind = None
        self._draw_sig = None
        self._cw, self._ch = theme.px(width), theme.px(36)
        super().__init__(parent, width=self._cw, height=self._ch, bd=0, highlightthickness=0, takefocus=1, cursor='hand2')
        if not getattr(theme, '_select_hooked', False):
            theme.on_interaction(Select._on_theme_interaction)
            theme.set_popup_dismiss(Select._on_global_press)
            theme._select_hooked = True
        theme.bind(self, bg=surface)
        theme.register(self)
        self.variable.trace_add('write', lambda *a: self._draw())
        self.bind('<Enter>', lambda e: self._set(hover=True), add='+')
        self.bind('<Leave>', lambda e: self._set(hover=False), add='+')
        self.bind('<FocusIn>', self._on_focus_in, add='+')
        self.bind('<FocusOut>', self._on_focus_out, add='+')
        self.bind('<ButtonPress-1>', self._on_press, add='+')
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<space>', self._on_trigger_activate, add='+')
        self.bind('<Return>', self._on_trigger_activate, add='+')
        self.bind('<Escape>', self._on_trigger_escape, add='+')
        self.bind('<Down>', lambda e: self._on_trigger_arrow(1), add='+')
        self.bind('<Up>', lambda e: self._on_trigger_arrow(-1), add='+')
        self.bind('<Home>', lambda e: self._list_key(-10 ** 6) if self._popup is not None else None, add='+')
        self.bind('<End>', lambda e: self._list_key(10 ** 6) if self._popup is not None else None, add='+')
        self.bind('<Prior>', lambda e: self._list_key(-self._visible_rows()) if self._popup is not None else None, add='+')
        self.bind('<Next>', lambda e: self._list_key(self._visible_rows()) if self._popup is not None else None, add='+')
        self.bind('<Destroy>', lambda e: self.close(), add='+')
        if tooltip:
            Tooltip(self, tooltip, theme)
        self._draw()

    # -- public API (ttk.Combobox-like)
    def get(self):
        return self.variable.get()

    def set(self, value):
        self.variable.set(value)

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        changed = False
        if 'values' in options:
            new_vals = list(options.pop('values'))
            if new_vals != self.values:
                self.values = new_vals
                changed = True
        if 'state' in options:
            new_st = options.pop('state')
            if new_st != self._state:
                self._state = new_st
                super().configure(cursor='hand2' if self._state == 'normal' else '')
                changed = True
        if 'command' in options:
            self.command = options.pop('command')
        if options:
            super().configure(**options)
            changed = True
        if changed:
            self._draw()

    config = configure

    def cget(self, key):
        if key == 'values':
            return tuple(self.values)
        if key == 'state':
            return self._state
        return super().cget(key)

    def restyle(self):
        self._draw_sig = None
        self._draw()
        if self._popup is not None:
            self._draw_list()

    # -- state
    def _set(self, hover=None, focus=None):
        changed = False
        if hover is not None and hover != self._hover:
            self._hover = hover
            changed = True
        if focus is not None and focus != self._focus:
            self._focus = focus
            changed = True
        if changed:
            self._draw()

    def _on_focus_in(self, _event=None):
        if self._focus_loss_job is not None:
            try:
                self.after_cancel(self._focus_loss_job)
            except tk.TclError:
                pass
            self._focus_loss_job = None
        self._set(focus=True)

    def _on_focus_out(self, _event=None):
        self._set(focus=False)
        if self._popup is not None and self._focus_loss_job is None:
            try:
                self._focus_loss_job = self.after(30, self._check_focus_lost)
            except tk.TclError:
                self.close()

    def _check_focus_lost(self):
        self._focus_loss_job = None
        pop = self._popup
        if pop is None:
            return
        try:
            foc = self.focus_displayof()
            if foc is None:
                self.close()
                return
            if foc is not self and foc is not self._list and foc.winfo_toplevel() is not pop:
                self.close()
        except tk.TclError:
            self.close()

    def _on_configure(self, event):
        if event.width > 1 and event.width != self._cw:
            self._cw = event.width
            self._draw()

    def _on_press(self, _event=None):
        if self._state != 'normal':
            return 'break'
        if self._popup is not None:
            self.close()
            return 'break'
        Select.close_all(exclude=self)
        self.open()
        return 'break'

    def _on_trigger_activate(self, _event=None):
        if self._state == 'normal':
            if self._popup is not None:
                return self._list_enter()
            Select.close_all(exclude=self)
            self.open()
        return 'break'

    def _on_trigger_escape(self, _event=None):
        if self._popup is not None:
            self.close()
            return 'break'
        return None

    def _on_trigger_arrow(self, direction):
        if self._popup is not None:
            return self._list_key(direction)
        return self._step_value(direction)

    def _step_value(self, direction):
        if self._state != 'normal' or not self.values or self._popup is not None:
            return 'break'
        current = self.variable.get()
        index = self.values.index(current) if current in self.values else (-1 if direction > 0 else len(self.values))
        index = max(0, min(len(self.values) - 1, index + direction))
        self._choose(index)
        return 'break'

    # -- painting
    def _draw(self, force=False):
        try:
            theme, p = self.theme, self.theme.p
            surface = _surface(theme, self.surface)
            width, height = max(self._cw, 8), max(self._ch, 8)
            opened = self._popup is not None
            disabled = self._state != 'normal'
            current = self.variable.get()
            sig = (width, height, opened, disabled, self._hover, self._focus, current, self.placeholder, self.icon, surface, theme.mode)
            if not force and sig == self._draw_sig:
                return
            self._draw_sig = sig
            super().configure(bg=surface)
            fill = p['FIELD'] if not (self._hover and not disabled) else p['CARD_HI']
            border = p['ACCENT'] if (self._focus or opened) and not disabled else (p['BORDER_HI'] if self._hover and not disabled else p['BORDER'])
            swap_begin(self)
            try:
                draw_round(self, theme, width, height, theme.px(8), fill, border, surface)
                ink = p['TEXT3'] if disabled else p['TEXT']
                x = theme.px(12)
                if self.icon:
                    icons.draw(self, self.icon, x + theme.px(8), height / 2.0, theme.px(16), p['TEXT2'], surface=fill)
                    x += theme.px(24)
                shown = current if current else self.placeholder
                colour = ink if current else p['TEXT3']
                room = width - x - theme.px(34)
                self.create_text(x, height / 2.0, text=clip_text(theme, shown, 'body', room), anchor='w', fill=colour, font=theme.font('body'))
                icons.draw(self, 'chevron_up' if opened else 'chevron', width - theme.px(18), height / 2.0, theme.px(14), p['ACCENT'] if opened else (p['TEXT3'] if disabled else p['TEXT2']), surface=fill)
            finally:
                swap_end(self)
        except tk.TclError:
            pass

    def _safe_popup_bounds(self, host):
        theme = self.theme
        wx0, wy0, wx1, wy1 = workarea_for(host)
        safe_l, safe_t, safe_r, safe_b = wx0 + theme.px(4), wy0 + theme.px(4), wx1 - theme.px(4), wy1 - theme.px(4)
        try:
            hx, hy = int(host.winfo_rootx()), int(host.winfo_rooty())
            hw, hh = int(host.winfo_width()), int(host.winfo_height())
            if hw >= theme.px(160) and hh >= theme.px(140):
                margin = theme.px(6)
                il = max(safe_l, hx + margin)
                it = max(safe_t, hy + margin)
                ir = min(safe_r, hx + hw - margin)
                ib = min(safe_b, hy + hh - margin)
                if ir - il >= theme.px(120) and ib - it >= theme.px(80):
                    return il, it, ir, ib
        except tk.TclError:
            pass
        return safe_l, safe_t, safe_r, safe_b

    # -- popup
    def open(self):
        if self._popup is not None or not self.values or self._state != 'normal':
            return
        theme = self.theme
        try:
            self.update_idletasks()
            host = self.winfo_toplevel()
            prev_grab = None
            try:
                cur_grab = host.grab_current()
                if cur_grab is host:
                    prev_grab = host
            except tk.TclError:
                pass
            top = tk.Toplevel(host)
            top._no_round = True
            top.withdraw()
            top.overrideredirect(True)
            try:
                top.transient(host)
            except tk.TclError:
                pass
            theme.bind(top, bg='BORDER_HI')
            rows = len(self.values)
            row_h, pad = theme.px(self.ROW), theme.px(4)
            safe_l, safe_t, safe_r, safe_b = self._safe_popup_bounds(host)
            tx, ty = int(self.winfo_rootx()), int(self.winfo_rooty())
            tw = max(int(self.winfo_width()), self._cw, theme.px(120))
            th = max(int(self.winfo_height()), self._ch)
            gap = theme.px(4)
            space_below = safe_b - (ty + th + gap)
            space_above = (ty - gap) - safe_t
            want_rows = min(rows, self.max_rows)
            want_h = want_rows * row_h + pad * 2
            min_h = row_h + pad * 2
            if self.direction == 'up':
                if space_above >= min_h or space_above >= space_below:
                    upward = True
                    visible = max(1, min(want_rows, int(max(0, space_above - pad * 2) // row_h))) if space_above >= min_h else 1
                else:
                    upward = False
                    visible = max(1, min(want_rows, int(max(0, space_below - pad * 2) // row_h)))
            elif self.direction == 'down':
                if space_below >= min_h or space_below >= space_above:
                    upward = False
                    visible = max(1, min(want_rows, int(max(0, space_below - pad * 2) // row_h))) if space_below >= min_h else 1
                else:
                    upward = True
                    visible = max(1, min(want_rows, int(max(0, space_above - pad * 2) // row_h)))
            elif space_below >= want_h:
                upward = False
                visible = want_rows
            elif space_above >= want_h:
                upward = True
                visible = want_rows
            else:
                in_lower_half = (ty + th / 2.0) >= (safe_t + safe_b) / 2.0
                upward = (space_above > space_below) or (space_above == space_below and in_lower_half)
                avail = max(row_h + pad * 2, space_above if upward else space_below)
                visible = max(1, min(rows, self.max_rows, int((avail - pad * 2) // row_h)))
            width = min(tw, max(theme.px(100), safe_r - safe_l))
            height = visible * row_h + pad * 2
            x = max(safe_l, min(tx, safe_r - width))
            y = (ty - gap - height) if upward else (ty + th + gap)
            y = max(safe_t, min(y, safe_b - height))

            canvas = tk.Canvas(top, width=width - 2, height=height - 2, bd=0, highlightthickness=0)
            theme.bind(canvas, bg='CARD')
            canvas.pack(padx=1, pady=1)
            Select.close_all(exclude=self)
            Select._OPEN = self
            self._popup, self._list = top, canvas
            self._visible_count = visible
            self._open_upward = upward
            self._prev_grab = prev_grab
            self._offset = 0
            current = self.variable.get()
            self._hot = self.values.index(current) if current in self.values else -1
            if self._hot >= 0:
                self._offset = max(0, min(rows - visible, self._hot - visible // 2))
            canvas.bind('<Motion>', self._list_motion, add='+')
            canvas.bind('<Leave>', lambda e: self._set_hot(-1), add='+')
            canvas.bind('<ButtonPress-1>', self._list_click, add='+')
            canvas.bind('<MouseWheel>', self._list_wheel, add='+')
            canvas.bind('<Button-4>', lambda e: self._list_wheel(e, 1), add='+')
            canvas.bind('<Button-5>', lambda e: self._list_wheel(e, -1), add='+')
            canvas.bind('<Escape>', lambda e: (self.close(), 'break')[1], add='+')
            if prev_grab is not None:
                top.bind('<ButtonPress-1>', self._on_grab_press, add='+')
            top.geometry('%dx%d+%d+%d' % (width, height, x, y))
            self._outside = host.bind('<ButtonPress-1>', self._on_outside, add='+')
            self._moved = host.bind('<Configure>', self._on_host_moved, add='+')
            self._esc_bind = host.bind('<Escape>', lambda e: self.close(), add='+')
            self._unmap_bind = host.bind('<Unmap>', lambda e: self.close() if getattr(e, 'widget', None) is host else None, add='+')
            self._deact_bind = host.bind('<Deactivate>', self._on_host_deactivate, add='+')
            self._host = host
            self._draw_list()
            animate = hasattr(theme, 'animations_enabled') and theme.animations_enabled()
            if animate:
                try:
                    top.attributes('-alpha', 0.15)
                except tk.TclError:
                    animate = False
            top.deiconify()
            try:
                top.lift()
                if prev_grab is not None:
                    top.grab_set()
                if self.winfo_ismapped():
                    self.focus_set()
            except tk.TclError:
                pass
            self._draw()
            if animate:
                self._animate_open(top, time.monotonic())
        except tk.TclError:
            self.close()

    def _animate_open(self, popup, started):
        self._anim_job = None
        if self._popup is not popup:
            return
        progress = (time.monotonic() - started) / 0.18
        try:
            alpha = 1.0 if progress >= 1.0 else min(1.0, 0.15 + 0.85 * ease_out(progress))
            popup.attributes('-alpha', alpha)
            if progress < 1.0:
                self._anim_job = self.after(14, lambda p=popup, s=started: self._animate_open(p, s))
        except tk.TclError:
            pass

    def _on_grab_press(self, event=None):
        pop = self._popup
        if pop is None or event is None:
            return None
        try:
            rx, ry = int(pop.winfo_rootx()), int(pop.winfo_rooty())
            rw, rh = int(pop.winfo_width()), int(pop.winfo_height())
            if rx <= int(event.x_root) <= rx + rw and ry <= int(event.y_root) <= ry + rh:
                return None
        except (tk.TclError, TypeError, ValueError):
            pass
        self.close()
        return 'break'

    def _on_host_deactivate(self, _event=None):
        pop = self._popup
        if pop is None:
            return
        try:
            if getattr(self, '_focus_loss_job', None) is None:
                self._focus_loss_job = self.after(30, self._check_focus_lost)
        except tk.TclError:
            self.close()

    def close(self):
        if getattr(self, '_anim_job', None) is not None:
            try:
                self.after_cancel(self._anim_job)
            except tk.TclError:
                pass
            self._anim_job = None
        if self._focus_loss_job is not None:
            try:
                self.after_cancel(self._focus_loss_job)
            except tk.TclError:
                pass
            self._focus_loss_job = None
        if Select._OPEN is self:
            Select._OPEN = None
        popup, self._popup, self._list = self._popup, None, None
        self._visible_count = 0
        prev_grab, self._prev_grab = self._prev_grab, None
        host = getattr(self, '_host', None)
        for sequence, attr in (('<ButtonPress-1>', '_outside'), ('<Configure>', '_moved'), ('<Escape>', '_esc_bind'), ('<Unmap>', '_unmap_bind'), ('<Deactivate>', '_deact_bind')):
            funcid = getattr(self, attr, None)
            if host is not None and funcid:
                try:
                    host.unbind(sequence, funcid)
                except tk.TclError:
                    pass
            setattr(self, attr, None)
        if popup is not None:
            try:
                popup.grab_release()
            except tk.TclError:
                pass
            try:
                popup.destroy()
            except tk.TclError:
                pass
            if prev_grab is not None:
                try:
                    if prev_grab.winfo_exists():
                        prev_grab.grab_set()
                except tk.TclError:
                    pass
            self._draw()

    def _on_outside(self, event):
        w = getattr(event, 'widget', None)
        if w is self or w is self._list or w is self._popup:
            return
        self.close()

    def _on_host_moved(self, event):
        if getattr(event, 'widget', None) is getattr(self, '_host', None):
            self.close()

    def _visible_rows(self):
        if self._visible_count > 0:
            return min(len(self.values), self._visible_count)
        return min(len(self.values), self.max_rows)

    def _row_at(self, y):
        row_h, pad = self.theme.px(self.ROW), self.theme.px(4)
        index = self._offset + int((y - pad) // row_h)
        return index if 0 <= index < len(self.values) and 0 <= index - self._offset < self._visible_rows() else -1

    def _set_hot(self, index):
        if index != self._hot:
            self._hot = index
            self._draw_list()

    def _list_motion(self, event):
        self._set_hot(self._row_at(event.y))

    def _list_click(self, event):
        index = self._row_at(event.y)
        if index >= 0:
            self._choose(index)
        return 'break'

    def _list_wheel(self, event, direction=None):
        step = direction if direction is not None else (1 if getattr(event, 'delta', 0) > 0 else -1)
        limit = max(0, len(self.values) - self._visible_rows())
        self._offset = max(0, min(limit, self._offset - step * 2))
        self._draw_list()
        return 'break'

    def _list_key(self, delta):
        count = len(self.values)
        if not count:
            return 'break'
        index = self._hot if self._hot >= 0 else (0 if delta > 0 else count - 1)
        index = max(0, min(count - 1, index + delta)) if self._hot >= 0 else max(0, min(count - 1, index))
        self._hot = index
        visible = self._visible_rows()
        if index < self._offset:
            self._offset = index
        elif index >= self._offset + visible:
            self._offset = index - visible + 1
        self._draw_list()
        return 'break'

    def _list_enter(self, _event=None):
        if self._hot >= 0:
            self._choose(self._hot)
        return 'break'

    def _choose(self, index):
        value = self.values[index]
        changed = value != self.variable.get()
        self.variable.set(value)
        self.close()
        if self.command and changed:
            self.command(value)

    def _draw_list(self):
        canvas = self._list
        if canvas is None:
            return
        try:
            theme, p = self.theme, self.theme.p
            row_h, pad = theme.px(self.ROW), theme.px(4)
            width = int(canvas.cget('width')) if str(canvas.cget('width')).isdigit() else self._cw
            visible = self._visible_rows()
            current = self.variable.get()
            swap_begin(canvas)
            try:
                for slot in range(visible):
                    index = self._offset + slot
                    if index >= len(self.values):
                        break
                    value = self.values[index]
                    top = pad + slot * row_h
                    selected = value == current
                    row_surface = p['CARD']
                    if index == self._hot:
                        row_surface = p['CARD_HI']
                        draw_round(canvas, theme, width - pad * 2, row_h - 2, theme.px(6), row_surface, p['BORDER_HI'], p['CARD'], tag='hot')
                        canvas.move('hot', pad, top)
                        canvas.dtag('hot', 'hot')
                    elif selected:
                        row_surface = p['ACCENT_SOFT']
                        draw_round(canvas, theme, width - pad * 2, row_h - 2, theme.px(6), row_surface, T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.45), p['CARD'], tag='sel')
                        canvas.move('sel', pad, top)
                        canvas.dtag('sel', 'sel')
                    ink = p['ACCENT'] if selected else p['TEXT']
                    canvas.create_text(theme.px(14), top + row_h / 2.0 - 1, text=clip_text(theme, value, 'body', width - theme.px(54)), anchor='w', fill=ink, font=theme.font('body_b' if selected else 'body'))
                    if selected:
                        icons.draw(canvas, 'check', width - theme.px(22), top + row_h / 2.0 - 1, theme.px(14), p['ACCENT'], surface=row_surface)
                total = len(self.values)
                if total > visible:
                    height = visible * row_h + pad * 2
                    thumb = max(theme.px(24), height * visible / total)
                    y = (height - thumb) * (self._offset / max(1, total - visible))
                    draw_round(canvas, theme, theme.px(4), int(thumb), theme.px(2), p['SCROLL'], None, p['CARD'], tag='thumb')
                    canvas.move('thumb', width - theme.px(7), y)
            finally:
                swap_end(canvas)
        except tk.TclError:
            pass


# ------------------------------------------------------------------------------------------ NumberField
class _Spin(tk.Canvas):
    """Tiny stacked up/down chevrons used inside NumberField."""

    def __init__(self, parent, theme, up, down):
        super().__init__(parent, width=theme.px(18), height=theme.px(24), bd=0, highlightthickness=0, cursor='hand2')
        self.theme, self._up, self._down = theme, up, down
        self._hot = None
        theme.bind(self, bg='FIELD')
        theme.register(self)
        self.bind('<ButtonPress-1>', self._press, add='+')
        self.bind('<Motion>', self._motion, add='+')
        self.bind('<Leave>', lambda e: self._hover(None), add='+')
        self.bind('<Configure>', lambda e: self._draw(), add='+')
        self._draw()

    def _half(self, y):
        return 'up' if y < max(1, self.winfo_height()) / 2.0 else 'down'

    def _press(self, event):
        (self._up if self._half(event.y) == 'up' else self._down)()
        return 'break'

    def _motion(self, event):
        self._hover(self._half(event.y))

    def _hover(self, which):
        if which != self._hot:
            self._hot = which
            self._draw()

    def restyle(self):
        self._draw()

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            height = max(theme.px(20), self.winfo_height())
            width = max(theme.px(14), self.winfo_width())
            size = theme.px(10)
            half = size * 0.5
            for which, cy in (('up', height * 0.30), ('down', height * 0.70)):
                colour = p['TEXT'] if self._hot == which else p['TEXT2']
                cx = width / 2.0
                lean = half * 0.45 if which == 'up' else -half * 0.45
                self.create_line(cx - half, cy + lean, cx, cy - lean, cx + half, cy + lean, fill=colour, width=max(1, theme.px(1.6)), capstyle='round', joinstyle='round')
        except tk.TclError:
            pass


class NumberField(tk.Frame):
    """Bordered integer input with stacked steppers; clamps, optionally wraps, and validates on commit."""

    def __init__(self, parent, theme, variable=None, from_=0, to=255, width=4, command=None, wrap=False, fmt='%d', justify='center', surface=None):
        super().__init__(parent, bd=0, highlightthickness=1)
        self.theme = theme
        self.from_, self.to, self.wrap, self.fmt, self.command = int(from_), int(to), bool(wrap), fmt, command
        self.variable = variable if variable is not None else tk.IntVar(value=self.from_)
        self._focus = False
        self._editing = False
        self._busy = False
        theme.bind(self, bg='FIELD', highlightbackground='BORDER', highlightcolor='BORDER')
        theme.register(self)
        self.text = tk.StringVar(value=self._format(self._current()))
        self.entry = tk.Entry(self, textvariable=self.text, width=width, bd=0, relief='flat', highlightthickness=0, justify=justify, font=theme.font('body'))
        theme.bind(self.entry, bg='FIELD', fg='TEXT', insertbackground='TEXT', disabledbackground='DISABLED_BG', disabledforeground='DISABLED_FG', selectbackground='ACCENT', selectforeground='ACCENT_TEXT')
        self.entry.pack(side='left', fill='x', expand=True, padx=(theme.px(6), 0), pady=theme.px(6))
        self.spin = _Spin(self, theme, lambda: self.step(1), lambda: self.step(-1))
        self.spin.pack(side='right', fill='y', padx=(0, theme.px(2)), pady=theme.px(2))
        self.entry.bind('<Return>', self._on_return, add='+')
        self.entry.bind('<FocusIn>', self._focus_in, add='+')
        self.entry.bind('<FocusOut>', self._focus_out, add='+')
        self.entry.bind('<Up>', lambda e: (self.step(1), 'break')[1], add='+')
        self.entry.bind('<Down>', lambda e: (self.step(-1), 'break')[1], add='+')
        self.entry.bind('<MouseWheel>', self._wheel, add='+')
        self.entry.bind('<Key>', lambda e: setattr(self, '_editing', True), add='+')
        self.variable.trace_add('write', self._from_variable)

    def _current(self):
        try:
            return int(self.variable.get())
        except (tk.TclError, ValueError):
            return self.from_

    def _format(self, value):
        try:
            return self.fmt % value
        except (TypeError, ValueError):
            return str(value)

    def _from_variable(self, *_):
        if self._busy:
            return
        self._editing = False
        self.text.set(self._format(self._current()))

    def restyle(self):
        colour = self.theme.p['ACCENT'] if self._focus else self.theme.p['BORDER']
        try:
            super().configure(highlightbackground=colour, highlightcolor=colour)
        except tk.TclError:
            pass

    def _focus_in(self, _event=None):
        self._focus = True
        self.restyle()

    def _focus_out(self, _event=None):
        self._focus = False
        self.restyle()
        self.commit()

    def _on_return(self, _event=None):
        self.commit()
        return 'break'

    def _wheel(self, event):
        if self._focus:
            self.step(1 if getattr(event, 'delta', 0) > 0 else -1)
            return 'break'

    def set_enabled(self, enabled):
        self.entry.configure(state='normal' if enabled else 'disabled')

    def get(self):
        return self._current()

    def set(self, value):
        self._apply(int(value), notify=False)

    def step(self, direction):
        value = self._parse(self.text.get(), self._current()) + direction
        if value > self.to:
            value = self.from_ if self.wrap else self.to
        elif value < self.from_:
            value = self.to if self.wrap else self.from_
        self._apply(value, notify=True)

    def _parse(self, text, fallback):
        try:
            return int(float(str(text).strip()))
        except (TypeError, ValueError):
            return fallback

    def commit(self):
        """Validate what was typed: out-of-range values clamp, junk reverts to the last good value."""
        if not self._editing and self.text.get() == self._format(self._current()):
            return
        self._editing = False
        value = self._parse(self.text.get(), None)
        if value is None:
            self.text.set(self._format(self._current()))
            return
        self._apply(max(self.from_, min(self.to, value)), notify=True)

    def _apply(self, value, notify):
        value = max(self.from_, min(self.to, int(value)))
        changed = value != self._current()
        self._busy = True
        try:
            if changed:
                self.variable.set(value)
            self.text.set(self._format(value))
        finally:
            self._busy = False
        self._editing = False
        if notify and changed and self.command:
            self.command()


# ------------------------------------------------------------------------------------------ ColorWheel
class ColorWheel(tk.Canvas):
    """Hue/saturation disc. Dragging calls command((r, g, b)); set_rgb() moves the pointer without notifying."""

    def __init__(self, parent, theme, size=176, command=None, surface='CARD'):
        self.theme, self.command, self.surface = theme, command, surface
        self.size = theme.px(size)
        super().__init__(parent, width=self.size, height=self.size, bd=0, highlightthickness=0, cursor='hand2', takefocus=0)
        theme.bind(self, bg=surface)
        theme.register(self)
        self._rgb = (129, 92, 255)
        self._photo = None
        try:
            image = colorwheel.make_wheel_image(self.size)
            self._photo = ImageTk.PhotoImage(image, master=self) if ImageTk is not None else None
        except Exception:
            self._photo = None
        self.bind('<ButtonPress-1>', self._pick, add='+')
        self.bind('<B1-Motion>', self._pick, add='+')
        self._draw()

    def restyle(self):
        self._draw()

    def set_rgb(self, rgb):
        self._rgb = tuple(int(v) for v in rgb)
        self._draw_pointer()

    def _pick(self, event):
        hue, saturation = colorwheel.hsv_at(event.x, event.y, self.size)
        red, green, blue = colorsys.hsv_to_rgb(hue, saturation, 1.0)
        rgb = (int(red * 255), int(green * 255), int(blue * 255))
        self._rgb = rgb
        self._draw_pointer()
        if self.command:
            self.command(rgb)
        return 'break'

    def _draw(self):
        try:
            self.delete('all')
            if self._photo is not None:
                self.create_image(0, 0, image=self._photo, anchor='nw', tags=('disc',))
            else:
                self.create_oval(2, 2, self.size - 2, self.size - 2, fill=self.theme.p['FIELD'], outline=self.theme.p['BORDER'], tags=('disc',))
            self._draw_pointer()
        except tk.TclError:
            pass

    def _draw_pointer(self):
        try:
            self.delete('pointer')
            red, green, blue = (c / 255.0 for c in self._rgb)
            hue, saturation, _value = colorsys.rgb_to_hsv(red, green, blue)
            x, y = colorwheel.wheel_position(hue, saturation, self.size, margin=3)
            fill = T.to_hex(tuple(c * 255 for c in colorsys.hsv_to_rgb(hue, saturation, 1.0)))
            r = self.theme.px(9)
            self.create_oval(x - r - 1, y - r - 1, x + r + 1, y + r + 1, outline='#101114', width=1, tags=('pointer',))
            self.create_oval(x - r, y - r, x + r, y + r, outline='#FFFFFF', width=2, fill=fill, tags=('pointer',))
        except (tk.TclError, ValueError):
            pass


# ------------------------------------------------------------------------------------------ SwatchRow
class SwatchRow(tk.Canvas):
    """A row of round colour buttons drawn on one canvas. command(hex_with_hash)."""

    def __init__(self, parent, theme, colours=T.QUICK_COLORS, command=None, size=22, gap=8, surface='CARD', selected=None):
        self.theme, self.colours, self.command, self.surface = theme, tuple(c if c.startswith('#') else '#' + c for c in colours), command, surface
        self.size, self.gap = theme.px(size), theme.px(gap)
        self.selected = (selected or '').upper() or None
        self._hover = None
        self._focus_index = None
        width = len(self.colours) * (self.size + self.gap) - self.gap + theme.px(4)
        super().__init__(parent, width=width, height=self.size + theme.px(6), bd=0, highlightthickness=0, takefocus=1)
        theme.bind(self, bg=surface)
        theme.register(self)
        self.bind('<Motion>', self._motion, add='+')
        self.bind('<Leave>', lambda e: self._set_hover(None), add='+')
        self.bind('<ButtonPress-1>', self._press, add='+')
        self.bind('<Left>', lambda e: self._key(-1), add='+')
        self.bind('<Right>', lambda e: self._key(1), add='+')
        self.bind('<Return>', self._activate, add='+')
        self.bind('<space>', self._activate, add='+')
        self.bind('<FocusOut>', lambda e: self._set_focus(None), add='+')
        self._draw()

    def restyle(self):
        self._draw()

    def set_selected(self, value):
        value = (value or '').upper()
        value = value if (not value or value.startswith('#')) else '#' + value
        if value != self.selected:
            self.selected = value or None
            self._draw()

    def _index(self, x):
        index = int((x - self.theme.px(2)) // (self.size + self.gap))
        return index if 0 <= index < len(self.colours) else None

    def _motion(self, event):
        self._set_hover(self._index(event.x))

    def _set_hover(self, index):
        if index != self._hover:
            self._hover = index
            self._draw()

    def _set_focus(self, index):
        if index != self._focus_index:
            self._focus_index = index
            self._draw()

    def _press(self, event):
        index = self._index(event.x)
        try:
            self.focus_set()
        except tk.TclError:
            pass
        if index is not None and self.command:
            self.command(self.colours[index])
        return 'break'

    def _key(self, direction):
        index = (self._focus_index if self._focus_index is not None else (-1 if direction > 0 else len(self.colours)))
        self._set_focus(max(0, min(len(self.colours) - 1, index + direction)))
        return 'break'

    def _activate(self, _event=None):
        if self._focus_index is not None and self.command:
            self.command(self.colours[self._focus_index])
        return 'break'

    def _draw(self):
        try:
            self.delete('all')
            theme, p = self.theme, self.theme.p
            surface = _surface(theme, self.surface)
            super().configure(bg=surface)
            for index, colour in enumerate(self.colours):
                x = theme.px(2) + index * (self.size + self.gap)
                y = theme.px(3)
                active = colour.upper() == self.selected
                ring = p['ACCENT'] if (active or self._focus_index == index) else (p['BORDER_HI'] if self._hover == index else None)
                pad = 0 if not ring else 0
                photo = theme.circle(self.size, colour, ring=ring, ring_width=max(2, theme.px(2))) if ring else theme.circle(self.size, colour)
                if photo is not None:
                    self.create_image(x + pad, y + pad, image=photo, anchor='nw')
                    self._photos = getattr(self, '_photos', {})
                    self._photos[index] = photo
                else:
                    self.create_oval(x, y, x + self.size, y + self.size, fill=colour, outline=ring or p['BORDER'], width=2 if ring else 1)
                if active:
                    inner = theme.px(5)
                    self.create_oval(x + self.size / 2.0 - inner / 2.0, y + self.size / 2.0 - inner / 2.0, x + self.size / 2.0 + inner / 2.0, y + self.size / 2.0 + inner / 2.0, fill=T.readable_on(colour), outline='')
        except tk.TclError:
            pass


# ------------------------------------------------------------------------------------------ Pill
class Pill(tk.Canvas):
    """Small rounded status badge: text in `fg` on a `bg` token (e.g. fg='OK', bg='OK_SOFT')."""

    def __init__(self, parent, theme, text='', fg='ACCENT', bg='ACCENT_SOFT', surface='CARD', dot=False, role='caption', border=None):
        self.theme, self.text, self.fg, self.bg, self.surface, self.dot, self.role, self.border = theme, text, fg, bg, surface, dot, role, border
        super().__init__(parent, width=10, height=theme.px(22), bd=0, highlightthickness=0)
        theme.bind(self, bg=surface)
        theme.register(self)
        self._resize()
        self._draw()

    def _resize(self):
        extra = self.theme.px(20) + (self.theme.px(12) if self.dot else 0)
        super().configure(width=self.theme.measure(self.text, self.role) + extra)

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        changed = False
        for key in ('text', 'fg', 'bg', 'dot', 'border'):
            if key in options:
                val = options.pop(key)
                if getattr(self, key) != val:
                    setattr(self, key, val)
                    changed = True
        if options:
            super().configure(**options)
            changed = True
        if changed:
            self._resize()
            self._draw()

    config = configure

    def restyle(self):
        self._draw()

    def _draw(self):
        try:
            theme, p = self.theme, self.theme.p
            surface = _surface(theme, self.surface)
            super().configure(bg=surface)
            fill, ink = _surface(theme, self.bg), _surface(theme, self.fg)
            outline = _surface(theme, self.border) if self.border else None
            width, height = int(self.cget('width')), theme.px(22)
            sig = (width, height, self.text, fill, ink, outline, self.dot, surface, theme.mode)
            if sig == getattr(self, '_draw_sig', None):
                return
            self._draw_sig = sig
            swap_begin(self)
            try:
                draw_round(self, theme, width, height, height // 2, fill, outline, surface)
                x = theme.px(10)
                if self.dot:
                    photo = theme.circle(theme.px(6), ink)
                    if photo is not None:
                        self.create_image(x, height / 2.0 - theme.px(3), image=photo, anchor='nw')
                        self._dot_photo = photo
                    else:
                        self.create_oval(x, height / 2.0 - theme.px(3), x + theme.px(6), height / 2.0 + theme.px(3), fill=ink, outline='')
                    x += theme.px(12)
                self.create_text(x, height / 2.0, text=self.text, anchor='w', fill=ink, font=theme.font(self.role))
            finally:
                swap_end(self)
        except tk.TclError:
            pass


# ------------------------------------------------------------------------------------------ ColorEditor
class ColorEditor(tk.Frame):
    """Wheel + HEX + RGB + quick swatches in one reusable block. on_change(hex6) fires for user edits."""

    def __init__(self, parent, theme, hex_value='815CFF', on_change=None, surface='BG', wheel_size=150, compact=False):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.theme, self.on_change, self.surface = theme, on_change, surface
        theme.bind(self, bg=surface)
        self._busy = False
        self.hex = tk.StringVar(value='#' + hex_value.lstrip('#').upper())
        self.rgb_vars = [tk.IntVar(value=0) for _ in range(3)]
        top = frame(theme, self, surface)
        top.pack(fill='x')
        self.wheel = ColorWheel(top, theme, wheel_size, command=self._from_wheel, surface=surface)
        self.wheel.pack(side='left', anchor='n')
        side = frame(theme, top, surface)
        side.pack(side='left', fill='both', expand=True, padx=(theme.px(18), 0))
        label(theme, side, 'HEX COLOUR', 'caption', 'TEXT3', surface).pack(anchor='w', pady=(0, theme.px(4)))
        head = frame(theme, side, surface)
        head.pack(fill='x')
        self.chip = tk.Canvas(head, width=theme.px(38), height=theme.px(34), bd=0, highlightthickness=0)
        theme.bind(self.chip, bg=surface)
        theme.register(self.chip)
        self.chip.restyle = self._draw_chip
        self.chip.pack(side='left')
        self.field = Field(head, theme, self.hex, width=9, mono=True)
        self.field.pack(side='left', padx=(theme.px(10), 0))
        self.field.entry.bind('<Return>', self._from_hex, add='+')
        self.field.entry.bind('<FocusOut>', self._from_hex, add='+')
        rgb = frame(theme, side, surface)
        rgb.pack(fill='x', pady=(theme.px(12), 0))
        for index, channel in enumerate('RGB'):
            cell = frame(theme, rgb, surface)
            cell.pack(side='left', padx=(0, theme.px(8)))
            label(theme, cell, channel, 'caption', 'TEXT3', surface).pack(anchor='w', pady=(0, theme.px(3)))
            NumberField(cell, theme, self.rgb_vars[index], 0, 255, width=3, command=self._from_rgb).pack()
        label(theme, self, 'QUICK SWATCHES', 'caption', 'TEXT3', surface).pack(anchor='w', pady=(theme.px(14), theme.px(4)))
        self.swatches = SwatchRow(self, theme, T.QUICK_COLORS, command=self._from_swatch, surface=surface, size=22, gap=9 if not compact else 6)
        self.swatches.pack(anchor='w')
        self.set_hex(hex_value, notify=False)

    # -- API
    def get_hex(self):
        return self.hex.get().lstrip('#').upper()

    def set_hex(self, value, notify=False):
        value = value.lstrip('#').upper()
        r, g, b = (int(value[i:i + 2], 16) for i in (0, 2, 4))
        self._sync((r, g, b), '#' + value)
        if notify and self.on_change:
            self.on_change(value)

    def _sync(self, rgb, hex_text):
        self._busy = True
        try:
            for var, channel in zip(self.rgb_vars, rgb):
                var.set(int(channel))
            self.hex.set(hex_text)
            self.wheel.set_rgb(rgb)
            self.swatches.set_selected(hex_text)
            self._draw_chip()
        finally:
            self._busy = False

    def _draw_chip(self):
        try:
            self.chip.delete('all')
            theme = self.theme
            colour = '#' + self.get_hex() if len(self.get_hex()) == 6 else '#000000'
            w, h = theme.px(38), theme.px(34)
            draw_round(self.chip, theme, w, h, theme.px(9), colour, theme.p['BORDER_HI'], _surface(theme, self.surface))
            self.chip.configure(bg=_surface(theme, self.surface))
        except (tk.TclError, ValueError):
            pass

    def _emit(self, hex6):
        if self.on_change:
            self.on_change(hex6)

    def _from_wheel(self, rgb):
        hex6 = '%02X%02X%02X' % tuple(rgb)
        self._sync(tuple(rgb), '#' + hex6)
        self._emit(hex6)

    def _from_rgb(self):
        if self._busy:
            return
        rgb = tuple(max(0, min(255, int(v.get()))) for v in self.rgb_vars)
        hex6 = '%02X%02X%02X' % rgb
        self._sync(rgb, '#' + hex6)
        self._emit(hex6)

    def _from_hex(self, _event=None):
        text = self.hex.get().strip().lstrip('#')
        if len(text) == 6:
            try:
                rgb = tuple(int(text[i:i + 2], 16) for i in (0, 2, 4))
            except ValueError:
                rgb = None
            if rgb is not None:
                self._sync(rgb, '#' + text.upper())
                self._emit(text.upper())
                return
        # invalid: restore the last good value (the field never keeps junk)
        rgb = tuple(max(0, min(255, int(v.get()))) for v in self.rgb_vars)
        self.hex.set('#%02X%02X%02X' % rgb)

    def _from_swatch(self, colour):
        self.set_hex(colour, notify=True)


# ------------------------------------------------------------------------------------------ ListButton
class ListButton(tk.Canvas):
    """Full-width clickable row: leading icon or colour dot, text, optional trailing text."""

    def __init__(self, parent, theme, text, command=None, icon=None, dot=None, detail='', surface='CARD', tooltip=None, icon_fg='TEXT3'):
        self.theme, self.text, self.command, self.icon, self.dot, self.detail, self.surface, self.icon_fg = theme, text, command, icon, dot, detail, surface, icon_fg
        self._hover = self._focus = False
        self._cw, self._ch = theme.px(200), theme.px(34)
        super().__init__(parent, width=self._cw, height=self._ch, bd=0, highlightthickness=0, takefocus=1, cursor='hand2')
        theme.bind(self, bg=surface)
        theme.register(self)
        self.bind('<Enter>', lambda e: self._set(hover=True), add='+')
        self.bind('<Leave>', lambda e: self._set(hover=False), add='+')
        self.bind('<FocusIn>', lambda e: self._set(focus=True), add='+')
        self.bind('<FocusOut>', lambda e: self._set(focus=False), add='+')
        self.bind('<ButtonRelease-1>', self._click, add='+')
        self.bind('<Return>', self._key, add='+')
        self.bind('<space>', self._key, add='+')
        self.bind('<Configure>', self._on_configure, add='+')
        if tooltip:
            Tooltip(self, tooltip, theme)
        self._draw()

    def _set(self, hover=None, focus=None):
        if hover is not None:
            self._hover = hover
        if focus is not None:
            self._focus = focus
        self._draw()

    def _click(self, event):
        if self.theme.was_drag_scrolled():
            return
        self.theme.notify_interaction(self)
        if 0 <= event.x <= self._cw and 0 <= event.y <= self._ch and self.command:
            self.command()

    def _key(self, _event=None):
        if self.command:
            self.command()
        return 'break'

    def invoke(self):
        if self.command:
            return self.command()

    def _on_configure(self, event):
        if event.width > 1 and (event.width, event.height) != (self._cw, self._ch):
            self._cw, self._ch = event.width, event.height
            self._draw()

    def restyle(self):
        self._draw()

    def _draw(self):
        try:
            theme, p = self.theme, self.theme.p
            surface = _surface(theme, self.surface)
            width, height = max(self._cw, 40), max(self._ch, 20)
            hot = self._hover or self._focus
            sig = (width, height, hot, self._focus, self.text, self.detail, self.icon, self.dot, surface, theme.mode)
            if sig == getattr(self, '_draw_sig', None):
                return
            self._draw_sig = sig
            super().configure(bg=surface)
            swap_begin(self)
            try:
                row_fill = (p['CARD_HI'] if self.surface in ('CARD', 'CARD_SUB') else p['FIELD']) if hot else surface
                if hot:
                    draw_round(self, theme, width, height, theme.px(8), row_fill, p['ACCENT'] if self._focus else p['BORDER'], surface)
                x = theme.px(10)
                if self.dot:
                    photo = theme.circle(theme.px(14), self.dot, ring=p['BORDER_HI'], ring_width=1)
                    if photo is not None:
                        self.create_image(x, height / 2.0 - theme.px(7), image=photo, anchor='nw')
                        self._dot_photo = photo
                    else:
                        self.create_oval(x, height / 2.0 - theme.px(7), x + theme.px(14), height / 2.0 + theme.px(7), fill=self.dot, outline=p['BORDER_HI'])
                    x += theme.px(24)
                elif self.icon:
                    icons.draw(self, self.icon, x + theme.px(8), height / 2.0, theme.px(16), p[self.icon_fg] if self.icon_fg in p else self.icon_fg, surface=row_fill)
                    x += theme.px(26)
                right = width - theme.px(10)
                if hot:
                    icons.draw(self, 'arrow_right', right - theme.px(6), height / 2.0, theme.px(13), p['ACCENT'], surface=row_fill)
                    right -= theme.px(20)
                if self.detail:
                    self.create_text(right, height / 2.0, text=self.detail, anchor='e', fill=p['TEXT3'], font=theme.font('small'))
                    right -= theme.measure(self.detail, 'small') + theme.px(10)
                self.create_text(x, height / 2.0, text=clip_text(theme, self.text, 'body', max(20, right - x)), anchor='w', fill=p['TEXT'], font=theme.font('body_b' if hot else 'body'))
            finally:
                swap_end(self)
        except tk.TclError:
            pass

    def configure(self, cnf=None, **options):
        options = dict(cnf or {}, **options)
        changed = False
        for key in ('text', 'command', 'icon', 'dot', 'detail'):
            if key in options:
                setattr(self, key, options.pop(key))
                changed = True
        if options:
            super().configure(**options)
        if changed:
            self._draw()

    config = configure


# ------------------------------------------------------------------------------------------ Reflow
class Reflow(tk.Frame):
    """Lays its children side by side when wide enough, stacked when narrow. Add children created with this frame as parent."""

    def __init__(self, parent, theme, bg='BG', breakpoint=640, weights=None, gap=16, uniform=True, stretch=False):
        super().__init__(parent, bd=0, highlightthickness=0)
        self.theme = theme
        theme.bind(self, bg=bg)
        self.breakpoint, self.gap, self.weights, self.uniform = theme.px(breakpoint), theme.px(gap), weights, uniform
        self.stretch = stretch
        self._items = []
        self._wide = None
        self._job = None
        self.bind('<Configure>', self._on_configure, add='+')

    def add(self, widget, sticky='nsew'):
        self._items.append((widget, sticky))
        self._layout(force=True)
        return widget

    def _on_configure(self, event):
        wide = event.width >= self.breakpoint
        if wide != self._wide:
            if self._job:
                try:
                    self.after_cancel(self._job)
                except tk.TclError:
                    pass
            self._job = self.after(30, self._layout)

    def _layout(self, force=False):
        self._job = None
        try:
            width = self.winfo_width()
        except tk.TclError:
            return
        wide = width >= self.breakpoint if width > 1 else True
        if wide == self._wide and not force:
            return
        self._wide = wide
        count = len(self._items)
        weights = self.weights or (1,) * count
        for index in range(max(count, 2)):
            self.columnconfigure(index, weight=0, uniform='')
            self.rowconfigure(index, weight=0)
        for index, (widget, sticky) in enumerate(self._items):
            if wide:
                widget.grid(row=0, column=index, sticky=sticky, padx=(0 if index == 0 else self.gap // 2, 0 if index == count - 1 else self.gap // 2))
                self.columnconfigure(index, weight=weights[index], uniform='reflow' if self.uniform else '')
                if self.stretch:
                    self.rowconfigure(0, weight=1)
            else:
                if self.stretch:
                    self.rowconfigure(index, weight=weights[index], uniform='reflow_rows')
                widget.grid(row=index, column=0, sticky=sticky, pady=(0 if index == 0 else self.gap, 0))
        if not wide:
            self.columnconfigure(0, weight=1)
