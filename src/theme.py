"""Design tokens for the G6 KF RGB Control Centre ("Gaming Command Center + Premium Minimal").

Pure Python (no Tk): palettes, type scale, colour maths and a contrast helper
so both themes can be unit-tested without a display.

Dark  = deep graphite-navy surfaces with restrained electric blue and subtle violet accents.
Light = crisp neutral-cool surfaces tuned separately with matching electric blue / violet accents.
"""

FONT = 'Segoe UI'
MONO = 'Consolas'

# Type scale: (point size, weight).  Tk only offers normal/bold.
TYPE = {
    'title': (19, 'bold'),
    'h1': (15, 'bold'),
    'h2': (12, 'bold'),
    'h3': (10, 'bold'),
    'body': (10, 'normal'),
    'body_b': (10, 'bold'),
    'small': (9, 'normal'),
    'small_b': (9, 'bold'),
    'caption': (8, 'bold'),
    'mono': (10, 'normal'),
    'mono_b': (10, 'bold'),
    'big': (22, 'bold'),
}

# Spacing scale in device-independent pixels (scaled by the UI at use time).
SPACE = {'xs': 4, 'sm': 8, 'md': 12, 'lg': 16, 'xl': 24, 'xxl': 32}
RADIUS = {'sm': 6, 'md': 9, 'lg': 12}

DARK = {
    'BG': '#080C14',          # deep base behind the luminous blue/purple wave wallpaper
    'SIDEBAR': '#060910',     # darker left rail edge (transparent to shared wave wallpaper)
    'CARD': '#101114',        # solid opaque matte-black content card surface
    'CARD_HI': '#1C2029',     # matte-black hover / elevated card surface
    'CARD_SUB': '#0C0E12',    # deeper matte-black inset sub-panel / effect row / device card
    'FIELD': '#171A23',       # inputs and secondary controls inside matte-black cards
    'BORDER': '#31394A',      # subtle crisp 1px structural border around matte-black cards
    'BORDER_HI': '#4D5F82',   # interactive / hovered / popup 1px border
    'DISABLED_BG': '#13161E',     # muted disabled control fill
    'DISABLED_BORDER': '#272D3B', # subtle disabled 1px border
    'DISABLED_FG': '#647491',     # legible muted disabled text and glyphs
    'SCROLL': '#526282',      # visible slim scrollbar thumb
    'SCROLL_HI': '#7289B6',   # active / dragged scrollbar thumb
    'TEXT': '#F1F5FD',        # crisp cool white
    'TEXT2': '#B2C1DC',       # secondary text
    'TEXT3': '#8899BA',       # hints / captions / muted labels
    'ACCENT': '#6092FF',      # restrained electric blue primary accent
    'ACCENT_HI': '#7CA6FF',
    'ACCENT_LOW': '#4576E6',
    'ACCENT_SOFT': '#162749', # tinted surface behind electric-blue text
    'ACCENT_TEXT': '#070B12', # high-contrast ink placed on solid electric blue
    'VIOLET': '#9B8CFF',      # subtle violet secondary accent
    'VIOLET_SOFT': '#23204A',
    'OK': '#46CF92',
    'WARN': '#E6B655',
    'ERROR': '#F0717E',
    'OK_SOFT': '#153228',
    'WARN_SOFT': '#342B1A',
    'ERROR_SOFT': '#361E24',
    'TRACK': '#344468',       # slider / switch track
    'STAGE': '#101114',       # matte-black keyboard stage card
    'STAGE_HI': '#181B24',
    'SCRIM': '#04060B',
}

LIGHT = {
    'BG': '#F5F6F9',
    'SIDEBAR': '#ECEEF3',
    'CARD': '#FFFFFF',
    'CARD_HI': '#EFF2F8',
    'CARD_SUB': '#F2F4F9',
    'FIELD': '#EAEFF7',
    'BORDER': '#C9D2E1',
    'BORDER_HI': '#99A8C4',
    'DISABLED_BG': '#ECEFF5',
    'DISABLED_BORDER': '#D5DCE8',
    'DISABLED_FG': '#7C859B',
    'SCROLL': '#95A5C2',
    'SCROLL_HI': '#6D7E9E',
    'TEXT': '#151822',
    'TEXT2': '#454C5E',
    'TEXT3': '#60687C',
    'ACCENT': '#2F68FF',
    'ACCENT_HI': '#487BFF',
    'ACCENT_LOW': '#2353D6',
    'ACCENT_SOFT': '#E9F0FF',
    'ACCENT_TEXT': '#FFFFFF',
    'VIOLET': '#6854E6',
    'VIOLET_SOFT': '#EFEBFD',
    'OK': '#157B50',
    'WARN': '#9C6205',
    'ERROR': '#C63849',
    'OK_SOFT': '#E2F3EB',
    'WARN_SOFT': '#F8EEDB',
    'ERROR_SOFT': '#F9E4E7',
    'TRACK': '#C4CCDC',
    'STAGE': '#C9CDD8',
    'STAGE_HI': '#DADDE6',
    'SCRIM': '#2A2C33',
}

PALETTES = {'dark': DARK, 'light': LIGHT}
TOKENS = tuple(DARK)

# Nine quick colour swatches offered in colour pickers (same in both themes).
QUICK_COLORS = ('#FF4343', '#FF9A3C', '#FFD34D', '#49D98C', '#42C8E8', '#4C85FF', '#9C78FF', '#FF60BD', '#F1F0F7')


def palette(mode):
    return PALETTES.get(mode, DARK)


def rgb(value):
    value = value.lstrip('#')
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def to_hex(channels):
    return '#%02X%02X%02X' % tuple(max(0, min(255, int(round(c)))) for c in channels)


def mix(first, second, amount):
    """Blend two #RRGGBB colours; amount 0 -> first, 1 -> second."""
    a, b = rgb(first), rgb(second)
    return to_hex(x + (y - x) * amount for x, y in zip(a, b))


def luminance(value):
    channels = []
    for c in rgb(value):
        c /= 255.0
        channels.append(c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4)
    return 0.2126 * channels[0] + 0.7152 * channels[1] + 0.0722 * channels[2]


def contrast(first, second):
    """WCAG contrast ratio between two colours (1..21)."""
    high, low = sorted((luminance(first), luminance(second)), reverse=True)
    return (high + 0.05) / (low + 0.05)


def readable_on(background, light='#FFFFFF', dark='#070B12'):
    """Pick whichever of two text colours reads better on `background`."""
    return light if contrast(light, background) >= contrast(dark, background) else dark
