"""Vector icon set drawn with Canvas primitives (one consistent 24-unit, round-cap stroke style).

Each icon is a tuple of primitives on a 24x24 grid:
    ('l',  x0, y0, x1, y1, ...)   open polyline
    ('p',  x0, y0, x1, y1, ...)   closed polygon outline
    ('pf', x0, y0, x1, y1, ...)   filled polygon
    ('o',  x0, y0, x1, y1)        oval outline
    ('of', x0, y0, x1, y1)        filled oval
    ('a',  x0, y0, x1, y1, start, extent)   open arc
    ('k',  x0, y0, x1, y1)        "knob": oval filled with the surface colour
"""
import math


def _star(points=5, outer=9.0, inner=4.0, cx=12.0, cy=12.5):
    result = []
    for index in range(points * 2):
        radius = outer if index % 2 == 0 else inner
        angle = -math.pi / 2 + index * math.pi / points
        result.extend((cx + radius * math.cos(angle), cy + radius * math.sin(angle)))
    return tuple(result)


def _crescent():
    """Moon: big circle minus an offset circle, sampled into a polygon."""
    c1, r1 = (11.0, 13.0), 8.0
    c2, r2 = (16.0, 8.0), 7.0
    dx, dy = c2[0] - c1[0], c2[1] - c1[1]
    d = math.hypot(dx, dy)
    a = (r1 * r1 - r2 * r2 + d * d) / (2 * d)
    h = math.sqrt(max(0.0, r1 * r1 - a * a))
    mx, my = c1[0] + a * dx / d, c1[1] + a * dy / d
    p_a = (mx + h * dy / d, my - h * dx / d)
    p_b = (mx - h * dy / d, my + h * dx / d)

    def angle(centre, point):
        return math.atan2(point[1] - centre[1], point[0] - centre[0])

    def arc(centre, radius, first, second, want_inside_of, inside):
        """Sample the arc from `first` to `second` whose midpoint is inside/outside the other circle."""
        a1, a2 = angle(centre, first), angle(centre, second)
        if a2 < a1:
            a2 += 2 * math.pi
        for lo, hi in ((a1, a2), (a2, a1 + 2 * math.pi)):
            mid = (lo + hi) / 2
            point = (centre[0] + radius * math.cos(mid), centre[1] + radius * math.sin(mid))
            is_in = math.hypot(point[0] - want_inside_of[0][0], point[1] - want_inside_of[0][1]) < want_inside_of[1]
            if is_in == inside:
                return [(centre[0] + radius * math.cos(lo + (hi - lo) * i / 24), centre[1] + radius * math.sin(lo + (hi - lo) * i / 24)) for i in range(25)]
        return []

    outer = arc(c1, r1, p_a, p_b, (c2, r2), False)          # part of the big circle outside the cutter
    inner = arc(c2, r2, p_b, p_a, (c1, r1), True)           # part of the cutter inside the big circle
    if outer and inner and math.dist(outer[-1], inner[0]) > math.dist(outer[-1], inner[-1]):
        inner.reverse()
    flat = []
    for x, y in outer + inner:
        flat.extend((x, y))
    return tuple(flat)


_RAYS = []
for _i in range(8):
    _t = _i * math.pi / 4
    _RAYS.append(('l', 12 + 6.2 * math.cos(_t), 12 + 6.2 * math.sin(_t), 12 + 8.6 * math.cos(_t), 12 + 8.6 * math.sin(_t)))

