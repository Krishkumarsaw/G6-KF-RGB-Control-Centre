"""Entry point of the user interface (Premium Minimal design system).

The UI is split across ui_shell (window, navigation, theming), ui_home, ui_effects, ui_library and ui_settings.
"""
from ui_shell import APP_VERSION, ModernUI


def build_ui(app):
    ui = ModernUI(app)
    app.ui = ui
    ui.build()
    return ui


__all__ = ['APP_VERSION', 'ModernUI', 'build_ui']
