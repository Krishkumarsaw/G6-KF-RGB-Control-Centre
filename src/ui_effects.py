"""Effects Studio: pinned keyboard preview, searchable effect library, and structured parameter inspector."""
import tkinter as tk

import icons
import ui_kit as K
from effect_library import parse_hex
from ui_inputs import Pill, Select, clip_text
from ui_shell import Page
from ui_stage import KeyboardStage

ALL = 'All categories'


class types_ns:
    def __init__(self, body):
        self.body = body


class EffectRow(tk.Canvas):
    """One effect row: active bar, name, category/native tag, running indicator and favourite star."""

    def __init__(self, parent, ui, effect, page):
        self.ui, self.theme, self.effect, self.page = ui, ui.theme, effect, page
        theme = self.theme
        self._ch = theme.px(52)
        super().__init__(parent, height=self._ch, width=theme.px(200), bd=0, highlightthickness=0, takefocus=1, cursor='hand2')
        theme.bind(self, bg='CARD')
        theme.register(self)
        self._hover = self._focus = self._star_hover = False
        self._redraw_job = None
        self._cw = theme.px(200)
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<Enter>', lambda e: self._set(hover=True), add='+')
        self.bind('<Leave>', lambda e: self._set(hover=False, star_hover=False), add='+')
        self.bind('<Motion>', self._on_motion, add='+')
        self.bind('<FocusIn>', lambda e: self._set(focus=True), add='+')
        self.bind('<FocusOut>', lambda e: self._set(focus=False), add='+')
        self.bind('<ButtonRelease-1>', self._click, add='+')
        self.bind('<Return>', lambda e: self._start(), add='+')
        self.bind('<space>', lambda e: self._start(), add='+')
        self.bind('<Key-f>', lambda e: self._star(), add='+')
        self._draw()

    def _set(self, hover=None, focus=None, star_hover=None):
        changed = False
        if hover is not None and hover != self._hover:
            self._hover = hover
            changed = True
        if focus is not None and focus != self._focus:
            self._focus = focus
            changed = True
        if star_hover is not None and star_hover != self._star_hover:
            self._star_hover = star_hover
            changed = True
        if changed:
            self._draw()

    def _on_configure(self, event):
        if event.width != self._cw:
            self._cw = event.width
            # a window drag fires many Configure events for each of the ~50 rows: repaint once, when idle
            if self._redraw_job is None:
                try:
                    self._redraw_job = self.after_idle(self._redraw)
                except tk.TclError:
                    self._redraw_job = None

    def _redraw(self):
        self._redraw_job = None
        self._draw()

    def _star_hit(self, x):
        return x >= self._cw - self.theme.px(44)

    def _on_motion(self, event):
        self._set(star_hover=self._star_hit(event.x))

    def _click(self, event):
        if not (0 <= event.x <= self._cw and 0 <= event.y <= self._ch):
            return
        if self._star_hit(event.x):
            self._star()
        else:
            self._start()

    def _start(self):
        self.ui.app.start_theme(effect_id=self.effect['id'])

    def _star(self):
        self.ui.app.toggle_effect_favorite(self.effect['id'])

    def restyle(self):
        self._draw()

    def _draw(self):
        theme, p, app, effect = self.theme, self.theme.p, self.ui.app, self.effect
        try:
            self.delete('all')
            w, h = max(self._cw, 40), self._ch
            selected = app.selected_effect_id == effect['id']
            running = app.active_effect_id == effect['id'] and app.light_on
            fill = p['ACCENT_SOFT'] if selected else (p['CARD_HI'] if self._hover else p['CARD_SUB'])
            outline = p['ACCENT'] if (self._focus or selected) else (p['BORDER_HI'] if self._hover else p['BORDER'])
            K.draw_round(self, theme, w, h, theme.px(10), fill, outline, p['CARD'])
            if selected or running:
                bar_h = theme.px(24)
                bar_c = p['OK'] if running else p['ACCENT']
                K.draw_round(self, theme, theme.px(3), bar_h, theme.px(1), bar_c, None, fill, tag='abar')
                self.move('abar', theme.px(3), (h - bar_h) / 2.0)
            x = theme.px(14)
            if running:
                r = theme.px(4)
                self.create_oval(x, h / 2.0 - r, x + 2 * r, h / 2.0 + r, fill=p['OK'], outline='')
                x += 2 * r + theme.px(8)
            avail = w - x - theme.px(56)
            name = clip_text(theme, effect['name'], 'body_b', max(10, avail))
            self.create_text(x, h / 2.0 - theme.px(9), text=name, anchor='w', fill=p['TEXT'], font=theme.font('body_b'))
            native = effect['execution'] == 'native'
            cat_text = effect['category'] + ('  ·  Hardware Native' if native and effect['category'] != 'Native CLEVO' else '')
            cat = clip_text(theme, cat_text, 'caption', max(10, avail))
            self.create_text(x, h / 2.0 + theme.px(10), text=cat, anchor='w', fill=p['VIOLET'] if native else p['TEXT3'], font=theme.font('caption'))

            sx, sy = w - theme.px(24), h / 2.0
            if self._star_hover:
                sz = theme.px(28)
                K.draw_round(self, theme, sz, sz, theme.px(7), p['FIELD'], None, fill, tag='sh')
                self.move('sh', sx - sz / 2.0, sy - sz / 2.0)
            fav = effect['id'] in app.effect_favorites
            icons.draw(self, 'star_fill' if fav else 'star', sx, sy, theme.px(16), p['WARN'] if fav else (p['TEXT'] if self._star_hover else p['TEXT3']), surface=fill)
        except tk.TclError:
            pass


