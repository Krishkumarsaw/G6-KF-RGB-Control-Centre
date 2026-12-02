"""Presets & Scheduler: colour presets (cards) and automatic schedules in one unified command page."""
import tkinter as tk
from datetime import datetime

import icons
import preset_model
import schedules
import ui_kit as K
from ui_dialogs import icon_badge
from ui_inputs import Pill, Select, clip_text
from ui_library_dialogs import open_preset_dialog, open_schedule_dialog
from ui_shell import Page

CARD_MIN = 228
CARD_H = 128
STATUS = {
    'active': ('Active', 'OK', 'OK_SOFT'),
    'upcoming': ('Upcoming', 'ACCENT', 'ACCENT_SOFT'),
    'disabled': ('Disabled', 'TEXT2', 'FIELD'),
    'conflict': ('Conflict', 'WARN', 'WARN_SOFT'),
}
ACTION_ICON = {'effect': 'spark', 'preset': 'palette', 'on': 'power', 'off': 'power'}
ALL_CATEGORIES = 'All categories'


class PresetCard(tk.Canvas):
    """One preset on a single canvas: colour preview banner, name, hex, category, favourite/edit/duplicate/delete."""
    ACTIONS = ('star', 'edit', 'copy', 'trash')
    LABELS = {'star': 'Favourite', 'edit': 'Edit', 'copy': 'Duplicate', 'trash': 'Delete'}

    def __init__(self, parent, ui, page, name):
        self.ui, self.page, self.name, self.theme = ui, page, name, ui.theme
        theme = self.theme
        self._cw, self._ch = theme.px(CARD_MIN), theme.px(CARD_H)
        super().__init__(parent, width=self._cw, height=self._ch, bd=0, highlightthickness=0, takefocus=1, cursor='hand2')
        theme.bind(self, bg='BG')
        theme.register(self)
        self._hover = self._focus = False
        self._hot = None
        self.bind('<Configure>', self._on_configure, add='+')
        self.bind('<Enter>', lambda e: self._set(hover=True), add='+')
        self.bind('<Leave>', lambda e: self._set(hover=False, hot=None), add='+')
        self.bind('<Motion>', self._motion, add='+')
        self.bind('<FocusIn>', lambda e: self._set(focus=True), add='+')
        self.bind('<FocusOut>', lambda e: self._set(focus=False), add='+')
        self.bind('<ButtonRelease-1>', self._click, add='+')
        self.bind('<Return>', lambda e: self.apply(), add='+')
        self.bind('<space>', lambda e: self.apply(), add='+')
        self.bind('<Key-e>', lambda e: self.edit(), add='+')
        self.bind('<Delete>', lambda e: self.remove_preset(), add='+')
        self._draw()

    # -- geometry
    def _zones(self):
        theme = self.theme
        size = theme.px(26)
        x = self._cw - theme.px(10)
        zones = {}
        for action in reversed(self.ACTIONS):
            zones[action] = (x - size, self._ch - theme.px(10) - size, x, self._ch - theme.px(10))
            x -= size + theme.px(3)
        return zones

    def _zone_at(self, x, y):
        for action, (x0, y0, x1, y1) in self._zones().items():
            if x0 <= x <= x1 and y0 <= y <= y1:
                return action
        return None

    def _on_configure(self, event):
        if (event.width, event.height) != (self._cw, self._ch) and event.width > 20:
            self._cw, self._ch = event.width, event.height
            self._draw()

    def _set(self, hover=None, focus=None, hot=False):
        if hover is not None:
            self._hover = hover
        if focus is not None:
            self._focus = focus
        if hot is not False:
            self._hot = hot
        self._draw()

    def _motion(self, event):
        hot = self._zone_at(event.x, event.y)
        if hot != self._hot:
            self._set(hot=hot)
        self.configure(cursor='hand2')

    def _click(self, event):
        if self.theme.was_drag_scrolled():
            return
        if not (0 <= event.x <= self._cw and 0 <= event.y <= self._ch):
            return
        action = self._zone_at(event.x, event.y)
        if action == 'star':
            self.ui.app.toggle_preset_favorite_named(self.name)
        elif action == 'edit':
            self.edit()
        elif action == 'copy':
            self.duplicate()
        elif action == 'trash':
            self.remove_preset()
        else:
            self.apply()

    # -- actions
    def apply(self):
        app = self.ui.app
        if app.apply_preset_named(self.name):
            self.ui.notify('Applied “%s”.' % self.name, 'ok', 1.8)

    def edit(self):
        open_preset_dialog(self.ui, name=self.name)

    def duplicate(self):
        try:
            copy = self.ui.app.duplicate_preset_named(self.name)
            self.ui.notify('Created “%s”.' % copy, 'ok')
        except ValueError as exc:
            self.ui.alert('Duplicate preset', str(exc))

    def remove_preset(self):
        app, name = self.ui.app, self.name
        self.ui.confirm('Delete preset', 'Delete “%s”? Schedules that use it will show it as deleted.' % name,
                        lambda: (app.delete_preset_named(name), self.ui.notify('Preset deleted.', 'ok')), yes_text='Delete', danger=True)

    def restyle(self):
        self._draw(force=True)

    # -- paint
    def _draw(self, force=False):
        theme, p, app = self.theme, self.theme.p, self.ui.app
        try:
            w, h = self._cw, self._ch
            value = str(app.presets.get(self.name, '000000')).lstrip('#').upper()
            active = self.page.active_name == self.name
            fav = self.name in app.preset_favorites
            sig = (w, h, value, active, fav, self._hover, self._focus, self._hot, theme.mode)
            if not force and sig == getattr(self, '_draw_sig', None):
                return
            self._draw_sig = sig
            K.swap_begin(self, clear_tags=('shape', 'swatch', 'ap', 'hot_star', 'hot_edit', 'hot_copy', 'hot_trash'))
            try:
                fill = p['CARD_HI'] if self._hover else p['CARD']
                outline = p['ACCENT'] if (active or self._focus) else (p['BORDER_HI'] if self._hover else p['BORDER'])
                K.draw_round(self, theme, w, h, theme.px(12), fill, outline, p['BG'])

                pad = theme.px(11)
                sw_h = theme.px(44)
                swatch_hex = '#' + value
                K.draw_round(self, theme, w - 2 * pad, sw_h, theme.px(9), swatch_hex, p['BORDER'], fill, tag='swatch')
                self.move('swatch', pad, pad)

                ink_on_swatch = self._contrast(value)
                if active:
                    bw, bh = theme.px(56), theme.px(18)
                    bx, by = w - pad - bw - theme.px(7), pad + theme.px(7)
                    dark_swatch = ink_on_swatch == '#FFFFFF'
                    badge_bg = '#F4F7FE' if dark_swatch else '#121622'
                    badge_fg = '#101521' if dark_swatch else '#FFFFFF'
                    K.draw_round(self, theme, bw, bh, bh // 2, badge_bg, p['BORDER'], swatch_hex, tag='ap')
                    self.move('ap', bx, by)
                    self.create_text(bx + bw / 2.0, by + bh / 2.0, text='APPLIED', fill=badge_fg, font=theme.font('caption'))

                name_txt = clip_text(theme, self.name, 'body_b', w - 2 * pad)
                self.create_text(pad + 2, pad + sw_h + theme.px(16), text=name_txt, anchor='w', fill=p['TEXT'], font=theme.font('body_b'))

                hint = self.LABELS.get(self._hot) if self._hot else '#' + value
                if self._hot == 'star' and fav:
                    hint = 'Remove favourite'
                hint_font = theme.font('caption' if self._hot else 'small')
                self.create_text(pad + 2, h - pad - theme.px(11), text=hint, anchor='w', fill=p['ACCENT'] if self._hot else p['TEXT3'], font=hint_font)

                for action, (x0, y0, x1, y1) in self._zones().items():
                    hot = self._hot == action
                    if hot:
                        K.draw_round(self, theme, x1 - x0, y1 - y0, theme.px(7), p['FIELD'], p['BORDER_HI'], fill, tag='hot_%s' % action)
                        self.move('hot_%s' % action, x0, y0)
                    name_icon = action
                    colour = p['TEXT2'] if not hot else (p['ERROR'] if action == 'trash' else p['TEXT'])
                    if action == 'star':
                        name_icon = 'star_fill' if fav else 'star'
                        colour = p['WARN'] if fav else colour
                    icons.draw(self, name_icon, (x0 + x1) / 2, (y0 + y1) / 2, theme.px(15), colour, surface=fill)
            finally:
                K.swap_end(self)
        except tk.TclError:
            pass

    @staticmethod
    def _contrast(hex6):
        r, g, b = (int(hex6[i:i + 2], 16) for i in (0, 2, 4))
        return '#101014' if (r * 299 + g * 587 + b * 114) / 1000 > 150 else '#FFFFFF'


class LibraryPage(Page):
    name = 'Presets'

    # ------------------------------------------------------------------ build
    def build(self, frame):
        ui, theme, app = self.ui, self.ui.theme, self.ui.app
        self.active_name = None
        self.cards = {}
        self.schedule_cards = {}
        self._sig = None
        self._schedule_sig = None
        self._layout_job = None
        self._tick_job = None
        self._cols = 0
        self.view = 'All'
        self.schedule_filter = 'All'
        self.tab = 'presets'
        self.query = tk.StringVar(master=app, value='')
        self.category = tk.StringVar(master=app, value=ALL_CATEGORIES)
        self.sort = tk.StringVar(master=app, value=preset_model.SORTS[0])
        body = self.scroll_area(frame)
        self._flow_body = body

        # Unified Page Command Header
        head_card = K.Card(body, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=14, accent='ACCENT')
        self.head_card = head_card
        head = K.frame(theme, head_card.body, 'CARD')
        head.pack(fill='x')
        self.tabs = K.Segmented(head, theme, [{'key': 'presets', 'label': 'Presets', 'icon': 'palette'}, {'key': 'scheduler', 'label': 'Scheduler', 'icon': 'calendar'}],
                                command=self.select_tab, selected='presets', surface='CARD', segment_width=136)
        self.tabs.pack(side='left')
        self.new_button = K.RButton(head, theme, 'New preset', self._new, kind='primary', icon='plus', surface='CARD', tooltip='Create a new preset or schedule')
        self.new_button.pack(side='right')
        self.quick_save_button = K.RButton(head, theme, 'Save current colour', self._save_current_color, kind='secondary', icon='zap', surface='CARD', tooltip='Snapshot the active keyboard colour into a preset')
        self.quick_save_button.pack(side='right', padx=(0, theme.px(8)))
        self._quick_save_shown = True
        self.subtitle = K.label(theme, head_card.body, '', 'small', 'TEXT2', 'CARD', anchor='w', justify='left')
        self.subtitle.pack(fill='x', pady=(theme.px(10), 0))
        K.autowrap(self.subtitle, theme.px(12), 200)

        self.empty_presets_card = None
        self._sched_items = []
        self._build_presets(body)
        self._build_scheduler(body)
        self._update_header()
        self.refresh_presets()
        self.refresh_schedule(force=True)
        self.area.set_layout(self._layout_library)

    # ------------------------------------------------------------------ tabs
    def select_tab(self, key):
        if key == self.tab:
            return
        self.tab = key
        self.tabs.select(key, animate=False)
        self._update_header()
        if key == 'scheduler':
            self.refresh_schedule(force=True)
            self._start_tick()
        else:
            self._stop_tick()
            self.refresh_presets()
        if hasattr(self, 'area'):
            self.area.relayout(force=True)
            self.area.scroll_top()

    def _update_header(self):
        if self.tab == 'presets':
            self.subtitle.configure(text='Save, browse, sort and one-click apply your favourite single-colour looks.')
            self.new_button.configure(text='New preset')
            if not self._quick_save_shown:
                self._quick_save_shown = True
                self.quick_save_button.pack(side='right', padx=(0, self.ui.theme.px(8)))
        else:
            self.subtitle.configure(text='Automate lighting changes by time and day. Schedules run while the app is open, including in the system tray.')
            self.new_button.configure(text='New schedule')
            if self._quick_save_shown:
                self._quick_save_shown = False
                self.quick_save_button.pack_forget()
        self.tabs.set_item('presets', count=len(self.ui.app.presets))
        self.tabs.set_item('scheduler', count=len(self.ui.app.schedules))

    def _new(self):
        if self.tab == 'presets':
            open_preset_dialog(self.ui)
        else:
            self.new_schedule()

    def _save_current_color(self):
        app = self.ui.app
        open_preset_dialog(self.ui, initial_hex='%02X%02X%02X' % tuple(app.rgb))

    def on_show(self):
        super().on_show()
        if self.tab == 'scheduler':
            self.refresh_schedule(force=True)
            self._start_tick()
        else:
            self.refresh_presets()

    def on_hide(self):
        self._stop_tick()

    def on_theme(self):
        # PresetCard, Schedule Cards, Pills, Toggles and Buttons restyle atomically via Theme.apply() without rebuilds
        pass

    def _start_tick(self):
        if self._tick_job is None:
            self._tick_job = self.ui.root.after(20000, self._tick)

    def _stop_tick(self):
        if self._tick_job is not None:
            try:
                self.ui.root.after_cancel(self._tick_job)
            except tk.TclError:
                pass
            self._tick_job = None

    def _tick(self):
        self._tick_job = None
        if self.built and self.tab == 'scheduler' and self.ui._current is self:
            self.refresh_schedule()
            self._start_tick()

    # ================================================================== presets
    def _build_presets(self, parent):
        theme, app = self.ui.theme, self.ui.app
        toolbar = K.Card(parent, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=10)
        self.toolbar = toolbar
        tools = K.frame(theme, toolbar.body, 'CARD_SUB')
        tools.pack(fill='x')
        self.search = K.Field(tools, theme, self.query, width=16, icon='search', hint='Search name or HEX…', surface='CARD_SUB', clearable=True)
        self.search.pack(side='left', fill='x', expand=True)
        self.query.trace_add('write', lambda *_: self._queue_presets())
        Select(tools, theme, [ALL_CATEGORIES] + list(preset_model.CATEGORIES), self.category, command=lambda *_: self.refresh_presets(reset_scroll=True), surface='CARD_SUB', width=172).pack(side='left', padx=(theme.px(8), 0))
        Select(tools, theme, list(preset_model.SORTS), self.sort, command=lambda *_: self.refresh_presets(reset_scroll=True), surface='CARD_SUB', width=152).pack(side='left', padx=(theme.px(8), 0))

        chips = K.frame(theme, toolbar.body, 'CARD_SUB')
        chips.pack(fill='x', pady=(theme.px(10), 0))
        self.view_chips = {}
        for key in preset_model.VIEWS:
            chip = K.RButton(chips, theme, key, (lambda k=key: self._set_view(k)), kind='chip', size='small', surface='CARD_SUB', selected=(key == 'All'))
            chip.pack(side='left', padx=(0, theme.px(6)))
            self.view_chips[key] = chip
        self.count_label = K.label(theme, chips, '', 'caption', 'TEXT3', 'CARD_SUB')
        self.count_label.pack(side='right')
        self._preset_job = None

    def _queue_presets(self):
        if self._preset_job:
            try:
                self.ui.root.after_cancel(self._preset_job)
            except tk.TclError:
                pass
        self._preset_job = self.ui.root.after(120, lambda: self.refresh_presets(reset_scroll=True))

    def _set_view(self, key):
        self.view = key
        for name, chip in self.view_chips.items():
            chip.configure(selected=(name == key))
        self.refresh_presets(reset_scroll=True)

    def _current_active(self):
        app = self.ui.app
        if not app.light_on or app.active_effect_id:
            return None
        current = '%02X%02X%02X' % tuple(app.rgb)
        matches = [n for n, v in app.presets.items() if str(v).lstrip('#').upper() == current]
        for name in app.preset_recent:
            if name in matches:
                return name
        return matches[0] if matches else None

    def visible_presets(self):
        app = self.ui.app
        return preset_model.filter_and_sort(app.presets, app.preset_favorites, app.preset_recent, self.query.get(), self.view, self.category.get(), self.sort.get())

    def refresh_presets(self, force=False, reset_scroll=False):
        if not self.built:
            return
        self._preset_job = None
        app = self.ui.app
        names = self.visible_presets()
        self.active_name = self._current_active()
        sig = (tuple(names), tuple(app.presets.items()), tuple(sorted(app.preset_favorites)), self.ui.theme.mode, self.active_name, bool(app.light_on))
        self._update_header()
        total = len(app.presets)
        cnt_text = '%d of %d presets' % (len(names), total) if total else '0 presets'
        if self.count_label.cget('text') != cnt_text:
            self.count_label.configure(text=cnt_text)
        if sig == self._sig and not force:
            if reset_scroll and hasattr(self, 'area'):
                self.area.scroll_top()
            return
        self._sig = sig
        if names and tuple(names) == tuple(self.cards.keys()) and self.empty_presets_card is None:
            for card in self.cards.values():
                card._draw(force=force)
            if reset_scroll and hasattr(self, 'area'):
                self.area.scroll_top()
            return
        for card in self.cards.values():
            card.destroy()
        self.cards = {}
        if self.empty_presets_card is not None:
            self.empty_presets_card.destroy()
            self.empty_presets_card = None
        if not names:
            self._presets_empty(total)
            if hasattr(self, 'area'):
                self.area.relayout()
                if reset_scroll:
                    self.area.scroll_top()
            return
        for name in names:
            self.cards[name] = PresetCard(self._flow_body, self.ui, self, name)
        self._cols = 0
        if hasattr(self, 'area'):
            self.area.relayout()
            if reset_scroll:
                self.area.scroll_top()

    def _presets_empty(self, total):
        theme = self.ui.theme
        card = K.Card(self._flow_body, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=24)
        self.empty_presets_card = card
        if total == 0:
            title, hint, label, command = 'No presets saved yet', 'Save your favourite colours to switch looks in one click or use them in schedules.', 'Create your first preset', lambda: open_preset_dialog(self.ui)
        else:
            title, hint, label, command = 'No presets match these filters', 'Try clearing your search query, category filter, or view tab.', 'Clear filters', self.clear_filters
        icon_badge(theme, card.body, 'palette', 'ACCENT', 'ACCENT_SOFT', 'CARD', size=42).pack(pady=(0, theme.px(10)))
        K.label(theme, card.body, title, 'h3', 'TEXT', 'CARD').pack()
        K.label(theme, card.body, hint, 'small', 'TEXT2', 'CARD').pack(pady=(theme.px(4), theme.px(14)))
        K.RButton(card.body, theme, label, command, kind='primary' if total == 0 else 'secondary', surface='CARD', icon='plus' if total == 0 else 'refresh').pack()

    def clear_filters(self):
        self.query.set('')
        self.category.set(ALL_CATEGORIES)
        self.sort.set(preset_model.SORTS[0])
        self._set_view('All')

    def _layout_library(self, cw, padx, pady):
        theme = self.ui.theme
        items = []
        y = pady
        self.head_card.place(x=padx, y=y, width=cw, height='')
        self.head_card.update_idletasks()
        self.head_card.update_idletasks()
        hh = int(self.head_card.winfo_reqheight())
        items.append((self.head_card, padx, y, cw, hh))
        y += hh + theme.px(14)

        preset_widgets = [self.toolbar] + list(self.cards.values())
        if self.empty_presets_card is not None:
            preset_widgets.append(self.empty_presets_card)
        sched_widgets = [self.summary_card] + list(self.filter_chips.values()) + list(self._sched_items)

        if self.tab == 'presets':
            for w in sched_widgets:
                w.place_forget()
            self.toolbar.place(x=padx, y=y, width=cw, height='')
            self.toolbar.update_idletasks()
            self.toolbar.update_idletasks()
            th = int(self.toolbar.winfo_reqheight())
            items.append((self.toolbar, padx, y, cw, th))
            y += th + theme.px(14)
            if self.cards:
                gap = theme.px(12)
                cols = max(1, (cw + gap) // (theme.px(CARD_MIN) + gap))
                card_w = (cw - gap * (cols - 1)) // cols
                card_h = theme.px(CARD_H)
                self._cols = cols
                for idx, card in enumerate(self.cards.values()):
                    col, row = idx % cols, idx // cols
                    if card._cw != card_w or card._ch != card_h:
                        card.configure(width=card_w, height=card_h)
                    cx = padx + col * (card_w + gap)
                    cy = y + row * (card_h + gap)
                    items.append((card, cx, cy, card_w, card_h))
                rows = (len(self.cards) + cols - 1) // cols
                y += rows * (card_h + gap) - gap
            elif self.empty_presets_card is not None:
                self.empty_presets_card.place(x=padx, y=y, width=cw)
                self.empty_presets_card.update_idletasks()
                eh = int(self.empty_presets_card.winfo_reqheight())
                items.append((self.empty_presets_card, padx, y, cw, eh))
                y += eh
        else:
            for w in preset_widgets:
                w.place_forget()
            self.summary_card.place(x=padx, y=y, width=cw, height='')
            self.summary_card.update_idletasks()
            self.summary_card.update_idletasks()
            sh = int(self.summary_card.winfo_reqheight())
            items.append((self.summary_card, padx, y, cw, sh))
            y += sh + theme.px(12)

            cx = padx
            row_h = theme.px(28)
            for chip in self.filter_chips.values():
                chip_w = max(theme.px(56), int(chip.winfo_reqwidth()))
                chip_h = max(row_h, int(chip.winfo_reqheight()))
                if cx > padx and cx + chip_w > padx + cw:
                    cx = padx
                    y += chip_h + theme.px(6)
                items.append((chip, cx, y, chip_w, chip_h))
                cx += chip_w + theme.px(6)
            y += row_h + theme.px(10)

            for card in self._sched_items:
                card.place(x=padx, y=y, width=cw, height='')
                card.update_idletasks()
                card.update_idletasks()
                ch = int(card.winfo_reqheight())
                items.append((card, padx, y, cw, ch))
                y += ch + theme.px(10)
            if self._sched_items:
                y -= theme.px(10)

        return y + pady, items

    def on_color(self):
        if not self.built or self.tab != 'presets':
            return
        active = self._current_active()
        if active != self.active_name:
            self.refresh_presets()

    # ================================================================== scheduler
    def _build_scheduler(self, parent):
        theme = self.ui.theme
        summary = K.Card(parent, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=14)
        self.summary_card = summary
        top = K.frame(theme, summary.body, 'CARD')
        top.pack(fill='x')
        self.today_label = K.label(theme, top, '', 'body_b', 'TEXT', 'CARD')
        self.today_label.pack(side='left')
        self.conflict_pill = Pill(top, theme, '0 conflicts', 'OK', 'OK_SOFT', 'CARD', dot=True)
        self.conflict_pill.pack(side='right')
        self.next_label = K.label(theme, summary.body, '', 'small', 'TEXT2', 'CARD', anchor='w', justify='left')
        self.next_label.pack(fill='x', pady=(theme.px(6), 0))
        K.autowrap(self.next_label, theme.px(12), 200)

        self.filter_chips = {}
        for key in ('All', 'Active', 'Upcoming', 'Disabled', 'Conflicts'):
            chip = K.RButton(parent, theme, key, (lambda k=key: self._set_schedule_filter(k)), kind='chip', size='small', surface='BG', selected=(key == 'All'))
            self.filter_chips[key] = chip

    def _set_schedule_filter(self, key):
        self.schedule_filter = key
        for name, chip in self.filter_chips.items():
            chip.configure(selected=(name == key))
        self.refresh_schedule(force=True)

    def new_schedule(self, prefill=None):
        open_schedule_dialog(self.ui, prefill=prefill, on_saved=lambda _id: self._after_schedule_change())

    def edit_schedule(self, schedule_id):
        item = next((s for s in self.ui.app.schedules if s['id'] == schedule_id), None)
        if item is not None:
            open_schedule_dialog(self.ui, schedule=item, on_saved=lambda _id: self._after_schedule_change())

    def _after_schedule_change(self):
        self.refresh_schedule(force=True)
        self._update_header()

    def _visible_schedules(self, now):
        app = self.ui.app
        conflicts = schedules.conflict_partners(app.schedules)
        active = schedules.active_id(app.schedules, app._schedule_fired)
        wanted = {'All': None, 'Active': 'active', 'Upcoming': 'upcoming', 'Disabled': 'disabled', 'Conflicts': 'conflict'}[self.schedule_filter]

        def key(item):
            moment = schedules.next_run(item, now) if item['enabled'] else None
            return (moment is None, moment or now, item['name'].casefold())

        items = [s for s in app.schedules if wanted is None or schedules.status(s, now, active, conflicts) == wanted]
        return sorted(items, key=key), conflicts, active

    def refresh_schedule(self, force=False):
        if not self.built:
            return
        app = self.ui.app
        sig = (tuple((s['id'], s['name'], s['time'], tuple(s['days']), s['action'], s['target'], s['enabled'], s.get('date', '')) for s in app.schedules),
               self.schedule_filter, self.ui.theme.mode, tuple(app.presets))
        if force or sig != self._schedule_sig:
            self._schedule_sig = sig
            self._render_schedules()
        self._update_dynamic()

    def _render_schedules(self):
        theme, app = self.ui.theme, self.ui.app
        for card in self._sched_items:
            card.destroy()
        self._sched_items = []
        self.schedule_cards = {}
        now = datetime.now()
        items, _conflicts, _active = self._visible_schedules(now)
        if not items:
            card = K.Card(self._flow_body, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=24)
            self._sched_items.append(card)
            icon_badge(theme, card.body, 'calendar', 'ACCENT', 'ACCENT_SOFT', 'CARD', size=42).pack(pady=(0, theme.px(10)))
            if app.schedules:
                K.label(theme, card.body, 'No schedules in this view', 'h3', 'TEXT', 'CARD').pack()
                K.label(theme, card.body, 'Try switching back to All to inspect every configured schedule.', 'small', 'TEXT2', 'CARD').pack(pady=(theme.px(4), theme.px(12)))
                K.RButton(card.body, theme, 'Show all schedules', lambda: self._set_schedule_filter('All'), kind='secondary', surface='CARD').pack()
            else:
                K.label(theme, card.body, 'Nothing scheduled yet', 'h3', 'TEXT', 'CARD').pack()
                K.label(theme, card.body, 'Turn lighting off at night, start an effect in the morning, or apply a preset at a set time.', 'small', 'TEXT2', 'CARD').pack(pady=(theme.px(4), theme.px(14)))
                K.RButton(card.body, theme, 'Create your first schedule', self.new_schedule, kind='primary', icon='plus', surface='CARD').pack()
        for item in items:
            self._make_schedule_card(item)
        if hasattr(self, 'area'):
            self.area.relayout()

    def _make_schedule_card(self, item):
        theme, app = self.ui.theme, self.ui.app
        sid = item['id']
        card = K.Card(self._flow_body, theme, surface='BG', pad=14, hoverable=True)
        self._sched_items.append(card)
        row = K.frame(theme, card.body, 'CARD')
        row.pack(fill='x')

        # Left digital clock block
        time_box = K.Card(row, theme, surface='CARD', fill='CARD_SUB', border='BORDER', radius=10, pad=10)
        time_box.pack(side='left', anchor='n')
        K.label(theme, time_box.body, item['time'], 'h1', 'TEXT', 'CARD_SUB', anchor='w').pack(anchor='w')
        rec = ('Once · ' + item['date']) if item.get('date') else schedules.describe_days(item['days'])
        K.label(theme, time_box.body, rec, 'caption', 'ACCENT', 'CARD_SUB', anchor='w').pack(anchor='w', pady=(theme.px(2), 0))

        # Right status & enable toggle
        right = K.frame(theme, row, 'CARD')
        right.pack(side='right', anchor='n')
        badge = Pill(right, theme, 'Upcoming', 'ACCENT', 'ACCENT_SOFT', 'CARD', dot=True)
        badge.pack(anchor='e')
        toggle_var = tk.BooleanVar(master=app, value=bool(item['enabled']))
        toggle = K.Toggle(right, theme, toggle_var, command=lambda *_: self._toggle(sid), surface='CARD')
        toggle.pack(anchor='e', pady=(theme.px(10), 0))

        # Middle identity, action & timing
        middle = K.frame(theme, row, 'CARD')
        middle.pack(side='left', fill='x', expand=True, padx=(theme.px(16), theme.px(10)), anchor='n')
        K.label(theme, middle, item['name'], 'body_b', 'TEXT', 'CARD', anchor='w').pack(fill='x')

        act_row = K.frame(theme, middle, 'CARD')
        act_row.pack(fill='x', pady=(theme.px(4), 0))
        act_icon = ACTION_ICON.get(item['action'], 'zap')
        K.icon_canvas(theme, act_row, act_icon, 14, 'ACCENT', 'CARD').pack(side='left', padx=(0, theme.px(6)))
        target = app.schedule_target_label(item)
        action = schedules.ACTIONS[item['action']] + ((': ' + target) if item['action'] in schedules.NEEDS_TARGET else '')
        K.label(theme, act_row, action, 'small', 'TEXT2', 'CARD', anchor='w', justify='left').pack(side='left', fill='x', expand=True)

        next_label = K.label(theme, middle, '', 'small', 'TEXT3', 'CARD', anchor='w', justify='left')
        next_label.pack(fill='x', pady=(theme.px(4), 0))
        K.autowrap(next_label, 0, 140)

        K.separator(theme, card.body, 'BORDER').pack(fill='x', pady=(theme.px(12), theme.px(10)))
        buttons = K.frame(theme, card.body, 'CARD')
        buttons.pack(fill='x')
        for icon, text, command, kind in (('play', 'Run now', lambda: self._run(sid), 'subtle'), ('edit', 'Edit', lambda: self.edit_schedule(sid), 'secondary'),
                                          ('copy', 'Duplicate', lambda: self._duplicate(sid), 'secondary')):
            K.RButton(buttons, theme, text, command, kind=kind, icon=icon, size='small', surface='CARD').pack(side='left', padx=(0, theme.px(6)))
        K.RButton(buttons, theme, 'Delete', lambda: self._delete(sid), kind='danger', icon='trash', size='small', surface='CARD').pack(side='right')
        self.schedule_cards[sid] = {'card': card, 'badge': badge, 'toggle': toggle, 'toggle_var': toggle_var, 'next': next_label}

    def _update_dynamic(self):
        app = self.ui.app
        now = datetime.now()
        counts, soonest = schedules.summary(app.schedules, now, app._schedule_fired)
        conflicts = schedules.conflict_partners(app.schedules)
        active = schedules.active_id(app.schedules, app._schedule_fired)
        total = len(app.schedules)
        for name, number in (('All', total), ('Active', counts['active']), ('Upcoming', counts['upcoming']), ('Disabled', counts['disabled']), ('Conflicts', counts['conflict'])):
            self.filter_chips[name].configure(text='%s  %d' % (name, number))
        today = [s for s in app.schedules if s['enabled'] and now.weekday() in s['days'] and (not s.get('date') or s['date'] == now.strftime('%Y-%m-%d'))]
        self.today_label.configure(text='%s  ·  %d scheduled today' % (now.strftime('%A %d %B'), len(today)))
        if counts['conflict']:
            self.conflict_pill.configure(text='%d conflict%s' % (counts['conflict'], '' if counts['conflict'] == 1 else 's'), fg='WARN', bg='WARN_SOFT')
        else:
            self.conflict_pill.configure(text='No conflicts', fg='OK', bg='OK_SOFT')
        if soonest:
            item, moment = soonest
            self.next_label.configure(text='Next run: %s  ·  %s' % (item['name'], schedules.describe_next(moment, now)))
        else:
            self.next_label.configure(text='No upcoming runs.' if total else 'No schedules yet.')
        if counts['conflict']:
            self.next_label.configure(text=self.next_label.cget('text') + '\nWarning: multiple enabled schedules share the same time and day.')
        for sid, record in self.schedule_cards.items():
            item = next((s for s in app.schedules if s['id'] == sid), None)
            if item is None:
                continue
            state = schedules.status(item, now, active, conflicts)
            label, fg, bg = STATUS[state]
            if state == 'disabled' and schedules.is_expired(item, now):
                label = 'Expired'
            try:
                record['badge'].configure(text=label, fg=fg, bg=bg)
                if record['toggle_var'].get() != bool(item['enabled']):
                    record['toggle_var'].set(bool(item['enabled']))
                nxt = record['next']
                if state == 'conflict':
                    self.ui.theme.bind(nxt, fg='WARN')
                    nxt.configure(text='Runs at the same time as: ' + ', '.join(conflicts.get(sid, [])))
                    continue
                if not item['enabled']:
                    text = 'Paused. Turn the toggle on to resume.'
                elif schedules.is_expired(item, now):
                    text = 'This one-time schedule has already passed.'
                else:
                    moment = schedules.next_run(item, now)
                    if state == 'active' and sid in app._schedule_fired:
                        prefix = 'Active since %s  ·  next ' % app._schedule_fired[sid][-5:]
                    else:
                        prefix = 'Next: '
                    text = prefix + schedules.describe_next(moment, now) if moment else 'No upcoming run.'
                self.ui.theme.bind(nxt, fg='TEXT3')
                nxt.configure(text=text)
            except tk.TclError:
                continue
        if self.tab == 'scheduler' and hasattr(self, 'area'):
            self.area.relayout()

    # -- schedule actions
    def _toggle(self, sid):
        self.ui.app.toggle_schedule(sid)
        self.refresh_schedule(force=True)

    def _run(self, sid):
        app = self.ui.app
        app.run_schedule_now(sid)
        self.ui.notify('Schedule ran.', 'ok', 1.8)
        self.refresh_schedule()

    def _duplicate(self, sid):
        try:
            self.ui.app.duplicate_schedule(sid)
        except ValueError as exc:
            self.ui.alert('Duplicate schedule', str(exc))
            return
        self.refresh_schedule(force=True)
        self._update_header()

    def _delete(self, sid):
        app = self.ui.app
        item = next((s for s in app.schedules if s['id'] == sid), None)
        if item is None:
            return

        def go():
            app.delete_schedule(sid)
            self.refresh_schedule(force=True)
            self._update_header()
            self.ui.notify('Schedule deleted.', 'ok')

        self.ui.confirm('Delete schedule', 'Delete “%s”?' % item['name'], go, yes_text='Delete', danger=True)


