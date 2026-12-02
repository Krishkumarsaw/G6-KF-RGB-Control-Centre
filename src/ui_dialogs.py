"""Themed, non-blocking dialogs and toasts shared by every page (mixed into ModernUI).

alert / confirm / choose_color never block the Tk loop: they take callbacks, which also keeps them testable.
"""
import tkinter as tk

import ui_kit as K
from ui_inputs import ColorEditor

KIND_STYLE = {
    'error': ('x', 'ERROR', 'ERROR_SOFT'),
    'warn': ('warn', 'WARN', 'WARN_SOFT'),
    'info': ('info', 'ACCENT', 'ACCENT_SOFT'),
    'ok': ('check', 'OK', 'OK_SOFT'),
}


def icon_badge(theme, parent, icon, fg, bg, surface, size=38):
    """Round tinted badge holding one icon."""
    side = theme.px(size)
    canvas = tk.Canvas(parent, width=side, height=side, bd=0, highlightthickness=0)
    theme.bind(canvas, bg=surface)

    def draw():
        try:
            p = theme.p
            K.swap_begin(canvas)
            try:
                photo = theme.circle(side, p[bg])
                if photo is not None:
                    canvas.create_image(0, 0, image=photo, anchor='nw')
                    canvas._badge_photo = photo
                else:
                    canvas.create_oval(0, 0, side - 1, side - 1, fill=p[bg], outline='')
                import icons
                icons.draw(canvas, icon, side / 2.0, side / 2.0, side * 0.48, p[fg], surface=p[bg])
                canvas.configure(bg=p[surface] if surface in p else surface)
            finally:
                K.swap_end(canvas)
        except tk.TclError:
            pass

    canvas.restyle = draw
    theme.register(canvas)
    draw()
    return canvas


