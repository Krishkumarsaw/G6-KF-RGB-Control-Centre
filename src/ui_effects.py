"""Effects Studio: pinned keyboard preview, searchable effect library, and structured parameter inspector."""
import tkinter as tk

import icons
import theme as T
import ui_kit as K
from effect_library import categories as effect_categories, category_counts, parse_hex
from cycle_color import DEFAULT_USER_PALETTE, parse_palette_list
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
        self._draw_sig = None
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
        if self.theme.was_drag_scrolled():
            return
        self.theme.notify_interaction(self)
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
        self._draw(force=True)

    def _draw(self, force=False):
        theme, p, app, effect = self.theme, self.theme.p, self.ui.app, self.effect
        try:
            w, h = max(self._cw, 40), self._ch
            selected = app.selected_effect_id == effect['id']
            running = app.active_effect_id == effect['id'] and app.light_on
            paused = bool(getattr(app, 'effect_paused', False)) if running else False
            fav = effect['id'] in app.effect_favorites
            sig = (w, h, selected, running, paused, fav, self._hover, self._focus, self._star_hover, theme.mode)
            if not force and sig == self._draw_sig:
                return
            self._draw_sig = sig
            K.swap_begin(self)
            try:
                if selected:
                    fill = p['ACCENT_SOFT']
                elif running:
                    fill = T.mix(p['CARD_SUB'], p['WARN_SOFT'] if paused else p['OK_SOFT'], 0.45)
                else:
                    fill = p['CARD_HI'] if self._hover else p['CARD_SUB']
                if self._focus or selected:
                    outline = p['ACCENT']
                elif running:
                    outline = p['WARN'] if paused else p['OK']
                else:
                    outline = p['BORDER_HI'] if self._hover else p['BORDER']
                K.draw_round(self, theme, w, h, theme.px(10), fill, outline, p['CARD'])
                if selected or running:
                    bar_h = theme.px(24)
                    bar_c = (p['WARN'] if paused else p['OK']) if running else p['ACCENT']
                    K.draw_round(self, theme, theme.px(3), bar_h, theme.px(1), bar_c, None, fill, tag='abar')
                    self.move('abar', theme.px(3), (h - bar_h) / 2.0)
                x = theme.px(14)
                if running:
                    r = theme.px(4)
                    dot_c = p['WARN'] if paused else p['OK']
                    self.create_oval(x, h / 2.0 - r, x + 2 * r, h / 2.0 + r, fill=dot_c, outline='')
                    x += 2 * r + theme.px(8)
                badge_txt = ('PAUSED' if paused else 'ACTIVE') if running else None
                badge_w = (theme.measure(badge_txt, 'caption') + theme.px(16)) if badge_txt else 0
                badge_pad = (badge_w + theme.px(10)) if badge_txt else 0
                avail = w - x - theme.px(52) - badge_pad
                name = clip_text(theme, effect['name'], 'body_b', max(10, avail))
                self.create_text(x, h / 2.0 - theme.px(9), text=name, anchor='w', fill=p['TEXT'], font=theme.font('body_b'))
                native = effect['execution'] == 'native'
                cat_text = effect['category'] + ('  ·  Hardware Native' if native and effect['category'] != 'Native CLEVO' else '')
                cat = clip_text(theme, cat_text, 'caption', max(10, avail))
                self.create_text(x, h / 2.0 + theme.px(10), text=cat, anchor='w', fill=p['VIOLET'] if native else p['TEXT3'], font=theme.font('caption'))

                if badge_txt:
                    bh = theme.px(20)
                    bx = w - theme.px(44) - badge_w
                    by = (h - bh) / 2.0
                    bg_b = p['WARN_SOFT'] if paused else p['OK_SOFT']
                    fg_b = p['WARN'] if paused else p['OK']
                    bd_b = T.mix(bg_b, fg_b, 0.55)
                    K.draw_round(self, theme, badge_w, bh, bh // 2, bg_b, bd_b, fill, tag='act_pill')
                    self.move('act_pill', bx, by)
                    self.create_text(bx + badge_w / 2.0, by + bh / 2.0, text=badge_txt, fill=fg_b, font=theme.font('caption'))

                sx, sy = w - theme.px(24), h / 2.0
                if self._star_hover:
                    sz = theme.px(28)
                    K.draw_round(self, theme, sz, sz, theme.px(7), p['FIELD'], None, fill, tag='sh')
                    self.move('sh', sx - sz / 2.0, sy - sz / 2.0)
                icons.draw(self, 'star_fill' if fav else 'star', sx, sy, theme.px(16), p['WARN'] if fav else (p['TEXT'] if self._star_hover else p['TEXT3']), surface=fill)
            finally:
                K.swap_end(self)
        except tk.TclError:
            pass


class EffectsPage(Page):
    name = 'Effects'

    def build(self, frame):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        self.rows = {}
        self._filter_job = None
        self._suspend_filter = False
        self.query = tk.StringVar(master=app, value='')
        self.category = tk.StringVar(master=app, value=ALL)
        self._selected_category = ALL
        self.view = 'All'
        self._param_widgets = []
        self._param_vars = {}
        self._param_syncers = {}
        self._last_param_effect_id = None
        self._shown_effect_id = None
        self._last_visible_ids = None
        self._last_selected_id = app.selected_effect_id
        self._last_active_id = app.active_effect_id
        self._last_light_on = app.light_on
        self._last_paused = bool(getattr(app, 'effect_paused', False))
        self._last_favorites = set(app.effect_favorites)
        self._btn_sig = None

        body = self.scroll_area(frame)
        self.stage = KeyboardStage(body, ui, self, max_height=230, min_height=130, surface='BG')

        # ---- Left pane: Effect Library
        left = K.Card(body, theme, surface='BG', pad=14, accent='ACCENT')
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
        self.category_select = Select(tools, theme, [ALL], self.category, command=self._on_category_picked, surface='CARD', width=164)
        self.category_select.pack(side='left', padx=(theme.px(8), 0))

        chips = K.frame(theme, left.body, 'CARD')
        chips.pack(fill='x', pady=(theme.px(10), theme.px(8)))
        self.chips = {}
        for key, text in (('All', 'All'), ('Single', 'Single-Colour'), ('Multi', 'Multi-Colour'), ('Favourites', 'Favourites')):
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
        right_card = K.Card(body, theme, surface='BG', pad=6, accent='VIOLET')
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

        self._update_category_labels()
        for effect in app.EFFECTS:
            self.rows[effect['id']] = EffectRow(self.list_box, ui, effect, self)
        self.refresh_list(reset_scroll=True)
        app.select_effect_controls(app.selected_effect_id)
        self.update_selection()
        self.area.set_layout(self._layout_effects)

    def _layout_effects(self, cw, padx, pady):
        theme = self.ui.theme
        gap = theme.px(16)
        vh = max(theme.px(200), int(getattr(self.area, '_vp_h', 0) or self.frame.winfo_height() or 680))
        stage_h = int(max(self.stage.min_height, min(self.stage.max_height, cw / 2.55)))
        if abs(int(self.stage.canvas.winfo_reqheight()) - stage_h) > 1:
            self.stage.canvas.configure(height=stage_h)
        items = [(self.stage, padx, pady, cw, stage_h)]
        top_y = pady + stage_h + theme.px(14)
        if cw >= theme.px(820):
            min_pane = theme.px(320)
            rem_h = max(min_pane, vh - pady - top_y)
            lw = (cw - gap) * 5 // 9
            rw = cw - gap - lw
            items.append((self.left_card, padx, top_y, lw, rem_h))
            items.append((self.right_card, padx + lw + gap, top_y, rw, rem_h))
            total_h = max(vh, top_y + rem_h + pady)
        else:
            min_half = theme.px(260)
            avail = max(min_half * 2 + gap, vh - pady - top_y)
            half_h = max(min_half, (avail - gap) // 2)
            bottom_h = max(min_half, avail - half_h - gap)
            items.append((self.left_card, padx, top_y, cw, half_h))
            items.append((self.right_card, padx, top_y + half_h + gap, cw, bottom_h))
            total_h = max(vh, top_y + half_h + gap + bottom_h + pady)
        return total_h, items

    # ------------------------------------------------------------------ list
    def _on_category_picked(self, label):
        self._selected_category = self._category_by_label.get(label, ALL)
        self.refresh_list(reset_scroll=True)

    def _update_category_labels(self):
        app = self.ui.app
        query = self.query.get().strip().lower()
        matching_by_cat = {}
        total_matching = 0
        for effect in app.EFFECTS:
            if self.view == 'Favourites' and effect['id'] not in app.effect_favorites:
                continue
            if self.view == 'Single' and effect.get('color_mode') != 'single':
                continue
            if self.view == 'Multi' and effect.get('color_mode') != 'multi':
                continue
            if query and query not in effect.get('_search_blob', ''):
                continue
            total_matching += 1
            cat = effect['category']
            matching_by_cat[cat] = matching_by_cat.get(cat, 0) + 1

        all_lbl = f"{ALL} ({total_matching})"
        mapping = {all_lbl: ALL}
        labels = [all_lbl]
        selected_lbl = all_lbl
        for cat in effect_categories():
            c_count = matching_by_cat.get(cat, 0)
            if c_count == 0 and cat != self._selected_category:
                continue
            lbl = f"{cat} ({c_count})"
            mapping[lbl] = cat
            labels.append(lbl)
            if cat == self._selected_category:
                selected_lbl = lbl
        self._all_label = all_lbl
        self._category_by_label = mapping
        self.category_select.configure(values=labels)
        if self.category.get() != selected_lbl:
            self.category.set(selected_lbl)

    def _set_view(self, key):
        if key != self.view:
            self.view = key
            for name, chip in self.chips.items():
                chip.configure(selected=(name == key))
        self.refresh_list(reset_scroll=True)

    def _reset_filters(self):
        if self._filter_job:
            try:
                self.ui.root.after_cancel(self._filter_job)
            except tk.TclError:
                pass
            self._filter_job = None
        self._selected_category = ALL
        self.view = 'All'
        for name, chip in self.chips.items():
            chip.configure(selected=(name == 'All'))
        if self.query.get():
            self.query.set('')
        self.refresh_list(reset_scroll=True)

    def _queue_filter(self):
        if getattr(self, '_suspend_filter', False):
            return
        if self._filter_job:
            try:
                self.ui.root.after_cancel(self._filter_job)
            except tk.TclError:
                pass
        self._filter_job = self.ui.root.after(90, lambda: self.refresh_list(reset_scroll=True))

    def prepare_for_effect(self, effect_id):
        """Prepare category, filters, selection and list membership before EffectsPage is shown."""
        if not self.built:
            return False
        app = self.ui.app
        effect = app.effect_by_id.get(effect_id)
        if not effect:
            return False
        if self._filter_job:
            try:
                self.ui.root.after_cancel(self._filter_job)
            except tk.TclError:
                pass
            self._filter_job = None
        if self.query.get():
            self._suspend_filter = True
            try:
                self.query.set('')
            finally:
                self._suspend_filter = False
        if (
            (self.view == 'Single' and effect.get('color_mode') != 'single')
            or (self.view == 'Multi' and effect.get('color_mode') != 'multi')
            or (self.view == 'Favourites' and effect_id not in app.effect_favorites)
        ):
            self.view = 'All'
            for name, chip in self.chips.items():
                chip.configure(selected=(name == 'All'))
        self._selected_category = effect['category']
        app.selected_effect_id = effect_id
        app.select_effect_controls(effect_id)
        self.refresh_list(reset_scroll=False)
        self.update_selection()
        return True

    def scroll_to_effect(self, effect_id):
        """Synchronously bring the target EffectRow cleanly into view without race conditions."""
        if not self.built:
            return False
        row = self.rows.get(effect_id)
        if row is None:
            return False
        if hasattr(self, 'area') and self.area.scroll_y() > 0:
            self.area.scroll_top()
        try:
            self.list_area.update_idletasks()
        except tk.TclError:
            pass
        if self.list_area.scroll_widget_into_view(row, align='center'):
            row._draw(force=True)
            return True
        # Defer once to <Configure> only when viewport has not yet received its realized size
        def _once_ready(_e=None):
            try:
                if int(self.list_area.canvas.winfo_height()) >= 20:
                    self.list_area.canvas.unbind('<Configure>', cid)
                    self.list_area.scroll_widget_into_view(row, align='center')
                    row._draw(force=True)
            except tk.TclError:
                pass
        cid = self.list_area.canvas.bind('<Configure>', _once_ready, add='+')
        return True

    def visible_effects(self):
        app = self.ui.app
        query = self.query.get().strip().lower()
        category = self._selected_category
        result = []
        for effect in app.EFFECTS:
            if category != ALL and effect['category'] != category:
                continue
            if self.view == 'Favourites' and effect['id'] not in app.effect_favorites:
                continue
            if self.view == 'Single' and effect.get('color_mode') != 'single':
                continue
            if self.view == 'Multi' and effect.get('color_mode') != 'multi':
                continue
            if query and query not in effect.get('_search_blob', (effect['name'] + ' ' + effect['category'] + ' ' + effect['description']).lower()):
                continue
            result.append(effect)
        return result

    def refresh_list(self, reset_scroll=False):
        if not self.built:
            return
        self._filter_job = None
        self._update_category_labels()
        effects = self.visible_effects()
        visible_ids = tuple(e['id'] for e in effects)
        list_changed = (visible_ids != self._last_visible_ids)
        if list_changed:
            old_ids = self._last_visible_ids or ()
            for eid in old_ids:
                row = self.rows.get(eid)
                if row is not None:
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
            self._last_visible_ids = visible_ids
            self.list_area.sync_scroll(reset_top=bool(reset_scroll))
        elif reset_scroll:
            self.list_area.scroll_top()
        total = len(self.ui.app.EFFECTS)
        cnt_text = '%d / %d shown' % (len(effects), total) if len(effects) != total else '%d effects' % total
        if self.count_label.cget('text') != cnt_text:
            self.count_label.configure(text=cnt_text)
        self._refresh_buttons()

    def refresh_favourites(self):
        if not self.built:
            return
        app = self.ui.app
        cur_favs = set(app.effect_favorites)
        changed = cur_favs ^ self._last_favorites
        self._last_favorites = cur_favs
        if self.view == 'Favourites':
            self.refresh_list(reset_scroll=False)
        else:
            for eid in changed:
                row = self.rows.get(eid)
                if row is not None:
                    row._draw()
        self._refresh_buttons()

    def update_selection(self):
        if not self.built:
            return
        app = self.ui.app
        sel, act, on = app.selected_effect_id, app.active_effect_id, bool(app.light_on)
        paused = bool(getattr(app, 'effect_paused', False))
        dirty = set()
        if sel != self._last_selected_id:
            if self._last_selected_id:
                dirty.add(self._last_selected_id)
            if sel:
                dirty.add(sel)
            self._last_selected_id = sel
        if act != self._last_active_id or on != self._last_light_on or paused != self._last_paused:
            if self._last_active_id:
                dirty.add(self._last_active_id)
            if act:
                dirty.add(act)
            self._last_active_id = act
            self._last_light_on = on
            self._last_paused = paused
        for eid in dirty:
            row = self.rows.get(eid)
            if row is not None:
                row._draw()
        self._refresh_buttons()

    def _refresh_buttons(self):
        app = self.ui.app
        effect = app.effect_by_id.get(app.selected_effect_id)
        if not effect:
            return
        running = app.active_effect_id == effect['id'] and app.light_on
        paused = bool(getattr(app, 'effect_paused', False)) if running else False
        fav = effect['id'] in app.effect_favorites
        stop_st = 'normal' if app.active_effect_id else 'disabled'
        sig = (effect['id'], running, paused, fav, stop_st, self.ui.theme.mode)
        if sig == self._btn_sig:
            return
        self._btn_sig = sig
        self.name_label.configure(text=effect['name'])
        self.state_pill.configure(
            text=('Paused' if paused else 'Running') if running else 'Selected',
            fg=('WARN' if paused else 'OK') if running else 'TEXT2',
            bg=('WARN_SOFT' if paused else 'OK_SOFT') if running else 'FIELD',
        )
        native = effect['execution'] == 'native'
        self.exec_pill.configure(text='Native CLEVO' if native else 'Software RGB', fg='VIOLET' if native else 'ACCENT', bg='VIOLET_SOFT' if native else 'ACCENT_SOFT')
        self.cat_label.configure(text='' if effect['category'] == 'Native CLEVO' else effect['category'])
        self.start_button.configure(text='Restart effect' if running else 'Start effect')
        self.fav_button.configure(text='Favourited' if fav else 'Favourite', icon='star_fill' if fav else 'star')
        self.stop_button.configure(state=stop_st)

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
        speed_txt = 'Speed' if has_speed else 'Speed (not used by this effect)'
        if self.speed_label.cget('text') != speed_txt:
            self.speed_label.configure(text=speed_txt)
        if self._shown_effect_id == effect['id']:
            self._sync_param_vars(params)
            self.refresh_parameter_visibility()
            self._refresh_buttons()
            return
        self._shown_effect_id = effect['id']
        self._param_vars = {}
        self._param_syncers = {}
        for child in self.params_frame.winfo_children():
            child.destroy()
        self.once_row.pack_forget()
        self.params_card.pack_forget()
        if has_once:
            self.once_row.pack(fill='x', pady=(theme.px(10), 0))
        extra = [d for d in effect['parameters'] if d['id'] not in ('speed', 'once') and d.get('group') != 'random_cycle']
        random_defs = [d for d in effect['parameters'] if d.get('group') == 'random_cycle']
        if extra or random_defs:
            self.params_card.pack(fill='x', pady=(theme.px(10), 0), before=self.bright_card)
        for definition in extra:
            self._param_row(self.params_frame, definition, params)
        self._random_cycle_box = None
        if random_defs:
            self._build_random_cycle_section(random_defs, params)
        if effect['id'] != self._last_param_effect_id:
            self._last_param_effect_id = effect['id']
            self.detail_area.scroll_top()
        else:
            self.detail_area.sync_scroll(reset_top=False)
        self._refresh_buttons()

    def _sync_param_vars(self, params):
        for key, fn in list(self._param_syncers.items()):
            if key in params:
                try:
                    fn(params[key])
                except (tk.TclError, ValueError, TypeError):
                    pass

    def refresh_parameter_visibility(self):
        if not self.built:
            return
        app = self.ui.app
        effect = app.effect_by_id.get(app.selected_effect_id)
        if not effect:
            return
        params = app._effect_params(effect['id'])
        self._sync_param_vars(params)
        if getattr(self, '_random_cycle_box', None) is not None and self._random_cycle_box.winfo_exists():
            random_defs = [d for d in effect['parameters'] if d.get('group') == 'random_cycle']
            self._render_random_cycle_details(random_defs, params)
            self.detail_area.sync_scroll(reset_top=False)

    def _build_random_cycle_section(self, random_defs, params):
        theme, app = self.ui.theme, self.ui.app
        sep = K.separator(theme, self.params_frame, 'BORDER')
        sep.pack(fill='x', pady=(theme.px(12), theme.px(8)))
        top_def = next((d for d in random_defs if d['id'] == 'random_after_cycle'), None)
        if top_def is not None:
            head = K.frame(theme, self.params_frame, 'CARD_SUB')
            head.pack(fill='x')
            left = K.frame(theme, head, 'CARD_SUB')
            left.pack(side='left', fill='x', expand=True)
            K.label(theme, left, 'Random Colour After Cycle', 'body_b', 'TEXT', 'CARD_SUB', anchor='w').pack(fill='x')
            hint = K.label(theme, left, 'Automatically switch colour after each completed cycle.', 'caption', 'TEXT3', 'CARD_SUB', anchor='w', justify='left')
            hint.pack(fill='x')
            K.autowrap(hint, theme.px(12), 120)
            var = tk.BooleanVar(master=app, value=bool(params.get('random_after_cycle', False)))
            self._param_vars['random_after_cycle'] = var
            self._param_syncers['random_after_cycle'] = lambda val, v=var: v.set(bool(val)) if bool(v.get()) != bool(val) else None
            K.Toggle(head, theme, var, command=lambda *_: app.set_effect_parameter('random_after_cycle', var.get()), surface='CARD_SUB').pack(side='right', padx=(theme.px(8), 0))
        self._random_cycle_box = K.frame(theme, self.params_frame, 'CARD_SUB')
        self._random_cycle_box.pack(fill='x')
        self._render_random_cycle_details(random_defs, params)

    def _render_random_cycle_details(self, random_defs, params):
        box = getattr(self, '_random_cycle_box', None)
        if box is None:
            return
        for definition in random_defs:
            pid = definition['id']
            if pid != 'random_after_cycle':
                self._param_vars.pop(pid, None)
                self._param_syncers.pop(pid, None)
        for child in box.winfo_children():
            child.destroy()
        if not params.get('random_after_cycle'):
            box.pack_forget()
            return
        box.pack(fill='x', pady=(self.ui.theme.px(4), 0))
        mode = str(params.get('random_color_mode', 'avoid_previous'))
        trans = str(params.get('random_transition', 'smooth'))
        for definition in random_defs:
            pid = definition['id']
            if pid == 'random_after_cycle':
                continue
            if pid == 'random_palette' and mode != 'custom_palette':
                continue
            if pid == 'random_transition_ms' and trans != 'smooth':
                continue
            self._param_row(box, definition, params)

    def _param_row(self, parent, definition, params):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        key, kind = definition['id'], definition['kind']
        value = params.get(key, definition['default'])
        row = K.frame(theme, parent, 'CARD_SUB')
        row.pack(fill='x', pady=(theme.px(8), 0))
        top = K.frame(theme, row, 'CARD_SUB')
        top.pack(fill='x')
        K.label(theme, top, definition['label'], 'body', 'TEXT', 'CARD_SUB').pack(side='left')
        if kind == 'bool':
            var = tk.BooleanVar(master=app, value=bool(value))
            self._param_vars[key] = var
            self._param_syncers[key] = lambda val, v=var: v.set(bool(val)) if bool(v.get()) != bool(val) else None
            K.Toggle(top, theme, var, command=lambda *_: app.set_effect_parameter(key, var.get()), surface='CARD_SUB').pack(side='right')
        elif kind == 'number':
            var = tk.IntVar(master=app, value=int(value))
            shown = tk.StringVar(master=app, value=str(int(value)))
            K.label(theme, top, '', 'body_b', 'ACCENT', 'CARD_SUB', textvariable=shown).pack(side='right')

            def sync_num(val, v=var, lbl=shown):
                nv = int(float(val))
                if int(v.get()) != nv:
                    v.set(nv)
                if lbl.get() != str(nv):
                    lbl.set(str(nv))

            self._param_vars[key] = var
            self._param_syncers[key] = sync_num

            def changed(v, k=key, label=shown):
                label.set(str(int(float(v))))
                app.set_effect_parameter(k, int(float(v)))

            K.Slider(row, theme, definition.get('min', 0), definition.get('max', 100), variable=var, command=changed, surface='CARD_SUB').pack(fill='x', pady=(theme.px(4), 0))
        elif kind == 'choice':
            choices = definition.get('choices', ())
            label_by_key = {k: lbl for k, lbl in choices}
            key_by_label = {lbl: k for k, lbl in choices}
            labels = [lbl for _k, lbl in choices]
            var = tk.StringVar(master=app, value=label_by_key.get(str(value), labels[0] if labels else ''))
            self._param_vars[key] = var
            self._param_syncers[key] = lambda val, v=var, m=label_by_key: v.set(m[str(val)]) if str(val) in m and v.get() != m[str(val)] else None
            Select(top, theme, labels, var, command=lambda lbl, k=key, m=key_by_label: app.set_effect_parameter(k, m.get(lbl, lbl)), surface='CARD_SUB', width=196).pack(side='right')
        elif kind == 'palette':
            var = tk.StringVar(master=app, value=str(value))
            strip = K.frame(theme, row, 'CARD_SUB')
            strip.pack(fill='x', pady=(theme.px(6), 0))

            def redraw_swatches(box=strip, v=var):
                for w in box.winfo_children():
                    w.destroy()
                cols = parse_palette_list(v.get())
                for hx in cols[:8]:
                    sw = tk.Canvas(box, width=theme.px(20), height=theme.px(20), bd=0, highlightthickness=0, cursor='hand2')
                    theme.bind(sw, bg='CARD_SUB')
                    sw.pack(side='left', padx=(0, theme.px(4)))

                    def paint_sw(c=sw, h=hx):
                        try:
                            K.swap_begin(c)
                            try:
                                K.draw_round(c, theme, theme.px(20), theme.px(20), theme.px(5), h, theme.p['BORDER_HI'], theme.p['CARD_SUB'])
                            finally:
                                K.swap_end(c)
                        except tk.TclError:
                            pass

                    sw.restyle = paint_sw
                    theme.register(sw)
                    paint_sw()
                    def rm(h=hx, cur_v=v):
                        cur = [c for c in parse_palette_list(cur_v.get()) if c != h]
                        if len(cur) < 2:
                            ui.notify('Keep at least 2 colours in the palette.', 'warn')
                            return
                        new_txt = ', '.join(cur)
                        cur_v.set(new_txt)
                        app.set_effect_parameter(key, new_txt)
                        redraw_swatches()
                    sw.bind('<Button-1>', lambda _e, fn=rm: fn(), add='+')
                    K.Tooltip(sw, f"{hx} (click to remove)", theme)
                def add_col():
                    ui.choose_color(cols[-1] if cols else '#815CFF', lambda h6: _add_hex('#' + h6), 'Add colour to cycle palette')
                def _add_hex(new_h):
                    cur = list(parse_palette_list(v.get()))
                    if new_h.upper() not in cur:
                        cur.append(new_h.upper())
                    new_txt = ', '.join(cur[:10])
                    v.set(new_txt)
                    app.set_effect_parameter(key, new_txt)
                    redraw_swatches()
                K.RButton(box, theme, '+ Add', add_col, kind='subtle', size='small', surface='CARD_SUB').pack(side='right')

            def sync_pal(val, v=var, redraw=redraw_swatches):
                txt = str(val)
                if parse_palette_list(v.get()) != parse_palette_list(txt):
                    v.set(txt)
                    redraw()

            self._param_vars[key] = var
            self._param_syncers[key] = sync_pal
            redraw_swatches()
        elif kind == 'color':
            var = tk.StringVar(master=app, value=str(value).upper())
            chip = tk.Canvas(top, width=theme.px(28), height=theme.px(26), bd=0, highlightthickness=0, cursor='hand2')
            theme.bind(chip, bg='CARD_SUB')

            def paint(c=chip, v=var):
                try:
                    K.swap_begin(c)
                    try:
                        K.draw_round(c, theme, theme.px(28), theme.px(26), theme.px(7), v.get() if self._valid(v.get()) else theme.p['FIELD'], theme.p['BORDER_HI'], theme.p['CARD_SUB'])
                    finally:
                        K.swap_end(c)
                except tk.TclError:
                    pass

            chip.restyle = paint
            theme.register(chip)
            paint()

            def sync_col(val, v=var, pfn=paint):
                hx = str(val).upper()
                if v.get().upper() != hx:
                    v.set(hx)
                    pfn()

            self._param_vars[key] = var
            self._param_syncers[key] = sync_col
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

    def on_theme(self):
        self._btn_sig = None
        if self.built:
            self._refresh_buttons()
