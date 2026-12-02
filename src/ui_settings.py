"""Settings: organized configuration groups, sleep timer, backup/restore, hardware status and app identity."""
import json
import os
import re
import tkinter as tk
from tkinter import filedialog

from PIL import Image

import theme as T
import ui_kit as K
from ui_inputs import NumberField, Pill, Select
from ui_shell import APP_VERSION, Page

try:
    from PIL import ImageTk
except Exception:  # pragma: no cover
    ImageTk = None

SLEEP_CHOICES = {'15 minutes': 15, '30 minutes': 30, '1 hour': 60, '2 hours': 120}
CUSTOM = 'Custom'

STARTUP_TOGGLES = (
    ('launchOnStartup', 'Launch when I sign in to Windows', 'Starts the Control Centre automatically with Windows.'),
    ('startMinimized', 'Start minimized to tray', 'Launch hidden in the system notification area.'),
    ('minimizeToTray', 'Minimize to tray', 'Hides the window to the tray instead of the taskbar.'),
    ('closeToTray', 'Close to tray', 'Clicking close keeps lighting control active in the tray.'),
)

BEHAVIOR_TOGGLES = (
    ('restoreLastLighting', 'Restore previous lighting on launch', 'Re-applies your last active colour or effect at start-up.'),
    ('rememberLastEffect', 'Remember the last-used effect', 'Selects your most recent effect instead of the default.'),
)

MOTION_TOGGLES = (
    ('pageTransitions', 'Animate UI & page transitions', 'Smoothly glide between pages, switches and menus (180–240 ms).'),
)

ALL_TOGGLE_DEFAULTS = {'closeToTray': True, 'pageTransitions': True}