class DialogsMixin:
    """Methods mixed into ModernUI. Needs: theme, root, dialog_stack, animations_enabled(), style_titlebar()."""

    # ---------------------------------------------------------------- alert / confirm
    def alert(self, title, message, kind='error', ok_text='OK', on_close=None):
        """Single-button message. Identical messages are shown once at a time."""
        key = (title, message)
        if key in self._open_alerts:
            return None
        self._open_alerts.add(key)
        theme = self.theme
        icon, fg, bg = KIND_STYLE.get(kind, KIND_STYLE['info'])
        dialog = K.Dialog(self, title, width=440)
        card = K.Card(dialog.body, theme, surface='BG', fill='CARD', border='BORDER', radius=10, pad=14)
        card.pack(fill='x', pady=(theme.px(2), theme.px(4)))
        row = K.frame(theme, card.body, 'CARD')
        row.pack(fill='x')
        icon_badge(theme, row, icon, fg, bg, 'CARD').pack(side='left', anchor='n', padx=(0, theme.px(14)))
        text = K.label(theme, row, message, 'body', 'TEXT', 'CARD', justify='left', anchor='w')
        text.pack(side='left', fill='x', expand=True)
        K.autowrap(text, theme.px(88), 200)

        def closed(_result):
            self._open_alerts.discard(key)
            if on_close:
                on_close()

        dialog.on_closed(closed)
        ok = dialog.add_button(ok_text, lambda: dialog.close(True), 'primary')
        dialog.show(focus=ok)
        return dialog

    def confirm(self, title, message, on_yes, yes_text='Confirm', danger=False, no_text='Cancel', on_no=None, detail=None):
        """Two-button question. on_yes() runs only when the user confirms."""
        theme = self.theme
        icon, fg, bg = KIND_STYLE['error' if danger else 'info']
        icon = 'trash' if danger else 'info'
        dialog = K.Dialog(self, title, width=460)
        card = K.Card(dialog.body, theme, surface='BG', fill='CARD', border='BORDER', radius=10, pad=14)
        card.pack(fill='x', pady=(theme.px(2), theme.px(4)))
        row = K.frame(theme, card.body, 'CARD')
        row.pack(fill='x')
        icon_badge(theme, row, icon, fg, bg, 'CARD').pack(side='left', anchor='n', padx=(0, theme.px(14)))
        column = K.frame(theme, row, 'CARD')
        column.pack(side='left', fill='x', expand=True)
        text = K.label(theme, column, message, 'body_b' if detail else 'body', 'TEXT', 'CARD', justify='left', anchor='w')
        text.pack(fill='x')
        K.autowrap(text, theme.px(88), 200)
        if detail:
            detail_box = K.Card(dialog.body, theme, surface='BG', fill='CARD_SUB', border='BORDER', radius=10, pad=12)
            detail_box.pack(fill='x', pady=(theme.px(10), theme.px(2)))
            extra = K.label(theme, detail_box.body, detail, 'small', 'TEXT2', 'CARD_SUB', justify='left', anchor='w')
            extra.pack(fill='x')
            K.autowrap(extra, theme.px(28), 200)

        def yes():
            dialog.close(True)
            on_yes()

        def no():
            dialog.close(False)
            if on_no:
                on_no()

        dialog.on_closed(None)
        confirm_button = dialog.add_button(yes_text, yes, 'danger' if danger else 'primary')
        dialog.add_button(no_text, no, 'secondary')
        dialog.show(focus=confirm_button)
        return dialog

    # ---------------------------------------------------------------- colour picker
    def choose_color(self, initial_hex, on_pick, title='Choose colour'):
        """In-app colour picker (wheel, HEX, RGB, swatches). on_pick('RRGGBB') runs when the user confirms."""
        theme = self.theme
        dialog = K.Dialog(self, title, width=480, subtitle='Drag on the wheel, type a HEX code, or pick a quick swatch.')
        start = initial_hex.lstrip('#').upper() if initial_hex else '815CFF'
        if len(start) != 6:
            start = '815CFF'
        card = K.Card(dialog.body, theme, surface='BG', fill='CARD', border='BORDER', radius=12, pad=14)
        card.pack(fill='x', pady=(theme.px(2), theme.px(4)))
        editor = ColorEditor(card.body, theme, start, surface='CARD', wheel_size=166)
        editor.pack(fill='x')

        def use():
            editor._from_hex()
            value = editor.get_hex()
            dialog.close(value)
            on_pick(value)

        use_button = dialog.add_button('Use colour', use, 'primary', icon='check')
        dialog.add_button('Cancel', lambda: dialog.close(None), 'secondary')
        dialog.show(focus=use_button)
        return dialog

    # ---------------------------------------------------------------- toasts
    def notify(self, message, kind='info', seconds=3.2):
        """Short, non-blocking confirmation in the bottom-right corner."""
        theme = self.theme
        try:
            if self._toast is not None:
                self._toast.destroy()
        except tk.TclError:
            pass
        if self._toast_job:
            try:
                self.root.after_cancel(self._toast_job)
            except tk.TclError:
                pass
            self._toast_job = None
        icon, fg, bg = KIND_STYLE.get(kind, KIND_STYLE['info'])
        card = K.Card(self.root, theme, surface='BG', fill='CARD_HI', border='BORDER_HI', radius=10, pad=0, accent=fg)
        row = K.frame(theme, card.body, 'CARD_HI')
        row.pack(padx=theme.px(12), pady=theme.px(10))
        icon_badge(theme, row, icon, fg, bg, 'CARD_HI', size=26).pack(side='left', padx=(0, theme.px(10)))
        K.label(theme, row, message, 'body', 'TEXT', 'CARD_HI', justify='left', wraplength=theme.px(360)).pack(side='left', padx=(0, theme.px(6)))
        K.RButton(row, theme, '', self._dismiss_toast, kind='icon', icon='x', size='small', surface='CARD_HI').pack(side='right')
        card.place(relx=1.0, rely=1.0, x=-theme.px(24), y=-theme.px(24), anchor='se')
        try:
            card.lift()
        except tk.TclError:
            pass
        self._toast = card
        self._toast_job = self.root.after(int(seconds * 1000), self._dismiss_toast)

    def _dismiss_toast(self):
        self._toast_job = None
        toast, self._toast = self._toast, None
        if toast is not None:
            try:
                toast.destroy()
            except tk.TclError:
                pass
