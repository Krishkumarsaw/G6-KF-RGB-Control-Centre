"""Pure preset helpers (no Tk): validation, hue categories, filtering and sorting."""
import colorsys
import re

HEX_RE = re.compile(r'^#?[0-9A-Fa-f]{6}$')
CATEGORIES = ('Reds', 'Oranges & yellows', 'Greens', 'Blues & cyans', 'Purples & pinks', 'Whites & neutrals')
SORTS = ('Date added', 'Name A–Z', 'Name Z–A', 'Recently used', 'Colour (hue)', 'Favourites first')
VIEWS = ('All', 'Favourites', 'Recent')
QUICK_COLOURS = ('FF2D2D', 'FF7A1A', 'FFB020', 'FFE14D', 'A6E22E', '2ED573', '1ED6C0', '2ED1FF', '3D7BFF', '815CFF', 'FF3DCB', 'FFFFFF')


def normalize_hex(value):
    if not isinstance(value, str) or not HEX_RE.match(value.strip()):
        raise ValueError('Colour must be a six-digit HEX value such as 815CFF.')
    return value.strip().lstrip('#').upper()


def to_rgb(hex_value):
    value = normalize_hex(hex_value)
    return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4))


def hsv(hex_value):
    r, g, b = (c / 255.0 for c in to_rgb(hex_value))
    return colorsys.rgb_to_hsv(r, g, b)


def category_of(hex_value):
    try:
        h, s, v = hsv(hex_value)
    except ValueError:
        return CATEGORIES[-1]
    if s < 0.18 or v < 0.15:
        return 'Whites & neutrals'
    degrees = h * 360
    if degrees < 15 or degrees >= 345:
        return 'Reds'
    if degrees < 70:
        return 'Oranges & yellows'
    if degrees < 165:
        return 'Greens'
    if degrees < 247:
        return 'Blues & cyans'
    return 'Purples & pinks'


MAX_NAME_LENGTH = 40


def validate_name(name, existing, ignore=None):
    name = str(name).strip()
    if not name:
        raise ValueError('Give the preset a name.')
    if len(name) > MAX_NAME_LENGTH:
        raise ValueError(f'Preset names can be at most {MAX_NAME_LENGTH} characters.')
    for other in existing:
        if other != ignore and other.casefold() == name.casefold():
            raise ValueError(f'A preset called "{other}" already exists.')
    return name


def _copy_name(name, number):
    """Build '<name> copy' / '<name> copy N', shortened so the result always fits MAX_NAME_LENGTH."""
    suffix = ' copy' if number < 2 else f' copy {number}'
    keep = max(1, MAX_NAME_LENGTH - len(suffix))
    return f'{name[:keep].rstrip()}{suffix}'


def unique_copy_name(name, existing):
    taken = {item.casefold() for item in existing}
    name = str(name).strip() or 'Preset'
    number, candidate = 1, _copy_name(name, 1)
    while candidate.casefold() in taken:
        number += 1
        candidate = _copy_name(name, number)
    return candidate


def filter_and_sort(presets, favorites, recent, query='', view='All', category='All categories', sort='Date added'):
    """Return preset names for display. `presets` is the name -> hex dict (insertion order = date added)."""
    names = list(presets)
    query = str(query).strip().casefold()
    if query:
        names = [n for n in names if query in n.casefold() or query in presets[n].casefold()]
    if view == 'Favourites':
        names = [n for n in names if n in favorites]
    elif view == 'Recent':
        names = [n for n in recent if n in presets and n in names]
    if category in CATEGORIES:
        names = [n for n in names if category_of(presets[n]) == category]
    if sort == 'Name A–Z':
        names.sort(key=str.casefold)
    elif sort == 'Name Z–A':
        names.sort(key=str.casefold, reverse=True)
    elif sort == 'Recently used':
        rank = {n: i for i, n in enumerate(recent)}
        names.sort(key=lambda n: rank.get(n, len(rank)))
    elif sort == 'Colour (hue)':
        names.sort(key=lambda n: (category_of(presets[n]) == 'Whites & neutrals', hsv(presets[n])[0], hsv(presets[n])[2]))
    elif sort == 'Favourites first':
        names.sort(key=lambda n: n not in favorites)
    return names


def lit_colour(hex_value, brightness):
    """Colour the keyboard actually shows for a static preset at the given brightness (0-100)."""
    k = max(0, min(100, int(brightness))) / 100.0
    return tuple(int(c * k) for c in to_rgb(hex_value))
