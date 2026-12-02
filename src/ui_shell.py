"""Application shell: window, command rail sidebar, top command bar, 1000ms page transitions, scrolling, theming and status.

Pages (Home, Effects, Presets & Scheduler, Settings) live in their own modules and plug into `ModernUI`.
This module owns presentation only: hardware, effect execution and persistence stay on the App object.
"""
import os
import time
import tkinter as tk

from PIL import Image

import icons
import theme as T
from ui_atmosphere import Atmosphere
import ui_kit as K
from ui_dialogs import DialogsMixin
from ui_inputs import Pill, Select

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

try:
    import ctypes
except ImportError:  # pragma: no cover
    ctypes = None

APP_VERSION = '3.0.0'
SLIDE_PIXELS = 24
SLIDE_SECONDS = 0.22          # 220ms silky page glide when animations are enabled
COMPACT_BELOW = 1040          # window width (device-independent px) under which the sidebar collapses to icons
SCROLL_STEP_MS = 16

NAV = (
    ('Home', 'home', 'Command Home', 'Live keyboard preview, active colour output and quick launch.'),
    ('Effects', 'spark', 'Effects Studio', 'Browse, search, favourite and tune %d lighting effects.'),
    ('Presets', 'palette', 'Presets & Scheduler', 'Single-colour presets and automated lighting schedules.'),
    ('Settings', 'sliders', 'Settings', 'Startup, appearance, lighting defaults, sleep timer and backup.'),
)


class Page:
    """Base class for a sidebar destination. Subclasses implement build(frame)."""
    name = ''

    def __init__(self, ui):
        self.ui = ui
        self.built = False
        self.frame = None
        self.stages = []

    def create_frame(self, parent):
        self.frame = tk.Canvas(parent, bd=0, highlightthickness=0)
        self.ui.theme.bind(self.frame, bg='BG')
        if self.ui.atmosphere is not None:
            self.ui.atmosphere.register_canvas(self.frame, tag='bg')
        return self.frame

    def ensure_built(self):
        if not self.built:
            self.built = True
            self.build(self.frame)

    def build(self, frame):  # pragma: no cover - interface
        raise NotImplementedError

    def scroll_area(self, frame):
        """Standard padded, vertically scrolling page viewport over the stationary wallpaper."""
        theme = self.ui.theme
        area = K.ScrollArea(frame, theme, 'BG', padx=theme.px(26), pady=theme.px(20), flow=True)
        area.place(x=0, y=0, relwidth=1, relheight=1)
        self.ui.register_scroll(area.canvas)
        self.area = area
        return area.inner

    def set_slide_offset(self, dx):
        if hasattr(self, 'area'):
            self.area.set_slide_offset(dx)
        elif hasattr(self, '_set_slide_offset'):
            self._set_slide_offset(dx)

    def on_show(self):
        for stage in self.stages:
            stage.show()

    def on_hide(self):
        pass

    def refresh_keyboard(self):
        for stage in self.stages:
            stage.refresh()


class NavButton(tk.Canvas):
    """Command rail destination: icon + label, electric-blue active indicator, icon-only in compact mode."""

    def __init__(self, parent, theme, text, icon, command, tip=None):
        self.theme, self.text, self.icon, self.command = theme, text, icon, command
        self.selected = self.compact = self._hover = self._focus = False
        self._cw, self._ch = theme.px(196), theme.px(44)
        self._draw_sig = None
        super().__init__(parent, width=self._cw, height=self._ch, bd=0, highlightthickness=0, takefocus=1, cursor='hand2')
        self._bg_photo = None
        self._atmo_redraw = lambda: self._draw(force=True)
        theme.bind(self, bg='BG')
        theme.register(self)
        self._tip = K.Tooltip(self, tip or text, theme) if tip else None
        self.bind('<Enter>', lambda e: self._set(hover=True), add='+')
        self.bind('<Leave>', lambda e: self._set(hover=False), add='+')
        self.bind('<FocusIn>', lambda e: self._set(focus=True), add='+')
        self.bind('<FocusOut>', lambda e: self._set(focus=False), add='+')
        self.bind('<ButtonRelease-1>', self._click, add='+')
        self.bind('<Return>', self._key, add='+')
        self.bind('<space>', self._key, add='+')
        self.bind('<Configure>', self._on_configure, add='+')
        self._draw()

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

    def _click(self, event):
        self.theme.notify_interaction(self)
        if 0 <= event.x <= self._cw and 0 <= event.y <= self._ch:
            self.command()

    def _key(self, _event=None):
        self.command()
        return 'break'

    def _on_configure(self, event):
        if event.width > 1 and (event.width, event.height) != (self._cw, self._ch):
            self._cw, self._ch = event.width, event.height
            self._draw()

    def set_selected(self, value):
        if value != self.selected:
            self.selected = value
            self._draw()

    def set_compact(self, value):
        if value != self.compact:
            self.compact = value
            self._draw()

    def restyle(self):
        self._draw(force=True)

    def _draw(self, force=False):
        try:
            theme, p = self.theme, self.theme.p
            width, height = max(self._cw, 20), max(self._ch, 20)
            atmo = theme.atmosphere
            atmo_sig = atmo.signature(self) if (atmo is not None and atmo.enabled) else None
            sig = (width, height, self.selected, self.compact, self._hover, self._focus, self.text, self.icon, theme.mode, atmo_sig)
            if not force and sig == self._draw_sig:
                return
            self._draw_sig = sig
            super().configure(bg=p['BG'])
            crop = atmo.crop_for(self, width, height) if (atmo is not None and atmo.enabled and ImageTk is not None) else None
            K.swap_begin(self)
            try:
                if crop is not None:
                    self._bg_photo = ImageTk.PhotoImage(crop, master=self)
                    self.create_image(0, 0, image=self._bg_photo, anchor='nw', tags=('bg',))
                if self.selected:
                    fill = p['ACCENT_SOFT']
                    ink = p['ACCENT']
                    border = T.mix(p['ACCENT_SOFT'], p['ACCENT'], 0.50)
                elif self._hover:
                    fill = p['CARD_HI']
                    ink = p['TEXT']
                    border = p['BORDER_HI']
                else:
                    fill = p['BG']
                    ink = p['TEXT2']
                    border = None
                if self._focus:
                    border = p['ACCENT']
                if fill != p['BG'] or border:
                    K.draw_round(self, theme, width, height, theme.px(10), fill, border, p['BG'])
                size = theme.px(18)
                if self.compact:
                    icons.draw(self, self.icon, width / 2.0, height / 2.0, size, ink, surface=fill)
                else:
                    icons.draw(self, self.icon, theme.px(24), height / 2.0, size, ink, surface=fill)
                    self.create_text(theme.px(46), height / 2.0, text=self.text, anchor='w', fill=ink, font=theme.font('body_b' if self.selected else 'body'))
                if self.selected:
                    bar_h = theme.px(20)
                    K.draw_round(self, theme, theme.px(3), bar_h, theme.px(1), p['ACCENT'], None, fill, tag='bar')
                    self.move('bar', theme.px(2), (height - bar_h) / 2.0)
                    if not self.compact:
                        dot_r = theme.px(3)
                        cx, cy = width - theme.px(14), height / 2.0
                        self.create_oval(cx - dot_r, cy - dot_r, cx + dot_r, cy + dot_r, fill=p['ACCENT'], outline='')
            finally:
                K.swap_end(self)
        except tk.TclError:
            pass


