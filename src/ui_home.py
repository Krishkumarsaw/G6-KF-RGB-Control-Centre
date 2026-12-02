"""Home: live keyboard preview, colour + brightness command studio, active lighting state and quick launch."""
import ui_kit as K
from ui_inputs import ColorEditor, ListButton, Pill
from ui_library_dialogs import open_preset_dialog
from ui_shell import Page
from ui_stage import KeyboardStage


def _hex_of(rgb):
    return '%02X%02X%02X' % tuple(rgb)


class HomePage(Page):
    name = 'Home'

    # ------------------------------------------------------------------ build
    def build(self, frame):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        body = self.scroll_area(frame)
        self.stage = KeyboardStage(body, ui, self, max_height=360, min_height=170, surface='BG')

        # --- Left panel: Colour & Brightness Studio
        colour = K.Card(body, theme, surface='BG', pad=16, accent='ACCENT')
        self.colour_card = colour
        c_head = K.frame(theme, colour.body, 'CARD')
        c_head.pack(fill='x', pady=(0, theme.px(10)))
        c_titles = K.frame(theme, c_head, 'CARD')
        c_titles.pack(side='left', fill='x', expand=True)
        K.label(theme, c_titles, 'Colour & Output', 'h3', 'TEXT', 'CARD', anchor='w').pack(anchor='w')
        K.label(theme, c_titles, 'Static keyboard colour and base hue for effects.', 'small', 'TEXT2', 'CARD', anchor='w').pack(anchor='w')
        self.colour_pill = Pill(c_head, theme, '#' + _hex_of(app.rgb), 'ACCENT', 'ACCENT_SOFT', 'CARD', role='caption', border='BORDER')
        self.colour_pill.pack(side='right', anchor='n')

        self.editor = ColorEditor(colour.body, theme, _hex_of(app.rgb), on_change=self._color_edited, surface='CARD', wheel_size=150)
        self.editor.pack(fill='x')

        bright_box = K.Card(colour.body, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        bright_box.pack(fill='x', pady=(theme.px(14), 0))
        b_row = K.frame(theme, bright_box.body, 'CARD_SUB')
        b_row.pack(fill='x')
        K.label(theme, b_row, 'Brightness', 'body_b', 'TEXT', 'CARD_SUB').pack(side='left')
        value_label = K.label(theme, b_row, '', 'body_b', 'ACCENT', 'CARD_SUB', textvariable=ui.brightness_text)
        value_label.pack(side='right')
        self.brightness = K.Slider(bright_box.body, theme, 0, 100, variable=app.bright, command=lambda *_: app.on_brightness(), surface='CARD_SUB')
        self.brightness.pack(fill='x', pady=(theme.px(6), theme.px(6)))
        dim_row = K.frame(theme, bright_box.body, 'CARD_SUB')
        dim_row.pack(fill='x')
        K.label(theme, dim_row, 'Quick level', 'caption', 'TEXT3', 'CARD_SUB').pack(side='left')
        for pct in (100, 75, 50, 25):
            K.RButton(dim_row, theme, '%d%%' % pct, (lambda v=pct: self._set_brightness(v)), kind='subtle', size='small', surface='CARD_SUB').pack(side='right', padx=(theme.px(4), 0))

        c_actions = K.frame(theme, colour.body, 'CARD')
        c_actions.pack(fill='x', pady=(theme.px(14), 0))
        self.apply_button = K.RButton(c_actions, theme, 'Apply static colour', app.apply_static, kind='primary', icon='check', surface='CARD', tooltip='Stop any effect and apply this static colour')
        self.apply_button.pack(side='left')
        K.RButton(c_actions, theme, 'Save preset', self._save_as_preset, kind='secondary', icon='plus', surface='CARD', tooltip='Save the current colour as a reusable preset').pack(side='left', padx=(theme.px(8), 0))

        # --- Right panel: Active Lighting Engine & Quick Launch
        light = K.Card(body, theme, surface='BG', pad=16, accent='VIOLET')
        self.light_card = light
        head = K.frame(theme, light.body, 'CARD')
        head.pack(fill='x')
        K.label(theme, head, 'Active Lighting', 'h3', 'TEXT', 'CARD', anchor='w').pack(side='left')
        self.state_pill = Pill(head, theme, 'Static', 'ACCENT', 'ACCENT_SOFT', 'CARD', dot=True)
        self.state_pill.pack(side='right')

        state_box = K.Card(light.body, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        state_box.pack(fill='x', pady=(theme.px(10), 0))
        self.effect_name = K.label(theme, state_box.body, '', 'body_b', 'TEXT', 'CARD_SUB', anchor='w', justify='left')
        self.effect_name.pack(fill='x')
        self.effect_detail = K.label(theme, state_box.body, '', 'small', 'TEXT2', 'CARD_SUB', anchor='w', justify='left')
        self.effect_detail.pack(fill='x', pady=(theme.px(2), 0))
        K.autowrap(self.effect_detail, theme.px(16), 120)

        controls = K.frame(theme, state_box.body, 'CARD_SUB')
        controls.pack(fill='x', pady=(theme.px(10), 0))
        self.pause_button = K.RButton(controls, theme, 'Pause', self._toggle_pause, kind='secondary', icon='pause', size='small', surface='CARD_SUB')
        self.pause_button.pack(side='left')
        self.stop_button = K.RButton(controls, theme, 'Stop', self._stop, kind='secondary', icon='stop', size='small', surface='CARD_SUB')
        self.stop_button.pack(side='left', padx=(theme.px(6), 0))
        K.RButton(controls, theme, 'Effects', self._open_active_effect, kind='subtle', icon='spark', size='small', surface='CARD_SUB', tooltip='Jump to the currently active effect in Effects Studio').pack(side='right')
        self._paused = False

        fav_head = K.frame(theme, light.body, 'CARD')
        fav_head.pack(fill='x', pady=(theme.px(14), theme.px(4)))
        K.label(theme, fav_head, 'PINNED EFFECTS', 'caption', 'TEXT3', 'CARD', anchor='w').pack(side='left')
        K.RButton(fav_head, theme, 'Browse all', lambda: ui.show_page('Effects'), kind='ghost', size='small', icon='arrow_right', surface='CARD').pack(side='right')
        self.fav_box = K.frame(theme, light.body, 'CARD')
        self.fav_box.pack(fill='x')

        K.separator(theme, light.body, 'BORDER').pack(fill='x', pady=(theme.px(10), theme.px(10)))

        pre_head = K.frame(theme, light.body, 'CARD')
        pre_head.pack(fill='x', pady=(0, theme.px(4)))
        K.label(theme, pre_head, 'QUICK PRESETS', 'caption', 'TEXT3', 'CARD', anchor='w').pack(side='left')
        K.RButton(pre_head, theme, 'Manage', lambda: ui.show_page('Presets'), kind='ghost', size='small', icon='arrow_right', surface='CARD').pack(side='right')
        self.preset_box = K.frame(theme, light.body, 'CARD')
        self.preset_box.pack(fill='x')

        # --- Compact status & command footer strip
        strip = K.Card(body, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=10)
        self.strip = strip
        line = K.frame(theme, strip.body, 'CARD_SUB')
        line.pack(fill='x')
        self.engine_pill = Pill(line, theme, 'Ready', 'OK', 'OK_SOFT', 'CARD_SUB', dot=True)
        self.engine_pill.pack(side='left')
        text = K.frame(theme, line, 'CARD_SUB')
        text.pack(side='left', fill='x', expand=True, padx=theme.px(12))
        self.connection_label = K.label(theme, text, '', 'small', 'TEXT2', 'CARD_SUB', anchor='w', justify='left', textvariable=ui.connection_text)
        self.connection_label.pack(fill='x')
        K.autowrap(self.connection_label, theme.px(8), 160)
        self.status_label = K.label(theme, text, '', 'caption', 'TEXT3', 'CARD_SUB', anchor='w', justify='left', textvariable=ui.status_text)
        self.status_label.pack(fill='x')
        K.autowrap(self.status_label, theme.px(8), 160)
        K.RButton(line, theme, 'Exit', self._exit, kind='danger', icon='power', size='small', surface='CARD_SUB', tooltip='Stop lighting control and close the app').pack(side='right', padx=(theme.px(6), 0))
        K.RButton(line, theme, 'Settings', lambda: ui.show_page('Settings'), kind='subtle', icon='sliders', size='small', surface='CARD_SUB').pack(side='right')

        self.refresh_status()
        self.refresh_lighting()
        self.refresh_favourites()
        self.refresh_presets()
        self.area.set_layout(self._layout_home)

    def _layout_home(self, cw, padx, pady):
        theme = self.ui.theme
        gap = theme.px(16)
        stage_h = int(max(self.stage.min_height, min(self.stage.max_height, cw / 2.55)))
        if abs(int(self.stage.canvas.winfo_reqheight()) - stage_h) > 1:
            self.stage.canvas.configure(height=stage_h)
        y = pady
        items = [(self.stage, padx, y, cw, stage_h)]
        y += stage_h + gap
        if cw >= theme.px(780):
            lw = (cw - gap) * 11 // 20
            rw = cw - gap - lw
            self.colour_card.place(x=padx, y=y, width=lw, height='')
            self.light_card.place(x=padx + lw + gap, y=y, width=rw, height='')
            self.colour_card.update_idletasks()
            self.light_card.update_idletasks()
            self.colour_card.update_idletasks()
            self.light_card.update_idletasks()
            row_h = max(int(self.colour_card.winfo_reqheight()), int(self.light_card.winfo_reqheight()))
            items.append((self.colour_card, padx, y, lw, row_h))
            items.append((self.light_card, padx + lw + gap, y, rw, row_h))
            y += row_h + theme.px(14)
        else:
            self.colour_card.place(x=padx, y=y, width=cw, height='')
            self.colour_card.update_idletasks()
            self.colour_card.update_idletasks()
            lh = int(self.colour_card.winfo_reqheight())
            items.append((self.colour_card, padx, y, cw, lh))
            y += lh + gap
            self.light_card.place(x=padx, y=y, width=cw, height='')
            self.light_card.update_idletasks()
            self.light_card.update_idletasks()
            rh = int(self.light_card.winfo_reqheight())
            items.append((self.light_card, padx, y, cw, rh))
            y += rh + theme.px(14)
        self.strip.place(x=padx, y=y, width=cw, height='')
        self.strip.update_idletasks()
        self.strip.update_idletasks()
        sh = int(self.strip.winfo_reqheight())
        items.append((self.strip, padx, y, cw, sh))
        total_h = y + sh + pady + theme.px(6)
        return total_h, items

    # ------------------------------------------------------------------ actions
    def _color_edited(self, hex6):
        self.ui.app.set_colour([int(hex6[i:i + 2], 16) for i in (0, 2, 4)])

    def _set_brightness(self, pct):
        app = self.ui.app
        app.bright.set(int(pct))
        app.on_brightness()

    def _save_as_preset(self):
        open_preset_dialog(self.ui, initial_hex=_hex_of(self.ui.app.rgb))

    def _toggle_pause(self):
        app = self.ui.app
        if not app.active_effect_id or not app.light_on:
            return
        if bool(getattr(app, 'effect_paused', False)):
            app.resume_effect()
        else:
            app.pause_effect()
        self.refresh_lighting()

    def _stop(self):
        self.ui.app.stop_effect()
        self._paused = False
        self.refresh_lighting()

    def _exit(self):
        app = self.ui.app
        self.ui.confirm('Exit application', 'Close G6 KF RGB Control Centre? Lighting control and the tray icon will stop.',
                        app.quit_app, yes_text='Exit', danger=True)

    def _open_active_effect(self):
        app = self.ui.app
        eid = app.active_effect_id if (app.light_on and app.active_effect_id and app.active_effect_id in app.effect_by_id) else None
        if eid:
            self.ui.open_effect(eid)
        else:
            self.ui.show_page('Effects')

    def _open_effect(self, effect_id):
        app = self.ui.app
        if effect_id in app.effect_by_id:
            app.start_theme(effect_id=effect_id)
            self.ui.open_effect(effect_id)
        else:
            self.ui.show_page('Effects')

    # ------------------------------------------------------------------ refresh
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

    def refresh_lighting(self):
        if not self.built:
            return
        app = self.ui.app
        effect = app.effect_by_id.get(app.active_effect_id) if app.active_effect_id else None
        if not effect or not app.light_on:
            self._paused = False
        else:
            self._paused = bool(getattr(app, 'effect_paused', self._paused))
        paused = bool(self._paused)
        mode = self.ui.theme.mode
        if not app.light_on:
            sig = ('off', mode)
        elif effect:
            sig = ('effect', effect['id'], paused, mode)
        else:
            sig = ('static', _hex_of(app.rgb), int(app.bright.get()), mode)
        if sig == getattr(self, '_lighting_sig', None):
            return
        self._lighting_sig = sig
        if not app.light_on:
            self.state_pill.configure(text='Off', fg='TEXT2', bg='FIELD')
            self.effect_name.configure(text='Backlight is off')
            self.effect_detail.configure(text='Use Lighting in the top command bar to turn it back on.')
        elif effect:
            self.state_pill.configure(text='Paused' if paused else 'Running', fg='WARN' if paused else 'OK', bg='WARN_SOFT' if paused else 'OK_SOFT')
            self.effect_name.configure(text=effect['name'])
            self.effect_detail.configure(text=effect['description'])
        else:
            self.state_pill.configure(text='Static', fg='ACCENT', bg='ACCENT_SOFT')
            self.effect_name.configure(text='Static colour')
            self.effect_detail.configure(text='#%s at %d%% brightness' % (_hex_of(app.rgb), int(app.bright.get())))
        running = bool(effect) and app.light_on
        self.pause_button.configure(text='Resume' if paused else 'Pause', icon='play' if paused else 'pause', state='normal' if running else 'disabled')
        self.stop_button.configure(state='normal' if running else 'disabled')

    def refresh_favourites(self):
        if not self.built:
            return
        theme, app = self.ui.theme, self.ui.app
        favourites = [e for e in app.EFFECTS if e['id'] in app.effect_favorites][:4]
        sig = tuple(e['id'] for e in favourites)
        if sig == getattr(self, '_fav_sig', None):
            return
        self._fav_sig = sig
        for child in self.fav_box.winfo_children():
            child.destroy()
        if not favourites:
            K.label(theme, self.fav_box, 'Star effects in Effects Studio to pin quick shortcuts here.', 'small', 'TEXT3', 'CARD', anchor='w', justify='left').pack(fill='x', pady=theme.px(4))
            if hasattr(self, 'area'):
                self.area.relayout()
            return
        for effect in favourites:
            ListButton(self.fav_box, theme, effect['name'], command=lambda eid=effect['id']: self._open_effect(eid), icon='star_fill', detail=effect['category'], surface='CARD', icon_fg='WARN').pack(fill='x')
        if hasattr(self, 'area'):
            self.area.relayout()

    def refresh_presets(self):
        if not self.built:
            return
        theme, app = self.ui.theme, self.ui.app
        names = [n for n in app.preset_recent if n in app.presets]
        for name in sorted(app.preset_favorites):
            if name in app.presets and name not in names:
                names.append(name)
        for name in app.presets:
            if name not in names:
                names.append(name)
        names = names[:3]
        sig = tuple((name, '#' + str(app.presets[name]).lstrip('#').upper()) for name in names)
        if sig == getattr(self, '_preset_sig', None):
            return
        self._preset_sig = sig
        for child in self.preset_box.winfo_children():
            child.destroy()
        if not names:
            K.label(theme, self.preset_box, 'No presets yet. Create one in Presets & Scheduler.', 'small', 'TEXT3', 'CARD', anchor='w').pack(fill='x', pady=theme.px(4))
            if hasattr(self, 'area'):
                self.area.relayout()
            return
        for name, hx in sig:
            ListButton(self.preset_box, theme, name, command=lambda n=name: app.apply_preset_named(n), dot=hx, detail=hx, surface='CARD').pack(fill='x')
        if hasattr(self, 'area'):
            self.area.relayout()

    def on_color(self):
        if not self.built:
            return
        value = _hex_of(self.ui.app.rgb)
        if self.editor.get_hex() != value:
            self.editor.set_hex(value)
        if hasattr(self, 'colour_pill'):
            self.colour_pill.configure(text='#' + value)
        self.refresh_lighting()

    def on_theme(self):
        # All ListButtons, Pills, Cards and Labels restyle atomically via Theme.apply() without rebuilding widgets
        pass