class SettingsPage(Page):
    name = 'Settings'

    # ------------------------------------------------------------------ helpers
    def _section(self, group, title, description=None, icon=None, accent=None, header_widget=None):
        theme = self.ui.theme
        card = K.Card(self._flow_body, theme, surface='BG', pad=16, accent=accent)
        group.append(card)
        head = K.frame(theme, card.body, 'CARD')
        head.pack(fill='x')
        if icon:
            K.icon_canvas(theme, head, icon, 17, accent or 'ACCENT', 'CARD').pack(side='left', padx=(0, theme.px(8)))
        K.label(theme, head, title, 'h3', 'TEXT', 'CARD', anchor='w').pack(side='left', fill='x', expand=True)
        if header_widget is not None:
            header_widget(head)
        if description:
            text = K.label(theme, card.body, description, 'small', 'TEXT2', 'CARD', anchor='w', justify='left')
            text.pack(fill='x', pady=(theme.px(4), 0))
            K.autowrap(text, theme.px(8), 120)
        body = K.frame(theme, card.body, 'CARD')
        body.pack(fill='x', pady=(theme.px(12), 0))
        return card, body

    def _toggle_row(self, parent, text, hint, variable, command, surface='CARD'):
        theme = self.ui.theme
        row = K.frame(theme, parent, surface)
        row.pack(fill='x', pady=theme.px(5))
        col = K.frame(theme, row, surface)
        col.pack(side='left', fill='x', expand=True)
        K.label(theme, col, text, 'body', 'TEXT', surface, anchor='w').pack(fill='x')
        if hint:
            h = K.label(theme, col, hint, 'caption', 'TEXT3', surface, anchor='w', justify='left')
            h.pack(fill='x', pady=(theme.px(1), 0))
            K.autowrap(h, theme.px(12), 120)
        K.Toggle(row, theme, variable, command=lambda *_: command(), surface=surface).pack(side='right', padx=(theme.px(12), 0))

    # ------------------------------------------------------------------ build
    def build(self, frame):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        self._about_photo = None
        body = self.scroll_area(frame)
        self._flow_body = body
        left = []
        right = []
        self._left_cards, self._right_cards = left, right
        prefs = app.preferences
        self.pref_vars = {}

        # ---- 1. Startup & Window
        _startup_card, startup = self._section(left, 'Startup & Window', 'Control how the app launches and behaves in the Windows tray.', icon='layers')
        for index, (key, text, hint) in enumerate(STARTUP_TOGGLES):
            default = ALL_TOGGLE_DEFAULTS.get(key, False)
            value = app.is_startup_enabled() if key == 'launchOnStartup' else bool(prefs.get(key, default))
            var = tk.BooleanVar(master=app, value=value)
            self.pref_vars[key] = var
            self._toggle_row(startup, text, hint, var, (lambda k=key, v=var: self._pref_changed(k, v)))
            if index < len(STARTUP_TOGGLES) - 1:
                K.separator(theme, startup, 'BORDER').pack(fill='x', pady=theme.px(4))

        # ---- 2. Appearance & Motion
        _app_card, appearance = self._section(left, 'Appearance & Motion', 'Choose dark or light mode and page transition animations.', icon='palette')
        self.appearance = K.Segmented(appearance, theme, [{'key': 'dark', 'label': 'Dark', 'icon': 'moon'}, {'key': 'light', 'label': 'Light', 'icon': 'sun'}],
                                      command=lambda key: app.update_preference('appearance', key), selected=theme.mode, surface='CARD', segment_width=116)
        self.appearance.pack(anchor='w')
        K.separator(theme, appearance, 'BORDER').pack(fill='x', pady=theme.px(12))
        for key, text, hint in MOTION_TOGGLES:
            default = ALL_TOGGLE_DEFAULTS.get(key, False)
            var = tk.BooleanVar(master=app, value=bool(prefs.get(key, default)))
            self.pref_vars[key] = var
            self._toggle_row(appearance, text, hint, var, (lambda k=key, v=var: self._pref_changed(k, v)))

        # ---- 3. Lighting Defaults
        _lit_card, defaults = self._section(left, 'Lighting Defaults', 'Launch restoration and fallback defaults for new sessions.', icon='spark')
        for key, text, hint in BEHAVIOR_TOGGLES:
            var = tk.BooleanVar(master=app, value=bool(prefs.get(key, False)))
            self.pref_vars[key] = var
            self._toggle_row(defaults, text, hint, var, (lambda k=key, v=var: self._pref_changed(k, v)))
        K.separator(theme, defaults, 'BORDER').pack(fill='x', pady=theme.px(10))

        names = [effect['name'] for effect in app.EFFECTS]
        row = K.frame(theme, defaults, 'CARD')
        row.pack(fill='x')
        K.label(theme, row, 'Default effect', 'body', 'TEXT', 'CARD').pack(side='left')
        self.default_effect_var = tk.StringVar(master=app, value=self._effect_name(prefs.get('defaultEffect', 'breathe')))
        self.default_effect = Select(row, theme, names, self.default_effect_var, command=lambda *_: self._effect_chosen(), surface='CARD', width=210, max_rows=9)
        self.default_effect.pack(side='right')
        K.separator(theme, defaults, 'BORDER').pack(fill='x', pady=theme.px(10))

        row = K.frame(theme, defaults, 'CARD')
        row.pack(fill='x')
        K.label(theme, row, 'Default brightness', 'body', 'TEXT', 'CARD').pack(side='left')
        self.default_brightness_text = tk.StringVar(master=app, value='%d%%' % self._int_pref('defaultBrightness', 100, 5, 100))
        K.label(theme, row, '', 'body_b', 'ACCENT', 'CARD', textvariable=self.default_brightness_text).pack(side='right')
        self.default_brightness_var = tk.IntVar(master=app, value=self._int_pref('defaultBrightness', 100, 5, 100))
        K.Slider(defaults, theme, 5, 100, variable=self.default_brightness_var, command=lambda v: self._set_default_brightness(v), surface='CARD').pack(fill='x', pady=(theme.px(4), 0))
        K.separator(theme, defaults, 'BORDER').pack(fill='x', pady=theme.px(10))

        row = K.frame(theme, defaults, 'CARD')
        row.pack(fill='x')
        K.label(theme, row, 'Default effect speed', 'body', 'TEXT', 'CARD').pack(side='left')
        self.default_speed_text = tk.StringVar(master=app, value=str(self._int_pref('defaultSpeed', 100, 1, 1000)))
        K.label(theme, row, '', 'body_b', 'ACCENT', 'CARD', textvariable=self.default_speed_text).pack(side='right')
        self.default_speed_var = tk.IntVar(master=app, value=self._int_pref('defaultSpeed', 100, 1, 1000))
        K.Slider(defaults, theme, 1, 1000, variable=self.default_speed_var, command=lambda v: self._set_default_speed(v), surface='CARD').pack(fill='x', pady=(theme.px(4), 0))
        K.separator(theme, defaults, 'BORDER').pack(fill='x', pady=theme.px(10))

        row = K.frame(theme, defaults, 'CARD')
        row.pack(fill='x')
        K.label(theme, row, 'Default colour', 'body', 'TEXT', 'CARD').pack(side='left')
        self.default_color_var = tk.StringVar(master=app, value='#' + str(prefs.get('defaultColor', '815CFF')).lstrip('#').upper())
        K.RButton(row, theme, 'Choose…', self._choose_default_color, kind='secondary', size='small', surface='CARD').pack(side='right')
        self.default_color_field = K.Field(row, theme, self.default_color_var, width=8, mono=True, surface='CARD')
        self.default_color_field.pack(side='right', padx=(0, theme.px(8)))
        self.default_color_field.entry.bind('<Return>', self._save_default_color, add='+')
        self.default_color_field.entry.bind('<FocusOut>', self._save_default_color, add='+')
        self.default_chip = tk.Canvas(row, width=theme.px(26), height=theme.px(26), bd=0, highlightthickness=0, cursor='hand2')
        theme.bind(self.default_chip, bg='CARD')
        self.default_chip.restyle = self._paint_default_chip
        theme.register(self.default_chip)
        self.default_chip.pack(side='right', padx=(0, theme.px(8)))
        self.default_chip.bind('<Button-1>', lambda _e: self._choose_default_color(), add='+')
        self._paint_default_chip()

        # ---- 4. Sleep Timer (streamlined: single switch + duration + status banner)
        _sleep_card, timer = self._section(
            right,
            'Sleep Timer',
            'Automatically turn off keyboard lighting while idle and restore it on input activity.',
            icon='clock',
            accent='ACCENT',
            header_widget=lambda h: K.Toggle(h, theme, ui.sleep_timer_enabled_var, command=self._sleep_enabled_changed, surface='CARD').pack(side='right'),
        )
        minutes = self._int_pref('sleepTimerDurationMinutes', 30, 1, 1440)
        row = K.frame(theme, timer, 'CARD')
        row.pack(fill='x')
        K.label(theme, row, 'Idle duration', 'body', 'TEXT', 'CARD').pack(side='left')
        self.sleep_choice = tk.StringVar(master=app, value=self._choice_for(minutes))
        self.sleep_select = Select(row, theme, list(SLEEP_CHOICES) + [CUSTOM], self.sleep_choice, command=lambda *_: self._sleep_choice_changed(), surface='CARD', width=156)
        self.sleep_select.pack(side='right')
        self.custom_row = K.frame(theme, timer, 'CARD')
        K.label(theme, self.custom_row, 'Custom duration (minutes)', 'body', 'TEXT2', 'CARD').pack(side='left')
        self.sleep_custom_var = tk.IntVar(master=app, value=minutes)
        self.sleep_custom = NumberField(self.custom_row, theme, self.sleep_custom_var, 1, 1440, width=5, command=self._sleep_custom_changed, surface='CARD')
        self.sleep_custom.pack(side='right')
        if self.sleep_choice.get() == CUSTOM:
            self.custom_row.pack(fill='x', pady=(theme.px(8), 0))

        sleep_box = K.Card(timer, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=10)
        sleep_box.pack(fill='x', pady=(theme.px(12), 0))
        self.sleep_status = K.label(theme, sleep_box.body, 'Inactive · 00:00:00', 'body_b', 'ACCENT', 'CARD_SUB', anchor='w')
        self.sleep_status.pack(fill='x', pady=(theme.px(1), theme.px(1)))

        # ---- 5. Backup & Restore
        _backup_card, data = self._section(right, 'Backup & Restore', 'Export preferences to JSON, preview & import backups, or reset defaults.', icon='download')
        buttons = K.frame(theme, data, 'CARD')
        buttons.pack(fill='x')
        K.RButton(buttons, theme, 'Import…', self.import_settings, kind='primary', icon='download', size='small', surface='CARD').pack(side='left')
        K.RButton(buttons, theme, 'Export…', self.export_settings, kind='secondary', icon='upload', size='small', surface='CARD').pack(side='left', padx=(theme.px(8), 0))
        K.RButton(buttons, theme, 'Restore defaults', app.reset_preferences, kind='danger', icon='refresh', size='small', surface='CARD').pack(side='right')
        self.import_status = tk.StringVar(master=app, value='No import performed this session.')
        status_wrap = K.Card(data, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=9, pad=9)
        status_wrap.pack(fill='x', pady=(theme.px(10), 0))
        status = K.label(theme, status_wrap.body, '', 'caption', 'TEXT3', 'CARD_SUB', anchor='w', justify='left', textvariable=self.import_status)
        status.pack(fill='x')
        K.autowrap(status, theme.px(16), 120)

        # ---- 6. Hardware Status
        _hw_card, hardware = self._section(right, 'Hardware Status', 'Universal Independent RGB Engine & device compatibility status (no colour readback).', icon='cpu')
        diag = K.Card(hardware, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        diag.pack(fill='x')
        line = K.frame(theme, diag.body, 'CARD_SUB')
        line.pack(fill='x')
        self.engine_pill = Pill(line, theme, 'Ready', 'OK', 'OK_SOFT', 'CARD_SUB', dot=True)
        self.engine_pill.pack(side='left')
        K.RButton(line, theme, 'Diagnostics & Matrix', self.show_hardware_diagnostics, kind='ghost', icon='info', size='small', surface='CARD_SUB').pack(side='right')
        conn = K.label(theme, diag.body, '', 'small', 'TEXT2', 'CARD_SUB', anchor='w', justify='left', textvariable=ui.connection_text)
        conn.pack(fill='x', pady=(theme.px(8), 0))
        K.autowrap(conn, theme.px(16), 120)
        last = K.label(theme, diag.body, '', 'caption', 'TEXT3', 'CARD_SUB', anchor='w', justify='left', textvariable=ui.status_text)
        last.pack(fill='x', pady=(theme.px(4), 0))
        K.autowrap(last, theme.px(16), 120)

        # ---- 7. About (with official app icon identity)
        _about_card, about = self._section(right, 'About')
        ab_row = K.frame(theme, about, 'CARD')
        ab_row.pack(fill='x')
        self.about_icon = tk.Canvas(ab_row, width=theme.px(40), height=theme.px(40), bd=0, highlightthickness=0)
        theme.bind(self.about_icon, bg='CARD')
        self.about_icon.restyle = self._draw_about_icon
        theme.register(self.about_icon)
        self.about_icon.pack(side='left', anchor='n', padx=(0, theme.px(12)))
        self._draw_about_icon()
        ab_col = K.frame(theme, ab_row, 'CARD')
        ab_col.pack(side='left', fill='x', expand=True)
        K.label(theme, ab_col, 'G6 KF RGB Control Centre  ·  v%s' % APP_VERSION, 'body_b', 'TEXT', 'CARD', anchor='w').pack(fill='x')
        K.label(theme, ab_col, '%d RGB effects  ·  Universal Independent RGB Engine' % len(app.EFFECTS), 'small', 'TEXT2', 'CARD', anchor='w').pack(fill='x', pady=(theme.px(2), 0))
        K.label(theme, ab_col, 'Settings and presets stored locally · Made by @krishkumarsaw', 'caption', 'TEXT3', 'CARD', anchor='w').pack(fill='x', pady=(theme.px(3), 0))

        self.refresh_status()
        self.refresh_sleep()
        self.area.set_layout(self._layout_settings)

    def _layout_settings(self, cw, padx, pady):
        theme = self.ui.theme
        gap = theme.px(16)
        vgap = theme.px(14)
        all_cards = self._left_cards + self._right_cards
        two_cols = cw >= theme.px(860)
        col_w = (cw - gap) // 2 if two_cols else cw
        for card in all_cards:
            card.place(x=padx, y=pady, width=col_w, height='')
        self._flow_body.update_idletasks()
        self._flow_body.update_idletasks()
        items = []
        if two_cols:
            ly = pady
            for card in self._left_cards:
                h = int(card.winfo_reqheight())
                items.append((card, padx, ly, col_w, h))
                ly += h + vgap
            ry = pady
            rx = padx + col_w + gap
            for card in self._right_cards:
                h = int(card.winfo_reqheight())
                items.append((card, rx, ry, col_w, h))
                ry += h + vgap
            total_h = max(ly, ry) - vgap + pady
        else:
            y = pady
            for card in all_cards:
                h = int(card.winfo_reqheight())
                items.append((card, padx, y, col_w, h))
                y += h + vgap
            total_h = y - vgap + pady
        return max(total_h, pady * 2), items

    def _draw_about_icon(self):
        try:
            canvas, theme, p = self.about_icon, self.ui.theme, self.ui.theme.p
            side = theme.px(40)
            canvas.configure(bg=p['CARD'])
            photo = None
            icon_64 = os.path.join(self.ui.app.ICON_DIR, 'g6kf_icon_64.png') if hasattr(self.ui.app, 'ICON_DIR') else ''
            icon_path = icon_64 if (icon_64 and os.path.exists(icon_64)) else getattr(self.ui.app, 'ICON_PNG', '')
            if ImageTk is not None and icon_path and os.path.exists(icon_path):
                try:
                    with Image.open(icon_path) as im:
                        fg = im.convert('RGBA').resize((side, side), getattr(Image, 'Resampling', Image).LANCZOS)
                    bg = Image.new('RGBA', (side, side), T.rgb(p['CARD']) + (255,))
                    comp = Image.alpha_composite(bg, fg).convert('RGB')
                    photo = ImageTk.PhotoImage(comp, master=canvas)
                except Exception:
                    photo = None
            K.swap_begin(canvas)
            try:
                if photo is not None:
                    self._about_photo = photo
                    canvas.create_image(0, 0, image=photo, anchor='nw')
                else:
                    K.draw_round(canvas, theme, side, side, theme.px(10), p['ACCENT'], None, p['CARD'])
                    canvas.create_text(side / 2.0, side / 2.0, text='G6', fill=p['ACCENT_TEXT'], font=theme.font('body_b'))
            finally:
                K.swap_end(canvas)
        except tk.TclError:
            pass

    # ------------------------------------------------------------------ helpers (values)
    def _int_pref(self, key, default, low, high):
        try:
            return max(low, min(high, int(self.ui.app.preferences.get(key, default))))
        except (TypeError, ValueError):
            return default

    def _effect_name(self, effect_id):
        app = self.ui.app
        effect = app.effect_by_id.get(effect_id) or app.EFFECTS[0]
        return effect['name']

    @staticmethod
    def _choice_for(minutes):
        for label, value in SLEEP_CHOICES.items():
            if value == minutes:
                return label
        return CUSTOM

    # ------------------------------------------------------------------ general
    def _pref_changed(self, key, var):
        app = self.ui.app
        if key == 'launchOnStartup':
            app.set_startup(var.get())
        else:
            app.update_preference(key, bool(var.get()))

    def _effect_chosen(self):
        app = self.ui.app
        name = self.default_effect_var.get()
        effect_id = next((e['id'] for e in app.EFFECTS if e['name'] == name), app.EFFECTS[0]['id'])
        app.update_preference('defaultEffect', effect_id)

    def _set_default_brightness(self, value):
        amount = max(5, min(100, int(float(value))))
        self.default_brightness_text.set('%d%%' % amount)
        self.ui.app.update_preference('defaultBrightness', amount)

    def _set_default_speed(self, value):
        amount = max(1, min(1000, int(float(value))))
        self.default_speed_text.set(str(amount))
        self.ui.app.update_preference('defaultSpeed', amount)

    def _paint_default_chip(self):
        theme = self.ui.theme
        text = self.default_color_var.get().strip()
        colour = text if re.fullmatch('#[0-9A-Fa-f]{6}', text) else theme.p['FIELD']
        sig = (colour, theme.mode)
        if sig == getattr(self, '_chip_sig', None):
            return
        self._chip_sig = sig
        try:
            K.swap_begin(self.default_chip)
            try:
                K.draw_round(self.default_chip, theme, theme.px(26), theme.px(26), theme.px(8), colour, theme.p['BORDER_HI'], theme.p['CARD'])
            finally:
                K.swap_end(self.default_chip)
        except tk.TclError:
            pass

    def _save_default_color(self, _event=None):
        app = self.ui.app
        value = self.default_color_var.get().strip().upper()
        if not re.fullmatch('#?[0-9A-F]{6}', value):
            self.ui.notify('Enter a six-digit HEX colour, such as #815CFF.', 'warn')
            self.default_color_var.set('#' + str(app.preferences.get('defaultColor', '815CFF')).lstrip('#').upper())
            self._paint_default_chip()
            return 'break'
        value = '#' + value.lstrip('#')
        self.default_color_var.set(value)
        self._paint_default_chip()
        app.update_preference('defaultColor', value[1:])
        return 'break'

    def _choose_default_color(self):
        def picked(hex6):
            self.default_color_var.set('#' + hex6)
            self._save_default_color()
        self.ui.choose_color(self.default_color_var.get(), picked, 'Default keyboard colour')

    # ------------------------------------------------------------------ sleep timer
    def _sleep_minutes(self):
        choice = self.sleep_choice.get()
        if choice in SLEEP_CHOICES:
            return SLEEP_CHOICES[choice]
        self.sleep_custom.commit()
        minutes = int(self.sleep_custom_var.get())
        if not 1 <= minutes <= 1440:
            raise ValueError('Enter a custom duration from 1 to 1440 minutes.')
        return minutes

    def _apply_duration(self):
        app = self.ui.app
        try:
            minutes = self._sleep_minutes()
        except (ValueError, tk.TclError) as exc:
            self.ui.alert('Sleep timer', str(exc) or 'Enter a whole number of minutes.')
            return False
        app.update_preference('sleepTimerDurationMinutes', minutes)
        self.refresh_sleep()
        return True

    def _restart_if_running(self):
        app = self.ui.app
        if app.sleep_timer_state == 'running':
            try:
                app.start_sleep_timer(int(app.preferences['sleepTimerDurationMinutes']) * 60)
            except (ValueError, OSError) as exc:
                self.ui.alert('Sleep timer', str(exc))

    def _sleep_choice_changed(self):
        if self.sleep_choice.get() == CUSTOM:
            self.custom_row.pack(fill='x', pady=(self.ui.theme.px(8), 0), after=self.sleep_select.master)
        else:
            self.custom_row.pack_forget()
        if hasattr(self, 'area'):
            self.area.relayout()
        if self._apply_duration():
            self._restart_if_running()

    def _sleep_custom_changed(self):
        if self._apply_duration():
            self._restart_if_running()

    def _sleep_enabled_changed(self):
        ui, app = self.ui, self.ui.app
        enabled = bool(ui.sleep_timer_enabled_var.get())
        app.update_preference('sleepTimerEnabled', enabled)
        try:
            if enabled:
                if self._apply_duration():
                    app.start_sleep_timer(int(app.preferences['sleepTimerDurationMinutes']) * 60)
            else:
                app.cancel_sleep_timer()
            self.refresh_sleep()
        except (ValueError, OSError) as exc:
            ui.sleep_timer_enabled_var.set(False)
            app.update_preference('sleepTimerEnabled', False)
            ui.alert('Sleep timer', str(exc))

    def refresh_sleep(self):
        if not self.built:
            return
        app = self.ui.app
        state = app.sleep_timer_state
        remaining = max(0, int(app.sleep_timer_remaining + 0.999))
        hours, rest = divmod(remaining, 3600)
        minutes, seconds = divmod(rest, 60)
        if state == 'running':
            label = 'Lighting off · resumes on activity' if app.sleep_timer_lighting_off else ('Idle' if app.sleep_timer_idle else 'Armed · waiting for inactivity')
            fg_token = 'OK' if app.sleep_timer_idle else 'ACCENT'
        elif state == 'paused':
            label = 'Paused'
            fg_token = 'WARN'
        else:
            label = 'Inactive'
            fg_token = 'TEXT3'
        text = '%s · %02d:%02d:%02d' % (label, hours, minutes, seconds)
        sig = (fg_token, text)
        if sig == getattr(self, '_sleep_sig', None):
            return
        self._sleep_sig = sig
        if fg_token != getattr(self, '_sleep_fg_tok', None):
            self._sleep_fg_tok = fg_token
            self.ui.theme.bind(self.sleep_status, fg=fg_token)
        if self.sleep_status.cget('text') != text:
            self.sleep_status.configure(text=text)

    # ------------------------------------------------------------------ status / prefs
    def show_hardware_diagnostics(self):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        diag_text = app.get_hardware_diagnostics_text() if hasattr(app, 'get_hardware_diagnostics_text') else 'Diagnostics unavailable.'
        matrix = app.get_compatibility_matrix() if hasattr(app, 'get_compatibility_matrix') else {}
        lines = [diag_text, '', '--- Universal Driver Compatibility Matrix ---']
        for item in matrix.get('entries', ()):
            lines.append(f"[{item['status']}] {item['manufacturer']} — {item['device_family']} ({item['bus_protocol']})")
        unsupported = matrix.get('unsupported_attached', ())
        if unsupported:
            lines.extend(['', '--- Non-RGB / Unsupported Attached HID Devices ---'])
            for u in unsupported:
                lines.append(f"- {u.get('name', 'Unknown')}: {u.get('reason', 'No RGB interface')}")
        report = '\n'.join(lines)

        dialog = K.Dialog(ui, 'Hardware Diagnostics & Compatibility Matrix', width=640)
        p = theme.p
        box = tk.Text(
            dialog.body,
            height=20,
            wrap='word',
            bg=p['CARD_SUB'],
            fg=p['TEXT'],
            insertbackground=p['TEXT'],
            relief='flat',
            bd=8,
            font=('Consolas', 9),
        )
        box.insert('1.0', report)
        box.configure(state='disabled')
        box.pack(fill='both', expand=True, pady=(theme.px(2), theme.px(6)))

        def copy_report():
            try:
                ui.root.clipboard_clear()
                ui.root.clipboard_append(report)
                ui.notify('Diagnostics copied to clipboard.', 'ok')
            except tk.TclError:
                pass

        dialog.add_button('Copy Report', copy_report, 'ghost')
        ok = dialog.add_button('Close', lambda: dialog.close(True), 'primary')
        dialog.show(focus=ok)

    def refresh_status(self):
        if not self.built:
            return
        level, short, _long = self.ui.engine_state()
        sig = (level, short, self.ui.theme.mode)
        if sig == getattr(self, '_status_sig', None):
            return
        self._status_sig = sig
        fg, bg = {'ok': ('OK', 'OK_SOFT'), 'warn': ('WARN', 'WARN_SOFT')}.get(level, ('ERROR', 'ERROR_SOFT'))
        self.engine_pill.configure(text=short, fg=fg, bg=bg)

    def refresh_preferences(self):
        if not self.built:
            return
        app = self.ui.app
        prefs = app.preferences
        for key, var in self.pref_vars.items():
            default = ALL_TOGGLE_DEFAULTS.get(key, False)
            target = app.is_startup_enabled() if key == 'launchOnStartup' else bool(prefs.get(key, default))
            if bool(var.get()) != target:
                var.set(target)
        self.appearance.select(self.ui.theme.mode, animate=False)
        sleep_on = bool(prefs.get('sleepTimerEnabled', False))
        if bool(self.ui.sleep_timer_enabled_var.get()) != sleep_on:
            self.ui.sleep_timer_enabled_var.set(sleep_on)
        minutes = self._int_pref('sleepTimerDurationMinutes', 30, 1, 1440)
        choice_lbl = self._choice_for(minutes)
        if self.sleep_choice.get() != choice_lbl:
            self.sleep_choice.set(choice_lbl)
        if int(self.sleep_custom_var.get()) != minutes:
            self.sleep_custom_var.set(minutes)
        is_custom = (choice_lbl == CUSTOM)
        if is_custom != getattr(self, '_custom_row_shown', None):
            self._custom_row_shown = is_custom
            if is_custom:
                self.custom_row.pack(fill='x', pady=(self.ui.theme.px(8), 0), after=self.sleep_select.master)
            else:
                self.custom_row.pack_forget()
        value = self._int_pref('defaultBrightness', 100, 5, 100)
        if int(self.default_brightness_var.get()) != value:
            self.default_brightness_var.set(value)
        if self.default_brightness_text.get() != ('%d%%' % value):
            self.default_brightness_text.set('%d%%' % value)
        speed = self._int_pref('defaultSpeed', 100, 1, 1000)
        if int(self.default_speed_var.get()) != speed:
            self.default_speed_var.set(speed)
        if self.default_speed_text.get() != str(speed):
            self.default_speed_text.set(str(speed))
        eff_name = self._effect_name(prefs.get('defaultEffect', 'breathe'))
        if self.default_effect_var.get() != eff_name:
            self.default_effect_var.set(eff_name)
        def_col = '#' + str(prefs.get('defaultColor', '815CFF')).lstrip('#').upper()
        if self.default_color_var.get() != def_col:
            self.default_color_var.set(def_col)
            self._paint_default_chip()
        self.refresh_sleep()

    def on_theme(self):
        self.appearance.select(self.ui.theme.mode, animate=False)
        self._paint_default_chip()
        self.refresh_sleep()

    # ------------------------------------------------------------------ import / export
    def export_settings(self):
        ui, app = self.ui, self.ui.app
        path = filedialog.asksaveasfilename(parent=ui.root, title='Export G6 KF RGB settings', defaultextension='.json', initialfile='G6KF_RGB_settings.json', filetypes=[('G6 KF RGB settings', '*.json')])
        if not path:
            return
        try:
            payload = app.settings_backup_document()
            with open(path, 'w', encoding='utf-8') as stream:
                json.dump(payload, stream, indent=2, ensure_ascii=False)
                stream.write('\n')
        except (OSError, TypeError, ValueError) as exc:
            ui.alert('Export failed', 'Could not save the settings backup.\n\n%s' % exc)
            return
        self.import_status.set('Settings backup exported successfully.')
        ui.notify('Settings backup saved.', 'ok')

    def import_settings(self):
        ui, app = self.ui, self.ui.app
        path = filedialog.askopenfilename(parent=ui.root, title='Import G6 KF RGB settings', filetypes=[('G6 KF RGB settings', '*.json'), ('JSON files', '*.json')])
        if path:
            self.import_from_path(path)

    def import_from_path(self, path):
        """Validate a backup file, show the preview, apply only on confirmation."""
        ui, app = self.ui, self.ui.app
        try:
            if os.path.getsize(path) > 262144:
                raise ValueError('The JSON file is larger than the supported 256 KB limit.')
            with open(path, 'r', encoding='utf-8-sig') as stream:
                document = json.load(stream)
            imported = app.validate_settings_backup(document)
            preview = app.settings_import_preview(imported)
        except (OSError, ValueError) as exc:
            self.import_status.set('Import failed. Existing settings were not changed.')
            ui.alert('Import failed', 'Your existing settings were kept.\n\n%s' % exc)
            return False

        def apply():
            try:
                app.apply_imported_settings(imported)
            except (OSError, ValueError, RuntimeError) as exc:
                self.import_status.set('Import failed. Existing settings were not changed.')
                ui.alert('Import failed', 'Your existing settings were kept.\n\n%s' % exc)
                return
            self.import_status.set('Validated settings imported and saved.')
            ui.notify('Settings imported and saved.', 'ok')

        def declined():
            self.import_status.set('Import canceled. Existing settings were not changed.')

        lines = preview.split('\n')
        ui.confirm('Review settings import', lines[0], apply, yes_text='Import', on_no=declined, detail='\n'.join(lines[2:]))
        return True