ICONS = {
    'home': (('l', 3, 11, 12, 3.5, 21, 11), ('l', 5.5, 9.5, 5.5, 20, 18.5, 20, 18.5, 9.5), ('l', 10, 20, 10, 14.5, 14, 14.5, 14, 20)),
    'spark': (('p', 12, 2.5, 14.3, 9.7, 21.5, 12, 14.3, 14.3, 12, 21.5, 9.7, 14.3, 2.5, 12, 9.7, 9.7),),
    'grid': (('p', 4, 4, 10.5, 4, 10.5, 10.5, 4, 10.5), ('p', 13.5, 4, 20, 4, 20, 10.5, 13.5, 10.5), ('p', 4, 13.5, 10.5, 13.5, 10.5, 20, 4, 20), ('p', 13.5, 13.5, 20, 13.5, 20, 20, 13.5, 20)),
    'clock': (('o', 3.5, 3.5, 20.5, 20.5), ('l', 12, 7.5, 12, 12, 15.5, 14)),
    'sliders': (('l', 4, 7, 20, 7), ('l', 4, 12, 20, 12), ('l', 4, 17, 20, 17), ('k', 7, 4.8, 11.4, 9.2), ('k', 14, 9.8, 18.4, 14.2), ('k', 6, 14.8, 10.4, 19.2)),
    'power': (('a', 5, 5.5, 19, 19.5, 130, 280), ('l', 12, 3, 12, 12)),
    'star': (('p',) + _star(),),
    'star_fill': (('pf',) + _star(),),
    'edit': (('p', 4, 20, 4, 16, 15.5, 4.5, 19.5, 8.5, 8, 20), ('l', 13, 7, 17, 11)),
    'copy': (('p', 9, 9, 20, 9, 20, 20, 9, 20), ('l', 15, 9, 15, 4, 4, 4, 4, 15, 9, 15)),
    'trash': (('l', 4, 7, 20, 7), ('l', 9, 7, 9, 4, 15, 4, 15, 7), ('l', 6, 7, 7, 20, 17, 20, 18, 7), ('l', 10, 11, 10, 16), ('l', 14, 11, 14, 16)),
    'play': (('pf', 8, 5, 19, 12, 8, 19),),
    'pause': (('pf', 7, 5, 10.5, 5, 10.5, 19, 7, 19), ('pf', 13.5, 5, 17, 5, 17, 19, 13.5, 19)),
    'stop': (('pf', 6.5, 6.5, 17.5, 6.5, 17.5, 17.5, 6.5, 17.5),),
    'plus': (('l', 12, 5, 12, 19), ('l', 5, 12, 19, 12)),
    'search': (('o', 4, 4, 16, 16), ('l', 14.2, 14.2, 20, 20)),
    'check': (('l', 5, 12.5, 10, 17.5, 19, 7),),
    'x': (('l', 6, 6, 18, 18), ('l', 18, 6, 6, 18)),
    'chevron': (('l', 7, 10, 12, 15, 17, 10),),
    'sun': (('o', 7.8, 7.8, 16.2, 16.2),) + tuple(_RAYS),
    'moon': (('p',) + _crescent(),),
    'info': (('o', 3.5, 3.5, 20.5, 20.5), ('l', 12, 11, 12, 16.5), ('of', 11.2, 7.2, 12.8, 8.8)),
    'warn': (('p', 12, 3.5, 21.5, 20, 2.5, 20), ('l', 12, 10, 12, 14.5), ('of', 11.2, 16.7, 12.8, 18.3)),
    'bolt': (('p', 13.5, 3, 5.5, 13.5, 11.5, 13.5, 10.5, 21, 18.5, 10.5, 12.5, 10.5),),
    'refresh': (('a', 5, 5, 19, 19, 40, 270), ('l', 17.5, 3.5, 18.8, 7.6, 14.8, 8.4)),
    'download': (('l', 12, 4, 12, 15), ('l', 7, 10.5, 12, 15.5, 17, 10.5), ('l', 4.5, 19.5, 19.5, 19.5)),
    'upload': (('l', 12, 15.5, 12, 4.5), ('l', 7, 9, 12, 4, 17, 9), ('l', 4.5, 19.5, 19.5, 19.5)),
    'palette': (('o', 3.5, 3.5, 20.5, 20.5), ('of', 7.2, 10.4, 9.2, 12.4), ('of', 10.8, 6.6, 12.8, 8.6), ('of', 15, 8.2, 17, 10.2), ('of', 15.6, 13.2, 17.6, 15.2)),
    'keyboard': (('p', 2.5, 6.5, 21.5, 6.5, 21.5, 17.5, 2.5, 17.5), ('of', 5.6, 9.6, 6.8, 10.8), ('of', 9.4, 9.6, 10.6, 10.8), ('of', 13.2, 9.6, 14.4, 10.8), ('of', 17, 9.6, 18.2, 10.8), ('l', 7.5, 14.5, 16.5, 14.5)),
    'cpu': (('p', 7, 7, 17, 7, 17, 17, 7, 17), ('l', 10, 3.5, 10, 7), ('l', 14, 3.5, 14, 7), ('l', 10, 17, 10, 20.5), ('l', 14, 17, 14, 20.5), ('l', 3.5, 10, 7, 10), ('l', 3.5, 14, 7, 14), ('l', 17, 10, 20.5, 10), ('l', 17, 14, 20.5, 14)),
    'calendar': (('p', 4, 6, 20, 6, 20, 20, 4, 20), ('l', 4, 10.5, 20, 10.5), ('l', 8, 3.5, 8, 7.5), ('l', 16, 3.5, 16, 7.5)),
    'chevron_up': (('l', 7, 14, 12, 9, 17, 14),),
    'arrow_right': (('l', 5, 12, 19, 12), ('l', 13.5, 6.5, 19, 12, 13.5, 17.5)),
    'zap': (('l', 13, 3, 5.5, 13.5, 12, 13.5, 11, 21, 18.5, 10.5, 12, 10.5, 13, 3),),
    'shield': (('p', 12, 3, 19.5, 6, 19.5, 11.5, 12, 21, 4.5, 11.5, 4.5, 6), ('l', 9, 12, 11, 14, 15.5, 9.5)),
    'layers': (('p', 12, 3.5, 20.5, 8, 12, 12.5, 3.5, 8), ('l', 3.5, 12.5, 12, 17, 20.5, 12.5), ('l', 3.5, 16.5, 12, 21, 20.5, 16.5)),
}


