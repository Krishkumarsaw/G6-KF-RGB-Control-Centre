"""Preset and schedule editor dialogs (non-blocking; they call back after a successful save)."""
import tkinter as tk
from datetime import datetime, timedelta

import preset_model
import schedules
import ui_kit as K
from ui_inputs import ColorEditor, NumberField, Select


def _section_card(theme, parent, title):
    card = K.Card(parent, theme, surface='BG', fill='CARD', border='BORDER', radius=10, pad=12)
    card.pack(fill='x', pady=(0, theme.px(10)))
    K.label(theme, card.body, title, 'caption', 'TEXT3', 'CARD', anchor='w').pack(fill='x', pady=(0, theme.px(6)))
    return card.body


def open_preset_dialog(ui, name=None, initial_hex=None, apply_default=False, on_saved=None):
    app, theme = ui.app, ui.theme
    editing = name is not None
    if editing and name not in app.presets:
        ui.notify('That preset no longer exists.', 'warn')
        return None
    start = app.presets[name] if editing else (initial_hex or '%02X%02X%02X' % tuple(app.rgb))
    dialog = K.Dialog(ui, 'Edit preset' if editing else 'New preset', width=500,
                      subtitle='Store a single-zone colour preset at your preferred HEX value.')
    body = dialog.body
    name_var, error_var = tk.StringVar(master=app, value=name or ''), tk.StringVar(master=app, value='')
    apply_var = tk.BooleanVar(master=app, value=apply_default)

    sec1 = _section_card(theme, body, 'PRESET NAME')
    name_field = K.Field(sec1, theme, name_var, width=26, hint='e.g. Midnight Blue', surface='CARD', clearable=True)
    name_field.pack(fill='x')

    sec2 = _section_card(theme, body, 'COLOUR SELECTION')
    editor = ColorEditor(sec2, theme, preset_model.normalize_hex(start), surface='CARD', wheel_size=148)
    editor.pack(fill='x')
    K.RButton(sec2, theme, 'Sample current keyboard colour', lambda: editor.set_hex('%02X%02X%02X' % tuple(app.rgb)), kind='subtle', size='small', icon='keyboard', surface='CARD').pack(anchor='w', pady=(theme.px(10), 0))

    sec3 = K.Card(body, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
    sec3.pack(fill='x', pady=(0, theme.px(6)))
    row = K.frame(theme, sec3.body, 'CARD_SUB')
    row.pack(fill='x')
    K.label(theme, row, 'Apply to keyboard immediately after saving', 'body', 'TEXT', 'CARD_SUB').pack(side='left')
    K.Toggle(row, theme, apply_var, surface='CARD_SUB').pack(side='right')

    error = K.label(theme, body, '', 'small_b', 'ERROR', 'BG', anchor='w', justify='left', textvariable=error_var)
    error.pack(fill='x', pady=(theme.px(4), 0))
    K.autowrap(error, 0, 200)

    def save():
        try:
            editor._from_hex()
            clean_name = preset_model.validate_name(name_var.get(), app.presets, ignore=name)
            clean_hex = preset_model.normalize_hex(editor.get_hex())
            saved = app.edit_preset(name, clean_name, clean_hex) if editing else app.create_preset(clean_name, clean_hex)
        except (ValueError, OSError) as exc:
            error_var.set(str(exc))
            return
        dialog.close(saved)
        if apply_var.get():
            app.apply_preset_named(saved)
        ui.notify('Preset saved.' if editing else 'Preset created.', 'ok')
        if on_saved:
            on_saved(saved)

    dialog.add_button('Save preset', save, 'primary', icon='check')
    dialog.add_button('Cancel', lambda: dialog.close(None), 'secondary')
    dialog.show(focus=name_field.entry)
    dialog.save = save
    dialog.name_var, dialog.editor, dialog.error_var, dialog.apply_var = name_var, editor, error_var, apply_var
    return dialog


def open_schedule_dialog(ui, schedule=None, prefill=None, on_saved=None):
    app, theme = ui.app, ui.theme
    editing = schedule is not None
    seed = dict(schedule or prefill or {})
    dialog = K.Dialog(ui, 'Edit schedule' if editing else 'New schedule', width=540,
                      subtitle='Schedules execute automatically while the Control Centre or tray icon is running.')
    body = dialog.body
    hh, mm = (seed.get('time') or '22:00').split(':')
    name_var = tk.StringVar(master=app, value=seed.get('name', ''))
    hour_var, minute_var = tk.IntVar(master=app, value=int(hh)), tk.IntVar(master=app, value=int(mm))
    days = [index in seed.get('days', list(range(7))) for index in range(7)]
    date_var = tk.StringVar(master=app, value=seed.get('date') or datetime.now().strftime('%Y-%m-%d'))
    state = {'repeat': 'once' if seed.get('date') else 'weekly', 'action': seed.get('action', 'effect')}
    target_var = tk.StringVar(master=app, value='')
    summary_var, error_var = tk.StringVar(master=app, value=''), tk.StringVar(master=app, value='')
    effect_names = [effect['name'] for effect in app.EFFECTS]
    id_by_name = {effect['name']: effect['id'] for effect in app.EFFECTS}

    def current_target():
        return id_by_name.get(target_var.get(), '') if state['action'] == 'effect' else target_var.get()

    def collect():
        time_text = '%02d:%02d' % (int(hour_var.get()), int(minute_var.get()))
        chosen = [i for i, on in enumerate(days) if on]
        date_text = date_var.get().strip() if state['repeat'] == 'once' else None
        return (name_var.get(), time_text, chosen, state['action'], current_target(), seed.get('enabled', True), schedule['id'] if editing else None, date_text)

    summary = None

    def refresh_summary(*_):
        if summary is None:
            return
        try:
            parts = collect()
            built = schedules.build(*parts[:7], date=parts[7])
        except (ValueError, tk.TclError) as exc:
            summary_var.set(str(exc) if str(exc) and not isinstance(exc, tk.TclError) else 'Enter the time as numbers, for example 22 : 30.')
            summary.configure(fg=theme.p['TEXT3'])
            return
        others = [s for s in app.schedules if not editing or s['id'] != schedule['id']]
        built['id'] = built['id'] or '_new'
        now = datetime.now()
        moment = schedules.next_run(built, now)
        text = schedules.describe(built, target_var.get() or None) + '\n' + ('Next run: ' + schedules.describe_next(moment, now) if moment else 'This date and time has already passed.')
        partners = schedules.conflict_partners(others + [built]).get(built['id'])
        if partners:
            text += '\nHeads up: runs at the same time as ' + ', '.join(partners) + '.'
        summary_var.set(text)
        summary.configure(fg=theme.p['WARN'] if partners else theme.p['TEXT2'])

    # --- Identity & Time
    sec1 = _section_card(theme, body, 'IDENTITY & TIME (24-HOUR)')
    name_field = K.Field(sec1, theme, name_var, width=26, hint='e.g. Night Wind-Down', surface='CARD', clearable=True)
    name_field.pack(fill='x')
    name_var.trace_add('write', refresh_summary)

    time_row = K.frame(theme, sec1, 'CARD')
    time_row.pack(fill='x', pady=(theme.px(10), 0))
    K.label(theme, time_row, 'Trigger time', 'body', 'TEXT2', 'CARD').pack(side='left')
    clock_box = K.frame(theme, time_row, 'CARD')
    clock_box.pack(side='right')
    NumberField(clock_box, theme, hour_var, 0, 23, width=3, wrap=True, fmt='%02d', surface='CARD').pack(side='left')
    K.label(theme, clock_box, ':', 'h3', 'TEXT2', 'CARD').pack(side='left', padx=theme.px(6))
    NumberField(clock_box, theme, minute_var, 0, 59, width=3, wrap=True, fmt='%02d', surface='CARD').pack(side='left')
    hour_var.trace_add('write', refresh_summary)
    minute_var.trace_add('write', refresh_summary)

    # --- Recurrence
    sec2 = _section_card(theme, body, 'RECURRENCE')
    repeat_seg = K.Segmented(sec2, theme, [{'key': 'weekly', 'label': 'Weekly'}, {'key': 'once', 'label': 'One-time'}], command=lambda k: set_repeat(k), selected=state['repeat'], surface='CARD', segment_width=104)
    repeat_seg.pack(anchor='w')
    area = K.frame(theme, sec2, 'CARD')
    area.pack(fill='x', pady=(theme.px(10), 0))
    days_frame, date_frame = K.frame(theme, area, 'CARD'), K.frame(theme, area, 'CARD')
    day_row = K.frame(theme, days_frame, 'CARD')
    day_row.pack(anchor='w')
    day_chips = []

    def toggle_day(index):
        days[index] = not days[index]
        day_chips[index].configure(selected=days[index])
        refresh_summary()

    for index, label in enumerate(schedules.DAY_NAMES):
        chip = K.RButton(day_row, theme, label, (lambda i=index: toggle_day(i)), kind='chip', size='small', surface='CARD', selected=days[index])
        chip.pack(side='left', padx=(0, theme.px(4)))
        day_chips.append(chip)
    quick = K.frame(theme, days_frame, 'CARD')
    quick.pack(anchor='w', pady=(theme.px(8), 0))

    def set_days(chosen):
        for index in range(7):
            days[index] = index in chosen
            day_chips[index].configure(selected=days[index])
        refresh_summary()

    for label, chosen in (('Every day', range(7)), ('Weekdays', range(5)), ('Weekends', (5, 6))):
        K.RButton(quick, theme, label, (lambda c=tuple(chosen): set_days(c)), kind='subtle', size='small', surface='CARD').pack(side='left', padx=(0, theme.px(5)))

    date_row = K.frame(theme, date_frame, 'CARD')
    date_row.pack(anchor='w')
    K.Field(date_row, theme, date_var, width=12, mono=True, surface='CARD', icon='calendar').pack(side='left')
    for label, offset in (('Today', 0), ('Tomorrow', 1)):
        K.RButton(date_row, theme, label, (lambda o=offset: date_var.set((datetime.now() + timedelta(days=o)).strftime('%Y-%m-%d'))), kind='subtle', size='small', surface='CARD').pack(side='left', padx=(theme.px(6), 0))
    K.label(theme, date_frame, 'Format YYYY-MM-DD. Automatically turns off after running once.', 'caption', 'TEXT3', 'CARD', anchor='w').pack(fill='x', pady=(theme.px(6), 0))
    date_var.trace_add('write', refresh_summary)

    def set_repeat(key):
        state['repeat'] = key
        days_frame.pack_forget()
        date_frame.pack_forget()
        (date_frame if key == 'once' else days_frame).pack(anchor='w', fill='x')
        refresh_summary()

    # --- Action & Target
    sec3 = _section_card(theme, body, 'LIGHTING ACTION')
    action_grid = K.frame(theme, sec3, 'CARD')
    action_grid.pack(anchor='w')
    action_chips = {}
    target_box = K.frame(theme, sec3, 'CARD')
    target_title = K.label(theme, target_box, '', 'caption', 'TEXT3', 'CARD', anchor='w')
    target_title.pack(fill='x', pady=(theme.px(10), theme.px(4)))
    target_select = Select(target_box, theme, [], target_var, command=lambda *_: refresh_summary(), surface='CARD', width=320, placeholder='Choose…')
    target_select.pack(anchor='w')

    def set_action(key):
        state['action'] = key
        for name_key, chip in action_chips.items():
            chip.configure(selected=(name_key == key))
        values = effect_names if key == 'effect' else (list(app.presets) if key == 'preset' else [])
        target_box.pack_forget()
        if values:
            target_title.configure(text='EFFECT' if key == 'effect' else 'COLOUR PRESET')
            target_select.configure(values=values)
            target_box.pack(fill='x')
            if target_var.get() not in values:
                target_var.set(values[0])
        else:
            target_var.set('')
        refresh_summary()

    for index, (key, label) in enumerate(schedules.ACTIONS.items()):
        chip = K.RButton(action_grid, theme, label, (lambda k=key: set_action(k)), kind='chip', size='small', surface='CARD', selected=(key == state['action']))
        chip.grid(row=index // 2, column=index % 2, sticky='w', padx=(0, theme.px(6)), pady=(0, theme.px(6)))
        action_chips[key] = chip

    # --- Live summary preview box
    summary_card = K.Card(body, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
    summary_card.pack(fill='x', pady=(0, theme.px(4)))
    K.label(theme, summary_card.body, 'SCHEDULE PREVIEW', 'caption', 'TEXT3', 'CARD_SUB', anchor='w').pack(fill='x', pady=(0, theme.px(4)))
    summary = K.label(theme, summary_card.body, '', 'small', 'TEXT2', 'CARD_SUB', anchor='w', justify='left', textvariable=summary_var)
    summary.pack(fill='x')
    K.autowrap(summary, theme.px(16), 200)

    error = K.label(theme, body, '', 'small_b', 'ERROR', 'BG', anchor='w', justify='left', textvariable=error_var)
    error.pack(fill='x', pady=(theme.px(4), 0))
    K.autowrap(error, 0, 200)

    if seed.get('target'):
        if state['action'] == 'effect':
            effect = app.effect_by_id.get(seed['target'])
            target_var.set(effect['name'] if effect else '')
        else:
            target_var.set(seed['target'] if seed['target'] in app.presets else '')
    set_repeat(state['repeat'])
    set_action(state['action'])

    def save():
        try:
            parts = collect()
            new_id = app.save_schedule(*parts[:7], date=parts[7])
        except (ValueError, tk.TclError) as exc:
            error_var.set(str(exc) if not isinstance(exc, tk.TclError) else 'Enter the time as numbers, for example 22 : 30.')
            return
        dialog.close(new_id)
        ui.notify('Schedule saved.', 'ok')
        if on_saved:
            on_saved(new_id)

    dialog.add_button('Save schedule', save, 'primary', icon='check')
    dialog.add_button('Cancel', lambda: dialog.close(None), 'secondary')
    dialog.show(focus=name_field.entry)
    dialog.save = save
    dialog.name_var, dialog.error_var, dialog.target_var, dialog.state, dialog.days = name_var, error_var, target_var, state, days
    dialog.hour_var, dialog.minute_var, dialog.date_var = hour_var, minute_var, date_var
    dialog.set_action, dialog.set_repeat, dialog.set_days = set_action, set_repeat, set_days
    return dialog