class ModernUI(DialogsMixin):
    OUT_SECONDS = SLIDE_SECONDS

    def __init__(self, app):
        self.app = app
        self.root = app
        mode = app.preferences.get('appearance', 'dark')
        self.theme = K.Theme(app, mode)
        self.appearance = self.theme.mode
        self.pages = {}
        self.nav_buttons = {}
        self.selected_page = 'Home'
        self._current = None
        self._tx = None
        self.dialog_stack = []
        self._open_alerts = set()
        self._toast = None
        self._toast_job = None
        self._scrollables = set()
        self._scroll_state = {}
        self._scroll_frac = {}
        self._drag_scroll = None
        self._suppress_drag_click_until = 0.0
        self.theme.set_animations_enabled(self.animations_enabled)
        self.theme.set_drag_suppressed(self.was_drag_scrolled)
        self._window_visible = True
        self._was_iconic = False
        self._compact = None
        self._compact_job = None
        self._transitions_ready = False
        self._logo_photo = None
        self._continuity_img = None
        self._continuity_photo = None
        self._continuity_layer = None
        self._alpha_safety_job = None
        self._win_hicons = []
        self._mode_pill_sig = None
        self._conn_sig = None
        self._lighting_btn_sig = None
        self._title_sig = None
        self._brand_sig = None
        self._nav_cap_sig = None
        self._logo_sig = None
        self._chrome_sig = None
        self.status_text = tk.StringVar(master=app, value='Ready')
        self.connection_text = tk.StringVar(master=app, value='Checking controller…')
        self.engine_level = 'ok'

    # =========================================================================== build
    def build(self):
        from ui_home import HomePage
        from ui_effects import EffectsPage
        from ui_library import LibraryPage
        from ui_settings import SettingsPage
        root, theme = self.root, self.theme
        root.title('G6 KF RGB Control Centre')
        self._apply_window_icon(root)
        screen_w, screen_h = root.winfo_screenwidth(), root.winfo_screenheight()
        width = min(theme.px(1300), max(theme.px(900), screen_w - theme.px(64)))
        height = min(theme.px(880), max(theme.px(620), screen_h - theme.px(100)))
        x, y = max(0, (screen_w - width) // 2), max(0, (screen_h - height) // 2 - theme.px(10))
        root.geometry('%dx%d+%d+%d' % (width, height, x, y))
        root.minsize(min(theme.px(880), max(600, screen_w - 40)), min(theme.px(600), max(420, screen_h - 90)))
        theme.bind(root, bg='BG')
        self.atmosphere = Atmosphere(self)
        theme.atmosphere = self.atmosphere
        try:
            self.atmosphere.enabled = True
            self.atmosphere._ensure_field(width, height, height)
        except Exception:
            pass
        self._create_app_vars()
        shell = tk.Canvas(root, bd=0, highlightthickness=0)
        theme.bind(shell, bg='BG')
        shell.pack(fill='both', expand=True)
        self.shell = shell
        self.main = shell
        self.atmosphere.register_canvas(shell, tag='wallpaper')
        self._side_w = theme.px(224)
        self._bar_h = theme.px(66)
        self._shell_size = (0, 0)
        self._build_sidebar()
        self._build_topbar(shell)
        self._build_tx_bar(shell)
        for page_class in (HomePage, EffectsPage, LibraryPage, SettingsPage):
            page = page_class(self)
            page.create_frame(shell)
            self.pages[page.name] = page
        self.home, self.effects, self.library, self.settings = (self.pages[n] for n in ('Home', 'Effects', 'Presets', 'Settings'))
        root.bind_all('<MouseWheel>', self._on_wheel, add='+')
        root.bind_all('<Button-4>', lambda e: self._on_wheel(e, -1), add='+')
        root.bind_all('<Button-5>', lambda e: self._on_wheel(e, 1), add='+')
        root.bind_all('<ButtonPress-1>', self._drag_press, add='+')
        root.bind_all('<B1-Motion>', self._drag_motion, add='+')
        root.bind_all('<ButtonRelease-1>', self._drag_release, add='+')
        root.bind('<FocusOut>', lambda _e: self._drag_cancel(), add='+')
        shell.bind('<Configure>', self._on_root_configure, add='+')
        root.bind('<Map>', lambda e: self._set_visible(True, e), add='+')
        root.bind('<Unmap>', lambda e: self._set_visible(False, e), add='+')
        self.refresh_connection()
        self._apply_compact(width, relayout=False)
        self._layout_shell(width, height)
        self.show_page('Home')
        self.atmosphere.run_now(force=True)
        self.update_lighting_button()
        self._update_theme_button()
        self.style_titlebar(root)
        self._apply_window_icon(root)
        root.after(120, self._enable_transitions)
        root.after(15, self._prebuild)

    def _create_app_vars(self):
        app = self.app
        app.vars = [tk.IntVar(master=app, value=int(c)) for c in app.rgb]
        app.hex = tk.StringVar(master=app, value='#%02X%02X%02X' % tuple(app.rgb))
        app.bright = tk.IntVar(master=app, value=int(app.preferences.get('defaultBrightness', 100)))
        app.speed = tk.IntVar(master=app, value=100)
        app.once = tk.BooleanVar(master=app, value=False)
        app.speed_value = tk.StringVar(master=app, value='100 / 1000')
        app.effect_info = tk.StringVar(master=app, value='Choose an effect to preview and start it.')
        self.brightness_text = tk.StringVar(master=app, value='%d%%' % app.bright.get())
        self.sleep_timer_enabled_var = tk.BooleanVar(master=app, value=bool(app.preferences.get('sleepTimerEnabled', False)))
        app.bright.trace_add('write', self._on_bright_var)

    def _on_bright_var(self, *_):
        try:
            self.brightness_text.set('%d%%' % int(self.app.bright.get()))
        except (tk.TclError, ValueError):
            pass

    def _prebuild(self):
        """Preload the remaining pages and both theme wave masters quickly in idle time."""
        for name in ('Effects', 'Presets', 'Settings'):
            page = self.pages[name]
            if not page.built:
                page.ensure_built()
                return self.root.after(15, self._prebuild)
        try:
            from ui_atmosphere import preload_masters
            preload_masters()
        except Exception:
            pass
        # Warm quick-colour swatch circles after pages are ready
        for col in T.QUICK_COLORS:
            self.theme.circle(self.theme.px(22), col)
        return None

    # =========================================================================== top bar / sidebar (placed directly on shell)
    def _build_topbar(self, parent):
        theme = self.theme
        self.title_var = tk.StringVar(master=self.root, value='Command Home')
        self.subtitle_var = tk.StringVar(master=self.root, value='')
        self._title_bg_photo = None
        self.title_canvas = tk.Canvas(parent, height=theme.px(66), bd=0, highlightthickness=0)
        theme.bind(self.title_canvas, bg='BG')
        self.title_canvas._atmo_redraw = self._draw_topbar_titles
        self.title_canvas.restyle = self._draw_topbar_titles
        theme.register(self.title_canvas)
        self.title_canvas.bind('<Configure>', lambda _e: self._draw_topbar_titles(), add='+')
        self.title_var.trace_add('write', lambda *_: self._draw_topbar_titles())
        self.subtitle_var.trace_add('write', lambda *_: self._draw_topbar_titles())

        self.theme_button = K.RButton(parent, theme, '', self._toggle_theme, kind='secondary', icon='sun', width=36, surface='BG', tooltip='Switch between dark and light mode')
        self.lighting_button = K.RButton(parent, theme, 'Lighting on', self.app.toggle_lighting, kind='chip', icon='power', surface='BG', selected=True, tooltip='Turn the keyboard backlight on or off')
        self.mode_pill = Pill(parent, theme, 'Static · #815CFF', 'ACCENT', 'ACCENT_SOFT', 'BG', dot=True, border='BORDER')

    def _draw_topbar_titles(self, force=False):
        try:
            canvas, theme, p = self.title_canvas, self.theme, self.theme.p
            w = max(40, int(canvas.winfo_width()))
            h = max(40, int(canvas.winfo_height()))
            t_txt, s_txt = self.title_var.get(), self.subtitle_var.get()
            atmo = theme.atmosphere
            atmo_sig = atmo.signature(canvas) if (atmo is not None and atmo.enabled) else None
            sig = (w, h, t_txt, s_txt, theme.mode, atmo_sig)
            if not force and sig == self._title_sig:
                return
            self._title_sig = sig
            crop = atmo.crop_for(canvas, w, h) if (atmo is not None and atmo.enabled and ImageTk is not None) else None
            K.swap_begin(canvas)
            try:
                if crop is not None:
                    self._title_bg_photo = ImageTk.PhotoImage(crop, master=canvas)
                    canvas.create_image(0, 0, image=self._title_bg_photo, anchor='nw', tags=('bg',))
                canvas.create_text(0, theme.px(12), text=t_txt, anchor='nw', fill=p['TEXT'], font=theme.font('h1'))
                canvas.create_text(0, theme.px(37), text=s_txt, anchor='nw', fill=p['TEXT2'], font=theme.font('small'))
            finally:
                K.swap_end(canvas)
        except tk.TclError:
            pass

    def _build_tx_bar(self, parent):
        """1px structural divider that smoothly animates an electric-blue accent pulse during page transitions."""
        theme = self.theme
        self.tx_bar = tk.Canvas(parent, height=max(2, theme.px(2)), bd=0, highlightthickness=0)
        theme.bind(self.tx_bar, bg='BORDER')
        self.tx_bar.restyle = lambda: self._draw_tx_bar(None)
        theme.register(self.tx_bar)
        self.tx_bar.bind('<Configure>', lambda e: self._draw_tx_bar(None), add='+')

    def _draw_tx_bar(self, progress):
        try:
            c, p = self.tx_bar, self.theme.p
            w = max(2, int(c.winfo_width()))
            h = max(2, int(c.winfo_height()))
            K.swap_begin(c)
            try:
                c.create_rectangle(0, 0, w, h, fill=p['BORDER'], outline='')
                if progress is not None and 0.0 < progress < 1.0:
                    span = max(80, int(w * 0.28))
                    x0 = int((w + span) * K.ease_out_expo(progress)) - span
                    c.create_rectangle(max(0, x0), 0, min(w, x0 + span), h, fill=p['ACCENT'], outline='')
            finally:
                K.swap_end(c)
        except tk.TclError:
            pass

    def _build_sidebar(self):
        theme, shell = self.theme, self.shell
        self.logo = tk.Canvas(shell, width=theme.px(38), height=theme.px(38), bd=0, highlightthickness=0)
        theme.bind(self.logo, bg='BG')
        self.logo._atmo_redraw = self._draw_logo
        self.logo.restyle = self._draw_logo
        theme.register(self.logo)
        self._draw_logo()

        self._brand_bg_photo = None
        self.brand_text = tk.Canvas(shell, width=theme.px(142), height=theme.px(38), bd=0, highlightthickness=0)
        theme.bind(self.brand_text, bg='BG')
        self.brand_text._atmo_redraw = self._draw_brand_text
        self.brand_text.restyle = self._draw_brand_text
        theme.register(self.brand_text)
        self.brand_text.bind('<Configure>', lambda _e: self._draw_brand_text(), add='+')

        self._caption_bg_photo = None
        self.nav_caption = tk.Canvas(shell, height=theme.px(18), bd=0, highlightthickness=0)
        theme.bind(self.nav_caption, bg='BG')
        self.nav_caption._atmo_redraw = self._draw_nav_caption
        self.nav_caption.restyle = self._draw_nav_caption
        theme.register(self.nav_caption)
        self.nav_caption.bind('<Configure>', lambda _e: self._draw_nav_caption(), add='+')

        for key, _icon, _title, tip in NAV:
            label_text = {'Home': 'Home', 'Effects': 'Effects', 'Presets': 'Presets', 'Settings': 'Settings'}[key]
            button = NavButton(shell, theme, label_text, _icon, (lambda n=key: self.show_page(n)), tip=tip)
            self.nav_buttons[key] = button

        # Compact bottom-corner device selector & connection card inside the sidebar
        self.status_card = K.Card(shell, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=10, hoverable=False)
        self.dev_head = K.frame(theme, self.status_card.body, 'CARD_SUB')
        self.dev_head.pack(fill='x')
        self.dev_caption = K.label(theme, self.dev_head, 'KEYBOARD DEVICE', 'caption', 'TEXT3', 'CARD_SUB', anchor='w')
        self.dev_caption.pack(side='left', fill='x', expand=True)
        self.dev_refresh_btn = K.RButton(
            self.dev_head,
            theme,
            '',
            lambda: self.app.refresh_devices(async_mode=True),
            kind='icon',
            icon='refresh',
            size='small',
            surface='CARD_SUB',
            tooltip='Refresh keyboard device detection',
        )
        self.dev_refresh_btn.pack(side='right')

        self.device_var = tk.StringVar(master=self.root, value='Detecting…')
        self._device_id_by_label = {}
        self.device_select = Select(
            self.status_card.body,
            theme,
            ['Detecting…'],
            self.device_var,
            command=self._on_device_selected,
            surface='CARD_SUB',
            width=176,
            placeholder='No compatible device',
            max_rows=6,
            tooltip='Select active RGB keyboard device',
            direction='up',
        )
        self.device_select.pack(fill='x', pady=(theme.px(6), theme.px(6)))

        self.status_box = K.frame(theme, self.status_card.body, 'CARD_SUB')
        self.status_box.pack(fill='x')
        self.status_dot = tk.Canvas(self.status_box, width=theme.px(12), height=theme.px(12), bd=0, highlightthickness=0)
        theme.bind(self.status_dot, bg='CARD_SUB')
        self.status_dot.restyle = self._draw_status_dot
        theme.register(self.status_dot)
        self.status_dot.pack(side='left')
        self.status_label = K.label(theme, self.status_box, 'Ready', 'small_b', 'TEXT', 'CARD_SUB')
        self.status_label.pack(side='left', padx=(theme.px(8), 0))
        self.status_sub = K.label(theme, self.status_card.body, 'RGB Engine', 'caption', 'TEXT3', 'CARD_SUB', anchor='w')
        self.status_sub.pack(fill='x', pady=(theme.px(3), 0))
        for w in (self.status_box, self.status_dot, self.status_label, self.status_sub):
            w.configure(cursor='hand2')
            w.bind('<ButtonRelease-1>', lambda _e: self.show_page('Settings'), add='+')
        self._device_tip = K.Tooltip(self.status_card, 'Detected hardware target and status', theme)
        self._draw_status_dot()
        self.refresh_device_selector()

    def _draw_chrome_lines(self):
        try:
            shell, theme, p = self.shell, self.theme, self.theme.p
            w = max(200, int(self._shell_size[0] or shell.winfo_width() or 1200))
            h = max(200, int(self._shell_size[1] or shell.winfo_height() or 800))
            side_w = self._side_w
            sig = (w, h, side_w, p['BORDER'], theme.mode)
            if sig == self._chrome_sig and shell.find_withtag('chrome'):
                return
            self._chrome_sig = sig
            K.swap_begin(shell, scope='chrome', old_tag='_old_chrome', clear_tags=('chrome',))
            try:
                shell.create_line(side_w, 0, side_w, h, fill=p['BORDER'], width=1, tags=('chrome',))
                pad_x = theme.px(14)
                shell.create_line(pad_x, theme.px(72), max(pad_x + 4, side_w - pad_x), theme.px(72), fill=p['BORDER'], width=1, tags=('chrome',))
                shell.tag_raise('chrome')
            finally:
                K.swap_end(shell, '_old_chrome')
        except tk.TclError:
            pass

    def _position_topbar(self, w=None):
        try:
            theme = self.theme
            w = w or int(self._shell_size[0] or self.shell.winfo_width() or 1200)
            vx = self._side_w + 1
            bar_h = self._bar_h
            rx = w - theme.px(26)
            tb_w = max(theme.px(36), int(self.theme_button.winfo_reqwidth()))
            tb_h = max(theme.px(36), int(self.theme_button.winfo_reqheight()))
            rx -= tb_w
            self.theme_button.place(x=rx, y=(bar_h - tb_h) // 2, width=tb_w, height=tb_h)
            rx -= theme.px(8)
            lb_w = max(theme.px(96), int(self.lighting_button.winfo_reqwidth()))
            lb_h = max(theme.px(36), int(self.lighting_button.winfo_reqheight()))
            rx -= lb_w
            self.lighting_button.place(x=rx, y=(bar_h - lb_h) // 2, width=lb_w, height=lb_h)
            rx -= theme.px(10)
            mp_w = max(theme.px(84), int(self.mode_pill.winfo_reqwidth()))
            mp_h = max(theme.px(22), int(self.mode_pill.winfo_reqheight()))
            rx -= mp_w
            self.mode_pill.place(x=rx, y=(bar_h - mp_h) // 2, width=mp_w, height=mp_h)
            tx = vx + theme.px(26)
            tw = max(theme.px(120), rx - theme.px(12) - tx)
            self.title_canvas.place(x=tx, y=0, width=tw, height=bar_h)
        except tk.TclError:
            pass

    def _layout_shell(self, w=None, h=None):
        theme = self.theme
        try:
            w = int(w or self.shell.winfo_width() or self.root.winfo_width() or 1200)
            h = int(h or self.shell.winfo_height() or self.root.winfo_height() or 800)
        except tk.TclError:
            return
        if w < 100 or h < 100:
            return
        self._shell_size = (w, h)
        compact = bool(self._compact)
        side_w = theme.px(72 if compact else 224)
        self._side_w = side_w
        bar_h = self._bar_h
        tx_h = max(2, theme.px(2))
        vx = side_w + 1
        vw = max(120, w - vx)
        vy = bar_h + tx_h
        vh = max(120, h - vy)

        # Sidebar chrome directly on shell
        logo_s = theme.px(38)
        logo_x = (side_w - logo_s) // 2 if compact else theme.px(16)
        self.logo.place(x=logo_x, y=theme.px(18), width=logo_s, height=logo_s)
        if compact:
            self.brand_text.place_forget()
            self.nav_caption.place_forget()
            nav_y = theme.px(88)
        else:
            bx = theme.px(16) + logo_s + theme.px(11)
            self.brand_text.place(x=bx, y=theme.px(18), width=max(40, side_w - bx - theme.px(10)), height=logo_s)
            self.nav_caption.place(x=theme.px(18), y=theme.px(84), width=max(40, side_w - theme.px(30)), height=theme.px(18))
            nav_y = theme.px(108)
        btn_h = theme.px(44)
        btn_step = btn_h + theme.px(4)
        nav_w = max(theme.px(44), side_w - theme.px(20))
        for key, _icon, _title, _tip in NAV:
            self.nav_buttons[key].place(x=theme.px(10), y=nav_y, width=nav_w, height=btn_h)
            nav_y += btn_step

        status_w = max(theme.px(44), side_w - theme.px(24))
        self.status_card.place(x=theme.px(12), y=0, width=status_w, height='')
        self.status_card.update_idletasks()
        self.status_card.update_idletasks()
        status_h = max(theme.px(34 if compact else 88), int(self.status_card.winfo_reqheight()))
        self.status_card.place(x=theme.px(12), y=max(nav_y + theme.px(8), h - theme.px(14) - status_h), width=status_w, height=status_h)

        self._position_topbar(w)
        self.tx_bar.place(x=vx, y=bar_h, width=vw, height=tx_h)
        self._draw_chrome_lines()
        if self._current is not None and self._current.frame is not None:
            self._current.frame.place(x=vx, y=vy, width=vw, height=vh)

    def _draw_brand_text(self, force=False):
        try:
            c, theme, p = self.brand_text, self.theme, self.theme.p
            c.configure(bg=p['BG'])
            w, h = max(40, int(c.winfo_width())), max(24, int(c.winfo_height()))
            atmo = theme.atmosphere
            atmo_sig = atmo.signature(c) if (atmo is not None and atmo.enabled) else None
            sig = (w, h, theme.mode, atmo_sig)
            if not force and sig == self._brand_sig:
                return
            self._brand_sig = sig
            crop = atmo.crop_for(c, w, h) if (atmo is not None and atmo.enabled and ImageTk is not None) else None
            K.swap_begin(c)
            try:
                if crop is not None:
                    self._brand_bg_photo = ImageTk.PhotoImage(crop, master=c)
                    c.create_image(0, 0, image=self._brand_bg_photo, anchor='nw', tags=('bg',))
                c.create_text(0, theme.px(2), text='G6 KF RGB', anchor='nw', fill=p['TEXT'], font=theme.font('h3'))
                c.create_text(0, theme.px(20), text='COMMAND CENTER', anchor='nw', fill=p['ACCENT'], font=theme.font('caption'))
            finally:
                K.swap_end(c)
        except tk.TclError:
            pass

    def _draw_nav_caption(self, force=False):
        try:
            c, theme, p = self.nav_caption, self.theme, self.theme.p
            c.configure(bg=p['BG'])
            w, h = max(40, int(c.winfo_width())), max(14, int(c.winfo_height()))
            atmo = theme.atmosphere
            atmo_sig = atmo.signature(c) if (atmo is not None and atmo.enabled) else None
            sig = (w, h, theme.mode, atmo_sig)
            if not force and sig == self._nav_cap_sig:
                return
            self._nav_cap_sig = sig
            crop = atmo.crop_for(c, w, h) if (atmo is not None and atmo.enabled and ImageTk is not None) else None
            K.swap_begin(c)
            try:
                if crop is not None:
                    self._caption_bg_photo = ImageTk.PhotoImage(crop, master=c)
                    c.create_image(0, 0, image=self._caption_bg_photo, anchor='nw', tags=('bg',))
                c.create_text(0, h / 2.0, text='CONTROL', anchor='w', fill=p['TEXT3'], font=theme.font('caption'))
            finally:
                K.swap_end(c)
        except tk.TclError:
            pass

    def _draw_logo(self, force=False):
        """Render the official G6 app icon cleanly composited onto the live wave background."""
        try:
            canvas, theme, p = self.logo, self.theme, self.theme.p
            side = theme.px(38)
            canvas.configure(bg=p['BG'])
            atmo = theme.atmosphere
            atmo_sig = atmo.signature(canvas) if (atmo is not None and atmo.enabled) else None
            sig = (side, theme.mode, atmo_sig)
            if not force and sig == self._logo_sig:
                return
            self._logo_sig = sig
            crop = atmo.crop_for(canvas, side, side) if (atmo is not None and atmo.enabled and ImageTk is not None) else None
            photo = None
            icon_64 = os.path.join(self.app.ICON_DIR, 'g6kf_icon_64.png') if hasattr(self.app, 'ICON_DIR') else ''
            icon_path = icon_64 if (icon_64 and os.path.exists(icon_64)) else getattr(self.app, 'ICON_PNG', '')
            if ImageTk is not None and icon_path and os.path.exists(icon_path):
                try:
                    with Image.open(icon_path) as im:
                        fg = im.convert('RGBA').resize((side, side), getattr(Image, 'Resampling', Image).LANCZOS)
                    bg = crop.convert('RGBA') if crop is not None else Image.new('RGBA', (side, side), T.rgb(p['BG']) + (255,))
                    comp = Image.alpha_composite(bg, fg).convert('RGB')
                    photo = ImageTk.PhotoImage(comp, master=canvas)
                except Exception:
                    photo = None
            K.swap_begin(canvas)
            try:
                if photo is not None:
                    self._logo_photo = photo
                    canvas.create_image(0, 0, image=photo, anchor='nw')
                else:
                    if crop is not None:
                        self._logo_photo = ImageTk.PhotoImage(crop, master=canvas)
                        canvas.create_image(0, 0, image=self._logo_photo, anchor='nw')
                    K.draw_round(canvas, theme, side, side, theme.px(10), p['ACCENT'], None, p['BG'])
                    canvas.create_text(side / 2.0, side / 2.0, text='G6', fill=p['ACCENT_TEXT'], font=theme.font('body_b'))
            finally:
                K.swap_end(canvas)
        except tk.TclError:
            pass

    def _draw_status_dot(self):
        try:
            canvas, theme, p = self.status_dot, self.theme, self.theme.p
            colour = {'ok': p['OK'], 'warn': p['WARN'], 'error': p['ERROR']}.get(self.engine_level, p['OK'])
            size = theme.px(12)
            K.swap_begin(canvas)
            try:
                photo = theme.circle(theme.px(9), colour)
                if photo is not None:
                    canvas.create_image((size - theme.px(9)) / 2.0, (size - theme.px(9)) / 2.0, image=photo, anchor='nw')
                    canvas._dot = photo
                else:
                    canvas.create_oval(2, 2, size - 2, size - 2, fill=colour, outline='')
            finally:
                K.swap_end(canvas)
        except tk.TclError:
            pass

    def _on_root_configure(self, event):
        try:
            if self.root.state() == 'iconic':
                return
        except tk.TclError:
            pass
        if event.width < 200 or event.height < 200:
            return
        if (event.width, event.height) == self._shell_size:
            return
        self._layout_shell(event.width, event.height)
        if self._compact_job:
            try:
                self.root.after_cancel(self._compact_job)
            except tk.TclError:
                pass
        self._compact_job = self.root.after(70, lambda w=event.width: self._apply_compact(w))
        self.atmosphere.schedule(60)

    def _apply_compact(self, width=None, relayout=True):
        self._compact_job = None
        try:
            if self.root.state() == 'iconic':
                return
            width = width or self.root.winfo_width()
        except tk.TclError:
            return
        if width < 200:
            return
        compact = width < self.theme.px(COMPACT_BELOW)
        if compact == self._compact:
            return
        self._compact = compact
        theme = self.theme
        for button in self.nav_buttons.values():
            button.set_compact(compact)
        if compact:
            self.dev_head.pack_forget()
            self.device_select.pack_forget()
            self.status_label.pack_forget()
            self.status_sub.pack_forget()
        else:
            self.dev_head.pack(fill='x', before=self.status_box)
            self.device_select.pack(fill='x', pady=(theme.px(6), theme.px(6)), before=self.status_box)
            self.status_label.pack(side='left', padx=(theme.px(8), 0))
            self.status_sub.pack(fill='x', pady=(theme.px(3), 0))
        if relayout:
            self._layout_shell()
            if self.atmosphere.enabled:
                self.atmosphere.run_now()

    def capture_restore_snapshot(self):
        """Capture a lightweight in-memory image of the live shell before hiding for zero-flash continuity."""
        if os.name != 'nt' or ctypes is None or ImageTk is None:
            return
        try:
            if not self.root.winfo_exists() or self.root.state() != 'normal' or not self.shell.winfo_viewable():
                return
            self.shell.update_idletasks()
            w, h = int(self.shell.winfo_width()), int(self.shell.winfo_height())
            if w < 100 or h < 100:
                return
            from ctypes import wintypes
            hwnd = wintypes.HWND(self.shell.winfo_id())
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            gdi32 = ctypes.WinDLL('gdi32', use_last_error=True)
            hdc_win = user32.GetDC(hwnd)
            if not hdc_win:
                return
            try:
                hdc_mem = gdi32.CreateCompatibleDC(hdc_win)
                hbmp = gdi32.CreateCompatibleBitmap(hdc_win, w, h)
                old = gdi32.SelectObject(hdc_mem, hbmp)
                ok = user32.PrintWindow(hwnd, hdc_mem, 2) or user32.PrintWindow(hwnd, hdc_mem, 0)
                if ok:
                    class BITMAPINFOHEADER(ctypes.Structure):
                        _fields_ = [
                            ('biSize', wintypes.DWORD),
                            ('biWidth', wintypes.LONG),
                            ('biHeight', wintypes.LONG),
                            ('biPlanes', wintypes.WORD),
                            ('biBitCount', wintypes.WORD),
                            ('biCompression', wintypes.DWORD),
                            ('biSizeImage', wintypes.DWORD),
                            ('biXPelsPerMeter', wintypes.LONG),
                            ('biYPelsPerMeter', wintypes.LONG),
                            ('biClrUsed', wintypes.DWORD),
                            ('biClrImportant', wintypes.DWORD),
                        ]
                    bmi = BITMAPINFOHEADER()
                    bmi.biSize = ctypes.sizeof(BITMAPINFOHEADER)
                    bmi.biWidth = w
                    bmi.biHeight = -h
                    bmi.biPlanes = 1
                    bmi.biBitCount = 32
                    buf = (ctypes.c_ubyte * (w * h * 4))()
                    if gdi32.GetDIBits(hdc_mem, hbmp, 0, h, buf, ctypes.byref(bmi), 0):
                        img = Image.frombuffer('RGBA', (w, h), bytes(buf), 'raw', 'BGRA', 0, 1).convert('RGB')
                        # Guard against storing an uncomposited all-black capture
                        if max(img.getpixel((w // 2, h // 2)) + img.getpixel((min(w - 1, 90), min(h - 1, 120)))) > 8:
                            self._continuity_img = (w, h, img)
                gdi32.SelectObject(hdc_mem, old)
                gdi32.DeleteObject(hbmp)
                gdi32.DeleteDC(hdc_mem)
            finally:
                user32.ReleaseDC(hwnd, hdc_win)
        except Exception:
            pass

    def _show_continuity_overlay(self):
        snap = self._continuity_img
        if snap is None or ImageTk is None:
            return
        try:
            sw, sh = int(self.shell.winfo_width()), int(self.shell.winfo_height())
            iw, ih, img = snap
            if abs(sw - iw) > 2 or abs(sh - ih) > 2 or sw < 100 or sh < 100:
                return
            layer = self._continuity_layer
            if layer is None or not layer.winfo_exists():
                layer = tk.Canvas(self.shell, bd=0, highlightthickness=0, bg=self.theme.p['BG'])
                self._continuity_layer = layer
            photo = ImageTk.PhotoImage(img, master=layer)
            self._continuity_photo = photo
            K.swap_begin(layer)
            layer.create_image(0, 0, image=photo, anchor='nw')
            K.swap_end(layer)
            layer.place(x=0, y=0, relwidth=1, relheight=1)
            layer.lift()
            layer.update_idletasks()
        except Exception:
            self._clear_continuity_overlay()

    def _clear_continuity_overlay(self):
        layer, self._continuity_layer = self._continuity_layer, None
        self._continuity_photo = None
        if layer is not None:
            try:
                layer.destroy()
            except tk.TclError:
                pass

    def prepare_for_restore(self):
        """Synchronously prepare atmosphere, active preview and layout before window presentation."""
        self._window_visible = True
        self._was_iconic = False
        if hasattr(self.app, 'animator'):
            self.app.animator.set_preview_visible(True)
        try:
            self._apply_compact(relayout=False)
            if self.atmosphere.enabled:
                self.atmosphere.run_now(skip_redraw=False, force=False)
            if self._current is not None:
                self._current.refresh_keyboard()
                self._refresh_captions()
            self.root.update_idletasks()
        except tk.TclError:
            pass
        self._clear_continuity_overlay()

    def _set_visible(self, visible, event=None):
        if event is not None and getattr(event, 'widget', None) is not self.root:
            return
        if not visible:
            self._window_visible = False
            if hasattr(self.app, 'animator'):
                self.app.animator.set_preview_visible(False)
            try:
                if hasattr(self.root, 'state') and self.root.state() == 'iconic':
                    self._was_iconic = True
            except tk.TclError:
                pass
            return
        try:
            if hasattr(self.root, 'state') and self.root.state() == 'iconic':
                return
        except tk.TclError:
            pass
        self.prepare_for_restore()
        try:
            self.root.attributes('-alpha', 1.0)
        except tk.TclError:
            pass

    # =========================================================================== pages
    def open_effect(self, effect_id):
        """Navigate directly to `effect_id` in Effects Studio, clearing conflicting filters and scrolling it into view."""
        self.theme.notify_interaction(None)
        if not effect_id or effect_id not in self.app.effect_by_id:
            self.show_page('Effects')
            return False
        effects = self.effects
        effects.ensure_built()
        effects.prepare_for_effect(effect_id)
        self.show_page('Effects')
        effects.scroll_to_effect(effect_id)
        return True

    def show_page(self, name):
        self.theme.notify_interaction(None)
        if name not in self.pages:
            return
        page = self.pages[name]
        page.ensure_built()
        old = self._current
        self.selected_page = name
        if self._tx is not None:
            self._finish_slide()
        for key, button in self.nav_buttons.items():
            button.set_selected(key == name)
        for key, icon, title, tip in NAV:
            if key == name:
                self.title_var.set(title)
                self.subtitle_var.set((tip % len(self.app.EFFECTS)) if '%d' in tip else tip)
        if old is page:
            page.on_show()
            return
        if old is not None:
            old.frame.place_forget()
            old.on_hide()
        self._current = page
        animate = (old is not None and self._transitions_ready and self.animations_enabled() and bool(self.root.winfo_viewable()))
        vx = self._side_w + 1
        vy = self._bar_h + max(2, self.theme.px(2))
        w = max(300, int(self._shell_size[0] or self.shell.winfo_width() or 1200))
        h = max(300, int(self._shell_size[1] or self.shell.winfo_height() or 800))
        page.frame.place(x=vx, y=vy, width=max(120, w - vx), height=max(120, h - vy))
        page.set_slide_offset(self.theme.px(SLIDE_PIXELS) if animate else 0)
        try:
            page.frame.update_idletasks()
        except tk.TclError:
            pass
        if self.atmosphere.enabled and page.frame is not None:
            try:
                self.atmosphere._paint_one_canvas(page.frame, ensure=(self.atmosphere._field is None), force_paint=True)
                area = getattr(page, 'area', None)
                if area is not None and getattr(area, 'flow', False):
                    self.atmosphere._paint_one_canvas(area.canvas, ensure=False, force_paint=True)
            except tk.TclError:
                pass
        page.on_show()
        if animate:
            self._tx = {'page': page, 'start': time.monotonic(), 'job': None}
            self._slide_step()

    def _slide_step(self):
        tx = self._tx
        if tx is None:
            return
        progress = (time.monotonic() - tx['start']) / SLIDE_SECONDS
        try:
            if progress >= 1.0:
                self._finish_slide()
                return
            offset = int(round(self.theme.px(SLIDE_PIXELS) * (1.0 - K.ease_out_expo(progress))))
            tx['page'].set_slide_offset(offset)
            self._draw_tx_bar(progress)
            tx['job'] = self.root.after(16, self._slide_step)
        except tk.TclError:
            self._tx = None

    def _finish_slide(self):
        tx, self._tx = self._tx, None
        if tx is None:
            return
        if tx.get('job'):
            try:
                self.root.after_cancel(tx['job'])
            except tk.TclError:
                pass
        try:
            tx['page'].set_slide_offset(0)
            self._draw_tx_bar(None)
        except tk.TclError:
            pass

    def _enable_transitions(self):
        self._transitions_ready = True

    def animations_enabled(self):
        return bool(self.app.preferences.get('pageTransitions', True)) and not K.os_reduced_motion()

    def preview_active(self, stage):
        return self._window_visible and self._current is stage.page

    # =========================================================================== scrolling
    def register_scroll(self, canvas):
        self._scrollables.add(canvas)
        master = getattr(canvas, 'master', None)
        if hasattr(master, 'set_scroll_cancel'):
            master.set_scroll_cancel(lambda c=canvas: self._cancel_scroll(c))

    def unregister_scroll(self, canvas):
        self._cancel_scroll(canvas)
        self._scrollables.discard(canvas)
        self._scroll_state.pop(canvas, None)
        self._scroll_frac.pop(canvas, None)

    def _cancel_scroll(self, canvas):
        state = self._scroll_state.get(canvas)
        if state is None:
            return
        job = state.get('job')
        if job:
            try:
                self.root.after_cancel(job)
            except tk.TclError:
                pass
            state['job'] = None
        state['remaining'] = 0.0
        state['view'] = None

    def _scroll_chain(self, event=None, start_widget=None):
        """Return ordered scrollable canvases [innermost, ..., outer] under event or widget."""
        node = start_widget
        if node is None and event is not None:
            try:
                node = self.root.winfo_containing(event.x_root, event.y_root)
            except (tk.TclError, KeyError, AttributeError, TypeError):
                node = None
            node = node or getattr(event, 'widget', None)
        chain = []
        while node is not None:
            if node in self._scrollables and node not in chain:
                chain.append(node)
            node = getattr(node, 'master', None)
        return chain

    @staticmethod
    def _canvas_can_scroll(canvas, delta):
        master = getattr(canvas, 'master', None)
        if isinstance(master, K.ScrollArea):
            return master.can_scroll(delta)
        try:
            first, last = canvas.yview()
        except tk.TclError:
            return False
        if (float(last) - float(first)) >= 0.999:
            return False
        return (float(last) < 0.999) if delta > 0 else (float(first) > 1e-4)

    def _scroll_target(self, event, delta=0):
        chain = self._scroll_chain(event)
        if not chain:
            return None
        if delta != 0:
            for c in chain:
                if self._canvas_can_scroll(c, delta):
                    return c
        return chain[0]

    def _on_wheel(self, event, direction=None):
        if Select.wheel_at(event, direction):
            return 'break'
        if direction is not None:
            pixels = float(direction) * 54.0
        else:
            raw_delta = float(getattr(event, 'delta', 0))
            if not raw_delta:
                return None
            pixels = -raw_delta * 0.45
        canvas = self._scroll_target(event, pixels)
        if canvas is None:
            return None
        # Fractional touchpad accumulator keeps precision micro-gestures silky smooth
        acc = self._scroll_frac.get(canvas, 0.0) + pixels
        whole = int(round(acc)) if abs(acc) >= 1.0 else 0
        self._scroll_frac[canvas] = acc - whole
        if whole:
            self._smooth_scroll(canvas, whole)
        return 'break'

    def was_drag_scrolled(self):
        drag = self._drag_scroll
        if drag is not None and drag.get('active'):
            return True
        return time.monotonic() < self._suppress_drag_click_until

    @staticmethod
    def _is_drag_excluded(widget):
        cls_skip = (tk.Entry, tk.Text, tk.Spinbox, K.Field, K.Slider, K.Toggle, K.RButton, K.Segmented, K.SlimScrollbar, Select)
        name_skip = {'ColorWheel', 'SwatchRow', 'NumberField', '_Spin'}
        node = widget
        while node is not None:
            if isinstance(node, cls_skip) or node.__class__.__name__ in name_skip or getattr(node, '_no_drag_scroll', False):
                return True
            if isinstance(node, K.ScrollArea):
                return False
            node = getattr(node, 'master', None)
        return False

    def _drag_press(self, event):
        w = getattr(event, 'widget', None)
        if w is None or self._is_drag_excluded(w):
            self._drag_scroll = None
            return
        chain = [c for c in self._scroll_chain(start_widget=w) if self._canvas_can_scroll(c, 0)]
        if not chain:
            self._drag_scroll = None
            return
        self._drag_scroll = {
            'chain': chain,
            'canvas': chain[0],
            'start_y': int(getattr(event, 'y_root', 0)),
            'last_y': int(getattr(event, 'y_root', 0)),
            'last_t': time.monotonic(),
            'vel': 0.0,
            'active': False,
        }

    def _drag_motion(self, event):
        drag = self._drag_scroll
        if drag is None:
            return
        y = int(getattr(event, 'y_root', 0))
        if not drag['active']:
            if abs(y - drag['start_y']) < self.theme.px(6):
                return
            drag['active'] = True
            self._suppress_drag_click_until = time.monotonic() + 0.35
            for c in drag['chain']:
                self._cancel_scroll(c)
        dy = drag['last_y'] - y  # moving finger/mouse up -> negative delta -> scroll content down (+dy)
        now = time.monotonic()
        dt = max(0.008, now - drag['last_t'])
        drag['last_y'] = y
        drag['last_t'] = now
        if dy == 0:
            return
        moved = 0
        for c in drag['chain']:
            if self._canvas_can_scroll(c, dy):
                area = getattr(c, 'master', None)
                if isinstance(area, K.ScrollArea):
                    moved = area.scroll_pixels(dy)
                else:
                    try:
                        c.configure(yscrollincrement=1)
                        before = c.yview()
                        c.yview_scroll(int(round(dy)), 'units')
                        moved = dy if c.yview() != before else 0
                    except tk.TclError:
                        moved = 0
                if moved:
                    drag['canvas'] = c
                    break
        if moved:
            inst_vel = max(-1800.0, min(1800.0, dy / dt))
            drag['vel'] = drag['vel'] * 0.45 + inst_vel * 0.55

    def _drag_release(self, _event=None):
        drag, self._drag_scroll = self._drag_scroll, None
        if drag is not None and drag.get('active'):
            self._suppress_drag_click_until = time.monotonic() + 0.16
            vel = drag.get('vel', 0.0)
            if abs(vel) > 120.0 and (time.monotonic() - drag.get('last_t', 0.0)) < 0.09:
                c = drag['canvas']
                if self._canvas_can_scroll(c, vel):
                    self._smooth_scroll(c, max(-320.0, min(320.0, vel * 0.16)))

    def _drag_cancel(self):
        self._drag_scroll = None

    def _smooth_scroll(self, canvas, pixels):
        state = self._scroll_state.setdefault(canvas, {'remaining': 0.0, 'job': None, 'ready': False})
        if not state['ready']:
            try:
                canvas.configure(yscrollincrement=1)
            except tk.TclError:
                return
            state['ready'] = True
        state['remaining'] += pixels
        state['view'] = None
        if state['job'] is None:
            self._scroll_step(canvas)

    def _scroll_step(self, canvas):
        state = self._scroll_state.get(canvas)
        if state is None:
            return
        state['job'] = None
        remaining = state['remaining']
        if abs(remaining) < 0.5:
            state['remaining'] = 0.0
            return
        step = remaining * 0.40
        step = int(round(step)) if abs(step) >= 1 else (1 if remaining > 0 else -1)
        try:
            before = state.get('view') or canvas.yview()
            canvas.yview_scroll(step, 'units')
            after = canvas.yview()
            moved = after != before
            state['view'] = after
        except tk.TclError:
            state['remaining'] = 0.0
            return
        if not moved:
            state['remaining'] = 0.0
            state['view'] = None
            return
        state['remaining'] = remaining - step
        # ~60 steps per second (one per display frame)
        state['job'] = self.root.after(SCROLL_STEP_MS, lambda c=canvas: self._scroll_step(c))

    # =========================================================================== theme
    def _apply_window_icon(self, window):
        """Title bar / taskbar / Alt-Tab icon: bind both Tk iconbitmap and native Win32 WM_SETICON HICONs."""
        try:
            ico, png = self.app.ICON_ICO, self.app.ICON_PNG
            if os.name == 'nt' and os.path.exists(ico):
                try:
                    window.iconbitmap(ico)
                except tk.TclError:
                    pass
                try:
                    window.iconbitmap(default=ico)
                except tk.TclError:
                    pass
                self._apply_win32_hicon(window, ico)
            elif os.path.exists(png):
                self._win_icon = tk.PhotoImage(master=window, file=png)
                window.iconphoto(True, self._win_icon)
        except Exception:
            pass

    def _apply_win32_hicon(self, window, ico_path):
        """Load DPI-exact small (titlebar) and big (taskbar/Alt-Tab) HICONs and attach via WM_SETICON."""
        if os.name != 'nt' or ctypes is None:
            return
        try:
            from ctypes import wintypes
            window.update_idletasks()
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
            user32.GetAncestor.restype = wintypes.HWND
            user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
            user32.GetSystemMetrics.restype = ctypes.c_int
            user32.LoadImageW.argtypes = (wintypes.HINSTANCE, wintypes.LPCWSTR, wintypes.UINT, ctypes.c_int, ctypes.c_int, wintypes.UINT)
            user32.LoadImageW.restype = wintypes.HANDLE
            user32.SendMessageW.argtypes = (wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.SendMessageW.restype = wintypes.LPARAM

            hwnd = user32.GetAncestor(wintypes.HWND(window.winfo_id()), 2) or wintypes.HWND(window.winfo_id())
            if not hwnd:
                return
            sm_w = max(16, user32.GetSystemMetrics(49))   # SM_CXSMICON
            sm_h = max(16, user32.GetSystemMetrics(50))   # SM_CYSMICON
            bg_w = max(32, user32.GetSystemMetrics(11))   # SM_CXICON
            bg_h = max(32, user32.GetSystemMetrics(12))   # SM_CYICON
            h_small = user32.LoadImageW(None, ico_path, 1, sm_w, sm_h, 0x0010)
            h_big = user32.LoadImageW(None, ico_path, 1, bg_w, bg_h, 0x0010)
            if h_small:
                user32.SendMessageW(hwnd, 0x0080, 0, h_small)   # WM_SETICON, ICON_SMALL
                self._win_hicons.append(h_small)
            if h_big:
                user32.SendMessageW(hwnd, 0x0080, 1, h_big)     # WM_SETICON, ICON_BIG
                self._win_hicons.append(h_big)
        except Exception:
            pass

    def _toggle_theme(self):
        self.app.update_preference('appearance', 'light' if self.theme.mode == 'dark' else 'dark')

    def _update_theme_button(self):
        dark = self.theme.mode == 'dark'
        self.theme_button.configure(icon='sun' if dark else 'moon')

    def set_appearance(self, mode):
        self.theme.notify_interaction(None)
        self._mode_pill_sig = None
        self._conn_sig = None
        self._lighting_btn_sig = None
        self.theme.apply(mode)
        self.appearance = self.theme.mode
        self._draw_chrome_lines()
        self._update_theme_button()
        self.refresh_connection()
        self._refresh_mode_pill()
        self.update_lighting_button()
        self.style_titlebar(self.root)
        for dialog in list(self.dialog_stack):
            self.style_titlebar(dialog.top)
        for page in self.pages.values():
            hook = getattr(page, 'on_theme', None)
            if page.built and hook:
                hook()
        try:
            self.root.update_idletasks()
        except tk.TclError:
            pass

    def style_titlebar(self, window):
        """Dark/light caption on Windows 10/11 (silently skipped elsewhere)."""
        if os.name != 'nt' or ctypes is None:
            return
        try:
            from ctypes import wintypes
            window.update_idletasks()
            user32 = ctypes.WinDLL('user32', use_last_error=True)
            user32.GetAncestor.argtypes = (wintypes.HWND, wintypes.UINT)
            user32.GetAncestor.restype = wintypes.HWND
            hwnd = user32.GetAncestor(wintypes.HWND(window.winfo_id()), 2) or wintypes.HWND(window.winfo_id())
            dwm = ctypes.WinDLL('dwmapi', use_last_error=True)
            dwm.DwmSetWindowAttribute.argtypes = (wintypes.HWND, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD)
            dwm.DwmSetWindowAttribute.restype = wintypes.HRESULT
            dark = self.theme.mode == 'dark'
            flag = ctypes.c_int(1 if dark else 0)
            if dwm.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(flag), ctypes.sizeof(flag)) != 0:
                dwm.DwmSetWindowAttribute(hwnd, 19, ctypes.byref(flag), ctypes.sizeof(flag))
            p = self.theme.p
            for attribute, token in ((35, 'BG'), (36, 'TEXT'), (34, 'BORDER')):
                red, green, blue = T.rgb(p[token])
                value = ctypes.c_int(red | (green << 8) | (blue << 16))
                dwm.DwmSetWindowAttribute(hwnd, attribute, ctypes.byref(value), ctypes.sizeof(value))
        except Exception:
            return

    def _on_device_selected(self, label):
        did = getattr(self, '_device_id_by_label', {}).get(label)
        if did:
            self.app.select_device(did)

    def refresh_device_selector(self):
        if not hasattr(self, 'device_select') or not hasattr(self.app, 'device_manager'):
            return
        dm = self.app.device_manager
        devs = list(dm.devices)
        selected_id = dm.selected_device_id
        self._device_id_by_label = {}
        labels = []
        selected_lbl = ''
        for dev in devs:
            base_name = dev.get('short_name') or dev.get('name') or 'Keyboard'
            suffix = '' if dev.get('connected', True) else ' (Offline)'
            lbl = base_name + suffix
            while lbl in self._device_id_by_label:
                lbl = f"{base_name} [{dev['id'][:4]}]{suffix}"
            self._device_id_by_label[lbl] = dev['id']
            labels.append(lbl)
            if dev['id'] == selected_id:
                selected_lbl = lbl
        if not labels:
            self.device_select.configure(values=['No compatible device'], state='disabled')
            self.device_var.set('No compatible device')
        else:
            self.device_select.configure(values=labels, state='normal')
            self.device_var.set(selected_lbl or labels[0])
        sel = dm.get_selected_device()
        unsupported = getattr(dm, 'unsupported_devices', ())
        if sel:
            tip = f"{sel.get('name', 'Keyboard')} · {sel.get('status', 'Ready')} ({sel.get('zones', 'Single-Zone RGB')}, {sel.get('transport', 'Local')})"
            if unsupported:
                tip += f"\nDetected {len(unsupported)} external HID device(s) (no supported RGB interface)"
        else:
            tip = 'No compatible RGB keyboard detected.'
        if hasattr(self, '_device_tip'):
            self._device_tip.text = tip

    # =========================================================================== state shown in several places
    def engine_state(self):
        app = self.app
        sel = app.selected_device() if hasattr(app, 'selected_device') else None
        if sel is not None and not sel.get('connected', True):
            return 'error', sel.get('status', 'Disconnected'), f"{sel['name']} · {sel.get('status', 'Disconnected')}"
        if sel is None and hasattr(app, 'device_manager') and not app.device_manager.devices:
            return 'error', 'No device', 'No compatible RGB keyboard detected'

        transport = (sel.get('transport') if sel else None) or 'Windows ACPI-WMI (WMBB)'
        compat = (sel.get('compatibility_status') if sel else None) or 'Protocol-supported'
        requires_admin = True
        for m in getattr(getattr(app, 'device_manager', None), 'matches', []):
            if sel and m.device_id == sel.get('id'):
                requires_admin = bool(m.requires_admin)
                break
        if app.is_admin() or not requires_admin:
            return 'ok', 'Ready', f"Ready · Universal RGB Engine · {transport} [{compat}]"
        return 'warn', 'Needs admin', f"Universal RGB Engine ready ({transport}) · run as administrator for hardware writes"

    def refresh_connection(self):
        level, short, long_text = self.engine_state()
        self.engine_level = level
        sel = self.app.selected_device() if hasattr(self.app, 'selected_device') else None
        sub = 'Disconnected' if (sel and not sel.get('connected', True)) else (
            sel.get('zones', 'Single-Zone RGB') if level == 'ok' else ('Elevate to apply' if level == 'warn' else 'Missing / Offline')
        )
        sig = (level, short, long_text, sub, self.theme.mode)
        if sig == self._conn_sig:
            return
        self._conn_sig = sig
        self.connection_text.set(long_text)
        try:
            self.status_label.configure(text=short)
            self.status_sub.configure(text=sub)
            self._draw_status_dot()
        except (tk.TclError, AttributeError):
            pass
        settings = getattr(self, 'settings', None)
        if settings is not None and settings.built:
            settings.refresh_status()
        home = getattr(self, 'home', None)
        if home is not None and home.built:
            home.refresh_status()

    def stage_caption(self):
        app = self.app
        if not app.light_on:
            return 'Lighting off', 'Backlight is off'
        if app.active_effect_id and app.active_effect_id in app.effect_by_id:
            effect = app.effect_by_id[app.active_effect_id]
            return effect['name'], effect['category']
        return 'Static colour', '#%02X%02X%02X  ·  %d%%' % (*app.rgb, int(app.bright.get()))

    def _refresh_mode_pill(self):
        if not hasattr(self, 'mode_pill'):
            return
        app = self.app
        if not app.light_on:
            sig = ('Backlight Off', 'TEXT2', 'FIELD')
        elif app.active_effect_id and app.active_effect_id in app.effect_by_id:
            effect = app.effect_by_id[app.active_effect_id]
            sig = ('Effect · %s' % effect['name'], 'OK', 'OK_SOFT')
        else:
            sig = ('Static · #%02X%02X%02X' % tuple(app.rgb), 'ACCENT', 'ACCENT_SOFT')
        if sig == self._mode_pill_sig:
            return
        self._mode_pill_sig = sig
        self.mode_pill.configure(text=sig[0], fg=sig[1], bg=sig[2])
        self._position_topbar()

    # =========================================================================== contract used by the App (see g6kf_rgb_tray.py)
    def update_lighting_button(self):
        on = bool(self.app.light_on)
        sig = (on, self.theme.mode)
        if sig != self._lighting_btn_sig:
            self._lighting_btn_sig = sig
            self.lighting_button.configure(text='Lighting on' if on else 'Lighting off', selected=on)
        self._refresh_mode_pill()
        self._refresh_captions()

    def _refresh_captions(self):
        self._refresh_mode_pill()
        for page in self.pages.values():
            for stage in page.stages:
                if self.preview_active(stage):
                    stage.refresh_caption()

    def draw_keyboard_previews(self):
        if self._window_visible and self._current is not None:
            self._current.refresh_keyboard()
            self._refresh_captions()

    def update_keyboard_color(self):
        if self._window_visible and self._current is not None:
            self._current.refresh_keyboard()

    def update_color(self):
        """The App's colour changed: wheel, fields, swatches and captions follow."""
        for name in ('Home', 'Effects', 'Presets'):
            page = self.pages.get(name)
            if page is not None and page.built and hasattr(page, 'on_color'):
                page.on_color()
        self._refresh_captions()

    def update_selection(self):
        effects = getattr(self, 'effects', None)
        if effects is not None and effects.built:
            effects.update_selection()
        home = getattr(self, 'home', None)
        if home is not None and home.built:
            home.refresh_lighting()
        self._refresh_captions()

    def refresh_effects(self):
        if self.effects.built:
            self.effects.refresh_list()

    def refresh_favorite_effects(self):
        if self.home.built:
            self.home.refresh_favourites()
        if self.effects.built:
            self.effects.refresh_favourites()

    def refresh_preset_quick_access(self):
        if self.home.built:
            self.home.refresh_presets()

    def refresh_preset_cards(self):
        if self.library.built:
            self.library.refresh_presets()
        self.refresh_preset_quick_access()

    def refresh_presets(self):
        self.refresh_preset_cards()

    def refresh_schedule_dashboard(self, force=False):
        if self.library.built:
            self.library.refresh_schedule(force)

    def refresh_sleep_timer(self):
        if self.settings.built:
            self.settings.refresh_sleep()

    def refresh_preferences(self):
        app = self.app
        mode = app.preferences.get('appearance', 'dark')
        if mode != self.theme.mode:
            self.set_appearance(mode)
        if self.settings.built:
            self.settings.refresh_preferences()

    def show_effect_parameters(self, effect, params):
        """Rebuild the effect-specific controls for `effect` (called by App.select_effect_controls)."""
        if self.effects.built:
            self.effects.show_parameters(effect, params)

    def refresh_effect_parameter_visibility(self):
        if self.effects.built:
            self.effects.refresh_parameter_visibility()

    def shutdown(self):
        self._clear_continuity_overlay()
        for attr in ('_tx', '_compact_job', '_toast_job', '_alpha_safety_job'):
            job = getattr(self, attr, None)
            if isinstance(job, dict):
                job = job.get('job')
            if job:
                try:
                    self.root.after_cancel(job)
                except (tk.TclError, RuntimeError):
                    pass
            setattr(self, attr, None)
        if getattr(self, 'atmosphere', None) is not None:
            try:
                self.atmosphere.set_enabled(False)
            except Exception:
                pass