def names():
    return tuple(ICONS)


def draw(canvas, name, cx, cy, size, color, width=1.7, surface=None, tag='icon'):
    """Draw icon `name` centred on (cx, cy) in a square of `size` pixels; returns the created item ids."""
    primitives = ICONS[name]
    scale = size / 24.0
    ox, oy = cx - size / 2.0, cy - size / 2.0
    line_width = max(1, round(width * scale))
    items = []

    def pts(values):
        return [(ox + values[i] * scale) if i % 2 == 0 else (oy + values[i] * scale) for i in range(len(values))]

    for primitive in primitives:
        kind, values = primitive[0], primitive[1:]
        if kind == 'l':
            items.append(canvas.create_line(*pts(values), fill=color, width=line_width, capstyle='round', joinstyle='round', tags=(tag,)))
        elif kind == 'p':
            closed = list(values) + list(values[:2])
            items.append(canvas.create_line(*pts(closed), fill=color, width=line_width, capstyle='round', joinstyle='round', tags=(tag,)))
        elif kind == 'pf':
            items.append(canvas.create_polygon(*pts(values), fill=color, outline=color, width=1, joinstyle='round', tags=(tag,)))
        elif kind == 'o':
            x0, y0, x1, y1 = pts(values)
            items.append(canvas.create_oval(x0, y0, x1, y1, outline=color, width=line_width, tags=(tag,)))
        elif kind == 'of':
            x0, y0, x1, y1 = pts(values)
            items.append(canvas.create_oval(x0, y0, x1, y1, fill=color, outline=color, tags=(tag,)))
        elif kind == 'k':
            x0, y0, x1, y1 = pts(values)
            items.append(canvas.create_oval(x0, y0, x1, y1, fill=surface or color, outline=color, width=line_width, tags=(tag,)))
        elif kind == 'a':
            x0, y0, x1, y1 = pts(values[:4])
            items.append(canvas.create_arc(x0, y0, x1, y1, start=values[4], extent=values[5], style='arc', outline=color, width=line_width, tags=(tag,)))
    return items