class EffectsPage(Page):
    name = 'Effects'

    def build(self, frame):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        self.rows = {}
        self._filter_job = None
        self.query = tk.StringVar(master=app, value='')
        self.category = tk.StringVar(master=app, value=ALL)
        self.view = 'All'
        self._param_widgets = []
        self._last_param_effect_id = None

        # The page itself never scrolls: the preview, library card and inspector card sit directly on the
        # stationary page wallpaper canvas; only internal library/details lists scroll inside solid CARD surfaces.
        self._slide_dx = 0
        self._fx_size = (0, 0)
        self.stage = KeyboardStage(frame, ui, self, max_height=230, min_height=130, surface='BG')

        # ---- Left pane: Effect Library
        left = K.Card(frame, theme, surface='BG', pad=14, accent='ACCENT')
        self.left_card = left
        l_head = K.frame(theme, left.body, 'CARD')
        l_head.pack(fill='x', pady=(0, theme.px(8)))
        K.label(theme, l_head, 'Effect Library', 'h3', 'TEXT', 'CARD', anchor='w').pack(side='left')
        self.count_label = K.label(theme, l_head, '', 'caption', 'ACCENT', 'CARD')
        self.count_label.pack(side='right')

        tools = K.frame(theme, left.body, 'CARD')
        tools.pack(fill='x')
        self.search = K.Field(tools, theme, self.query, width=14, icon='search', hint='Search name, category…', surface='CARD', clearable=True)
        self.search.pack(side='left', fill='x', expand=True)
        self.query.trace_add('write', lambda *_: self._queue_filter())
        self.category_select = Select(tools, theme, [ALL], self.category, command=lambda *_: self.refresh_list(), surface='CARD', width=156)
        self.category_select.pack(side='left', padx=(theme.px(8), 0))

        chips = K.frame(theme, left.body, 'CARD')
        chips.pack(fill='x', pady=(theme.px(10), theme.px(8)))
        self.chips = {}
        for key, text in (('All', 'All effects'), ('Favourites', 'Favourites')):
            chip = K.RButton(chips, theme, text, lambda k=key: self._set_view(k), kind='chip', size='small', surface='CARD', selected=(key == 'All'))
            chip.pack(side='left', padx=(0, theme.px(6)))
            self.chips[key] = chip

        self.list_area = K.ScrollArea(left.body, theme, 'CARD')
        self.list_area.pack(fill='both', expand=True)
        ui.register_scroll(self.list_area.canvas)
        self.list_box = self.list_area.inner
        self.empty_box = K.frame(theme, self.list_box, 'CARD')
        self.empty_label = K.label(theme, self.empty_box, 'No effects match your search.', 'small', 'TEXT2', 'CARD', anchor='w')
        self.empty_label.pack(anchor='w')
        self.empty_reset = K.RButton(self.empty_box, theme, 'Clear filters', self._reset_filters, kind='secondary', size='small', surface='CARD')
        self.empty_reset.pack(anchor='w', pady=(theme.px(8), 0))

        # ---- Right pane: Effect Inspector & Parameters
        right_card = K.Card(frame, theme, surface='BG', pad=6, accent='VIOLET')
        self.right_card = right_card
        self.detail_area = K.ScrollArea(right_card.body, theme, 'CARD', padx=theme.px(10), pady=theme.px(10))
        self.detail_area.pack(fill='both', expand=True)
        ui.register_scroll(self.detail_area.canvas)
        right = types_ns(body=self.detail_area.inner)

        head = K.frame(theme, right.body, 'CARD')
        head.pack(fill='x')
        self.name_label = K.label(theme, head, '', 'h2', 'TEXT', 'CARD', anchor='w', justify='left')
        self.name_label.pack(side='left', fill='x', expand=True)
        K.autowrap(self.name_label, theme.px(90), 120)
        self.state_pill = Pill(head, theme, 'Selected', 'TEXT2', 'FIELD', 'CARD', dot=True)
        self.state_pill.pack(side='right')

        meta = K.frame(theme, right.body, 'CARD')
        meta.pack(fill='x', pady=(theme.px(4), 0))
        self.exec_pill = Pill(meta, theme, 'Software', 'VIOLET', 'VIOLET_SOFT', 'CARD')
        self.exec_pill.pack(side='left')
        self.cat_label = K.label(theme, meta, '', 'caption', 'TEXT3', 'CARD', anchor='w')
        self.cat_label.pack(side='left', padx=(theme.px(8), 0))

        info = K.label(theme, right.body, '', 'small', 'TEXT2', 'CARD', anchor='w', justify='left', textvariable=app.effect_info)
        info.pack(fill='x', pady=(theme.px(8), 0))
        K.autowrap(info, theme.px(6), 120)

        actions = K.frame(theme, right.body, 'CARD')
        actions.pack(fill='x', pady=(theme.px(12), 0))
        self.start_button = K.RButton(actions, theme, 'Start effect', self._start_selected, kind='primary', icon='play', surface='CARD')
        self.start_button.pack(side='left')
        self.fav_button = K.RButton(actions, theme, 'Favourite', self._toggle_fav, kind='secondary', icon='star', surface='CARD')
        self.fav_button.pack(side='left', padx=(theme.px(8), 0))
        self.stop_button = K.RButton(actions, theme, 'Stop', self._stop, kind='ghost', icon='stop', surface='CARD')
        self.stop_button.pack(side='left', padx=(theme.px(8), 0))

        # Playback & Speed sub-card
        timing_card = K.Card(right.body, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        timing_card.pack(fill='x', pady=(theme.px(14), 0))
        K.label(theme, timing_card.body, 'PLAYBACK & TIMING', 'caption', 'TEXT3', 'CARD_SUB', anchor='w').pack(fill='x', pady=(0, theme.px(6)))
        self.speed_row = K.frame(theme, timing_card.body, 'CARD_SUB')
        self.speed_row.pack(fill='x')
        self.speed_label = K.label(theme, self.speed_row, 'Speed', 'body', 'TEXT', 'CARD_SUB')
        self.speed_label.pack(side='left')
        K.label(theme, self.speed_row, '', 'body_b', 'ACCENT', 'CARD_SUB', textvariable=app.speed_value).pack(side='right')
        self.speed_slider = K.Slider(timing_card.body, theme, 1, 1000, variable=app.speed, command=lambda *_: app.on_speed(), surface='CARD_SUB')
        self.speed_slider.pack(fill='x', pady=(theme.px(4), 0))
        self.opts = K.frame(theme, timing_card.body, 'CARD_SUB')
        self.opts.pack(fill='x')
        once_row = K.frame(theme, self.opts, 'CARD_SUB')
        self.once_label = K.label(theme, once_row, 'Play once', 'body', 'TEXT', 'CARD_SUB')
        self.once_label.pack(side='left')
        self.once_toggle = K.Toggle(once_row, theme, app.once, command=lambda *_: app.on_once(), surface='CARD_SUB')
        self.once_toggle.pack(side='right')
        self.once_row = once_row

        # Effect-specific parameters sub-card
        self.params_card = K.Card(right.body, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        self.params_title = K.label(theme, self.params_card.body, 'EFFECT PARAMETERS', 'caption', 'TEXT3', 'CARD_SUB', anchor='w')
        self.params_title.pack(fill='x', pady=(0, theme.px(4)))
        self.params_frame = K.frame(theme, self.params_card.body, 'CARD_SUB')
        self.params_frame.pack(fill='x')

        # Global output sub-card
        self.bright_card = K.Card(right.body, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
        self.bright_card.pack(fill='x', pady=(theme.px(10), 0))
        K.label(theme, self.bright_card.body, 'MASTER OUTPUT', 'caption', 'TEXT3', 'CARD_SUB', anchor='w').pack(fill='x', pady=(0, theme.px(6)))
        bright_row = K.frame(theme, self.bright_card.body, 'CARD_SUB')
        bright_row.pack(fill='x')
        K.label(theme, bright_row, 'Brightness', 'body', 'TEXT', 'CARD_SUB').pack(side='left')
        K.label(theme, bright_row, '', 'body_b', 'ACCENT', 'CARD_SUB', textvariable=ui.brightness_text).pack(side='right')
        K.Slider(self.bright_card.body, theme, 0, 100, variable=app.bright, command=lambda *_: app.on_brightness(), surface='CARD_SUB').pack(fill='x', pady=(theme.px(4), 0))

        cats = []
        for effect in app.EFFECTS:
            if effect['category'] not in cats:
                cats.append(effect['category'])
        self.category_select.configure(values=[ALL] + cats)
        for effect in app.EFFECTS:
            self.rows[effect['id']] = EffectRow(self.list_box, ui, effect, self)
        self.refresh_list()
        app.select_effect_controls(app.selected_effect_id)
        self.update_selection()
        frame.bind('<Configure>', lambda e: self._layout_effects(e.width, e.height), add='+')
        self._layout_effects(frame.winfo_width(), frame.winfo_height())

    def _set_slide_offset(self, dx):
        dx = int(dx)
        if dx == self._slide_dx:
            return
        self._slide_dx = dx
        self._layout_effects()

    def _layout_effects(self, w=None, h=None):
        theme = self.ui.theme
        try:
            w = int(w or self.frame.winfo_width() or 900)
            h = int(h or self.frame.winfo_height() or 680)
        except tk.TclError:
            return
        if w < 100 or h < 100:
            return
        self._fx_size = (w, h)
        padx, pady, gap = theme.px(26), theme.px(20), theme.px(16)
        cw = max(160, w - 2 * padx)
        stage_h = int(max(self.stage.min_height, min(self.stage.max_height, cw / 2.55)))
        if abs(int(self.stage.canvas.winfo_reqheight()) - stage_h) > 1:
            self.stage.canvas.configure(height=stage_h)
        dx = self._slide_dx
        self.stage.place(x=padx + dx, y=pady, width=cw, height=stage_h)
        top_y = pady + stage_h + theme.px(14)
        rem_h = max(theme.px(200), h - pady - top_y)
        if cw >= theme.px(820):
            lw = (cw - gap) * 5 // 9
            rw = cw - gap - lw
            self.left_card.place(x=padx + dx, y=top_y, width=lw, height=rem_h)
            self.right_card.place(x=padx + lw + gap + dx, y=top_y, width=rw, height=rem_h)
        else:
            half_h = max(theme.px(160), (rem_h - gap) // 2)
            self.left_card.place(x=padx + dx, y=top_y, width=cw, height=half_h)
            self.right_card.place(x=padx + dx, y=top_y + half_h + gap, width=cw, height=rem_h - half_h - gap)

    # ------------------------------------------------------------------ list
    def _set_view(self, key):
        self.view = key
        for name, chip in self.chips.items():
            chip.configure(selected=(name == key))
        self.refresh_list()

    def _reset_filters(self):
        self.query.set('')
        self.category.set(ALL)
        self._set_view('All')

    def _queue_filter(self):
        if self._filter_job:
            try:
                self.ui.root.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.ui.root.after(120, self.refresh_list)

    def visible_effects(self):
        app = self.ui.app
        query = self.query.get().strip().lower()
        category = self.category.get()
        result = []
        for effect in app.EFFECTS:
            if category != ALL and effect['category'] != category:
                continue
            if self.view == 'Favourites' and effect['id'] not in app.effect_favorites:
                continue
            if query and query not in (effect['name'] + ' ' + effect['category'] + ' ' + effect['description']).lower():
                continue
            result.append(effect)
        return result

    def refresh_list(self):
        if not self.built:
            return
        self._filter_job = None
        effects = self.visible_effects()
        for row in self.rows.values():
            row.pack_forget()
        self.empty_box.pack_forget()
        gap = self.ui.theme.px(5)
        for effect in effects:
            row = self.rows[effect['id']]
            row.pack(fill='x', pady=(0, gap))
            row._draw()
        if not effects:
            text = 'No favourites yet. Click the star on an effect to pin it.' if self.view == 'Favourites' and not self.query.get().strip() else 'No effects match your current search or category filter.'
            self.empty_label.configure(text=text)
            self.empty_box.pack(fill='x', pady=self.ui.theme.px(14), padx=self.ui.theme.px(4))
        total = len(self.ui.app.EFFECTS)
        self.count_label.configure(text='%d / %d shown' % (len(effects), total) if len(effects) != total else '%d effects' % total)
        self._refresh_buttons()

    def refresh_favourites(self):
        if not self.built:
            return
        if self.view == 'Favourites':
            self.refresh_list()
        else:
            for row in self.rows.values():
                row._draw()
        self._refresh_buttons()

    def update_selection(self):
        if not self.built:
            return
        for row in self.rows.values():
            row._draw()
        self._refresh_buttons()

    def _refresh_buttons(self):
        app = self.ui.app
        effect = app.effect_by_id.get(app.selected_effect_id)
        if not effect:
            return
        running = app.active_effect_id == effect['id'] and app.light_on
        self.name_label.configure(text=effect['name'])
        self.state_pill.configure(text='Running' if running else 'Selected', fg='OK' if running else 'TEXT2', bg='OK_SOFT' if running else 'FIELD')
        native = effect['execution'] == 'native'
        self.exec_pill.configure(text='Native CLEVO' if native else 'Software RGB', fg='VIOLET' if native else 'ACCENT', bg='VIOLET_SOFT' if native else 'ACCENT_SOFT')
        self.cat_label.configure(text=effect['category'])
        self.start_button.configure(text='Restart effect' if running else 'Start effect')
        fav = effect['id'] in app.effect_favorites
        self.fav_button.configure(text='Favourited' if fav else 'Favourite', icon='star_fill' if fav else 'star')
        self.stop_button.configure(state='normal' if app.active_effect_id else 'disabled')

    # ------------------------------------------------------------------ actions
    def _start_selected(self):
        self.ui.app.start_theme(effect_id=self.ui.app.selected_effect_id)

    def _toggle_fav(self):
        self.ui.app.toggle_effect_favorite(self.ui.app.selected_effect_id)

    def _stop(self):
        self.ui.app.stop_effect()
        self.update_selection()

    # ------------------------------------------------------------------ parameters
    def show_parameters(self, effect, params):
        if not self.built:
            return
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        has_speed, has_once = 'speed' in params, 'once' in params
        self.speed_slider.configure(state='normal' if has_speed else 'disabled')
        self.speed_label.configure(text='Speed' if has_speed else 'Speed (not used by this effect)')
        for child in self.params_frame.winfo_children():
            child.destroy()
        self.once_row.pack_forget()
        self.params_card.pack_forget()
        if has_once:
            self.once_row.pack(fill='x', pady=(theme.px(10), 0))
        extra = [d for d in effect['parameters'] if d['id'] not in ('speed', 'once')]
        if extra:
            self.params_card.pack(fill='x', pady=(theme.px(10), 0), before=self.bright_card)
        for definition in extra:
            self._param_row(definition, params)
        if effect['id'] != self._last_param_effect_id:
            self._last_param_effect_id = effect['id']
            self.detail_area.scroll_top()
        self._refresh_buttons()
        self.update_selection()

    def _param_row(self, definition, params):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        key, kind = definition['id'], definition['kind']
        value = params.get(key, definition['default'])
        row = K.frame(theme, self.params_frame, 'CARD_SUB')
        row.pack(fill='x', pady=(theme.px(8), 0))
        top = K.frame(theme, row, 'CARD_SUB')
        top.pack(fill='x')
        K.label(theme, top, definition['label'], 'body', 'TEXT', 'CARD_SUB').pack(side='left')
        if kind == 'bool':
            var = tk.BooleanVar(master=app, value=bool(value))
            K.Toggle(top, theme, var, command=lambda *_: app.set_effect_parameter(key, var.get()), surface='CARD_SUB').pack(side='right')
        elif kind == 'number':
            var = tk.IntVar(master=app, value=int(value))
            shown = tk.StringVar(master=app, value=str(int(value)))
            K.label(theme, top, '', 'body_b', 'ACCENT', 'CARD_SUB', textvariable=shown).pack(side='right')

            def changed(v, k=key, label=shown):
                label.set(str(int(float(v))))
                app.set_effect_parameter(k, int(float(v)))

            K.Slider(row, theme, definition.get('min', 0), definition.get('max', 100), variable=var, command=changed, surface='CARD_SUB').pack(fill='x', pady=(theme.px(4), 0))
        elif kind == 'color':
            var = tk.StringVar(master=app, value=str(value).upper())
            chip = tk.Canvas(top, width=theme.px(28), height=theme.px(26), bd=0, highlightthickness=0, cursor='hand2')
            theme.bind(chip, bg='CARD_SUB')

            def paint(c=chip, v=var):
                try:
                    c.delete('all')
                    K.draw_round(c, theme, theme.px(28), theme.px(26), theme.px(7), v.get() if self._valid(v.get()) else theme.p['FIELD'], theme.p['BORDER_HI'], theme.p['CARD_SUB'])
                except tk.TclError:
                    pass

            chip.restyle = paint
            theme.register(chip)
            paint()
            field = K.Field(top, theme, var, width=8, mono=True, surface='CARD_SUB')

            def commit(_e=None, k=key, v=var):
                text = v.get().strip()
                if self._valid(text):
                    chosen = '#' + text.lstrip('#').upper()
                    v.set(chosen)
                    paint()
                    app.set_effect_parameter(k, chosen)
                else:
                    v.set(str(app._effect_params(app.selected_effect_id).get(k, '#FFFFFF')).upper())
                    paint()
                    ui.notify('Use a colour like #RRGGBB.', 'warn')
                return 'break'

            def pick(k=key, v=var):
                ui.choose_color(v.get(), lambda hex6: (v.set('#' + hex6), paint(), app.set_effect_parameter(k, '#' + hex6)), 'Choose effect colour')

            field.pack(side='right')
            chip.pack(side='right', padx=(0, theme.px(8)))
            chip.bind('<Button-1>', lambda e: pick(), add='+')
            field.entry.bind('<Return>', commit, add='+')
            field.entry.bind('<FocusOut>', lambda e: commit(), add='+')

    @staticmethod
    def _valid(text):
        try:
            parse_hex(text)
            return True
        except (ValueError, TypeError):
            return False

    def on_color(self):
        pass
