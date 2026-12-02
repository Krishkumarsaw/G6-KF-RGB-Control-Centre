"""Cycle-synchronized random colour selection and smooth colour transitions."""

import colorsys
import math
import random
import re

HEX_RE = re.compile(r'^#?[0-9A-Fa-f]{6}$')

DEFAULT_USER_PALETTE = (
    '#FF2E63', '#FF8A2B', '#FFE033', '#2EE66B',
    '#00D9FF', '#3A7BFF', '#815CFF', '#FF3CC7',
)

PREDEFINED_PALETTE = (
    '#FF264D', '#FF6A1A', '#FFC414', '#38E54D',
    '#00E5B8', '#14D2FF', '#3B6EFF', '#815CFF',
    '#D93BFF', '#FF3399', '#A8FF35', '#FFFFFF',
)

RANDOM_MODES = (
    ('avoid_previous', 'Random (No Repeats)'),
    ('rgb', 'Completely Random RGB'),
    ('preset_palette', 'Predefined Palette'),
    ('custom_palette', 'User Colour Palette'),
)

TRANSITION_MODES = (
    ('smooth', 'Smooth blend'),
    ('instant', 'Instant switch'),
)


def normalize_hex(value, fallback='#815CFF'):
    text = str(value or '').strip()
    if HEX_RE.match(text):
        return '#' + text.lstrip('#').upper()
    return fallback


def hex_to_rgb(value):
    clean = normalize_hex(value)
    return tuple(int(clean[i:i + 2], 16) for i in (1, 3, 5))


def rgb_to_hex(rgb):
    r, g, b = (max(0, min(255, int(round(c)))) for c in rgb)
    return '#%02X%02X%02X' % (r, g, b)


def parse_palette_list(raw):
    """Parse list or comma-separated hex string into a clean tuple of #RRGGBB values."""
    if isinstance(raw, str):
        parts = [p.strip() for p in re.split(r'[\s,;]+', raw) if p.strip()]
    elif isinstance(raw, (list, tuple)):
        parts = [str(p).strip() for p in raw if str(p).strip()]
    else:
        parts = []
    cleaned = []
    seen = set()
    for p in parts:
        if HEX_RE.match(p):
            h = '#' + p.lstrip('#').upper()
            if h not in seen:
                seen.add(h)
                cleaned.append(h)
    return tuple(cleaned) if cleaned else tuple(DEFAULT_USER_PALETTE[:6])


def _rgb_distance(hex_a, hex_b):
    a = hex_to_rgb(hex_a)
    b = hex_to_rgb(hex_b)
    return math.sqrt(sum((x - y) ** 2 for x, y in zip(a, b)))


def _hue_of(hex_color):
    r, g, b = (c / 255.0 for c in hex_to_rgb(hex_color))
    h, _s, _v = colorsys.rgb_to_hsv(r, g, b)
    return h


def pick_cycle_color(prev_hex, mode, custom_palette=None, min_intensity=75, avoid_repeat=True, seed=None):
    """Select the next cycle colour strictly honouring mode, intensity floor and non-repeat guard."""
    rng = random.Random(seed) if seed is not None else random.Random()
    prev_hex = normalize_hex(prev_hex)
    min_v = max(0.30, min(1.0, float(min_intensity) / 100.0))

    if mode in ('preset_palette', 'custom_palette'):
        pool = PREDEFINED_PALETTE if mode == 'preset_palette' else parse_palette_list(custom_palette)
        candidates = [c for c in pool if (not avoid_repeat or normalize_hex(c) != prev_hex)]
        if not candidates:
            candidates = list(pool)
        choice = normalize_hex(rng.choice(candidates))
        # Apply minimum intensity scale only if brighter than floor or preserve vividness
        r, g, b = (ch / 255.0 for ch in hex_to_rgb(choice))
        h, s, v = colorsys.rgb_to_hsv(r, g, b)
        v = max(min_v, v)
        return rgb_to_hex(tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v)))

    if mode == 'rgb':
        for _ in range(12):
            vals = [rng.randint(0, 255) for _ in range(3)]
            peak = max(vals)
            floor = int(round(255 * min_v))
            if peak < floor:
                scale = floor / max(1, peak)
                vals = [min(255, int(round(c * scale))) for c in vals]
            cand = rgb_to_hex(vals)
            if not avoid_repeat or _rgb_distance(cand, prev_hex) >= 95.0:
                return cand
        return cand

    # Default / 'avoid_previous': vibrant HSV jump well separated from previous colour
    prev_h = _hue_of(prev_hex)
    for _ in range(16):
        h = (prev_h + rng.uniform(0.18, 0.82)) % 1.0
        s = rng.uniform(0.84, 1.0)
        v = rng.uniform(min_v, 1.0)
        cand = rgb_to_hex(tuple(round(c * 255) for c in colorsys.hsv_to_rgb(h, s, v)))
        if not avoid_repeat or _rgb_distance(cand, prev_hex) >= 110.0:
            return cand
    return rgb_to_hex(tuple(round(c * 255) for c in colorsys.hsv_to_rgb((prev_h + 0.37) % 1.0, 0.96, max(min_v, 0.95))))


class RandomCycleTracker:
    """Tracks complete effect cycles and provides smooth transition colours strictly on cycle rollovers."""

    def __init__(self):
        self._colors = {}
        self._signature = None

    def reset(self):
        self._colors.clear()
        self._signature = None

    def resolve(self, initial_color, elapsed, cycle_seconds, params, run_seed=1):
        """Return (active_hex, current_cycle_index) for `elapsed` seconds."""
        initial = normalize_hex(initial_color)
        if not params.get('random_after_cycle'):
            return initial, 0

        sig = (
            initial,
            str(params.get('random_color_mode', 'avoid_previous')),
            str(params.get('random_palette', '')),
            int(params.get('random_min_intensity', 80)),
            bool(params.get('avoid_consecutive_repeat', True)),
            int(run_seed),
        )
        if sig != self._signature:
            self._colors.clear()
            self._signature = sig
        self._colors[0] = initial

        period = max(0.25, float(cycle_seconds or 3.0))
        t = max(0.0, float(elapsed))
        cycle_idx = int(t // period)
        within = t - (cycle_idx * period)

        mode = str(params.get('random_color_mode', 'avoid_previous'))
        palette = params.get('random_palette', '')
        min_int = int(params.get('random_min_intensity', 80))
        avoid_repeat = bool(params.get('avoid_consecutive_repeat', True))

        # Populate sequence up to cycle_idx deterministically per run
        for k in range(1, cycle_idx + 1):
            if k not in self._colors:
                prev = self._colors[k - 1]
                self._colors[k] = pick_cycle_color(
                    prev,
                    mode=mode,
                    custom_palette=palette,
                    min_intensity=min_int,
                    avoid_repeat=avoid_repeat,
                    seed=(run_seed * 100003 + k * 7919),
                )

        # Bound cache size smoothly for long-running effects
        if len(self._colors) > 64:
            cutoff = max(0, cycle_idx - 16)
            for old_k in [k for k in list(self._colors) if 0 < k < cutoff]:
                del self._colors[old_k]

        if cycle_idx == 0:
            return initial, 0

        target_hex = self._colors[cycle_idx]
        if str(params.get('random_transition', 'smooth')) == 'instant':
            return target_hex, cycle_idx

        prev_hex = self._colors.get(cycle_idx - 1, initial)
        blend_s = min(period * 0.45, max(0.05, int(params.get('random_transition_ms', 450)) / 1000.0))
        if within >= blend_s or prev_hex == target_hex:
            return target_hex, cycle_idx

        ratio = max(0.0, min(1.0, within / blend_s))
        smooth = (ratio * ratio) * (3.0 - 2.0 * ratio)
        a = hex_to_rgb(prev_hex)
        b = hex_to_rgb(target_hex)
        mixed = tuple(int(round(x + (y - x) * smooth)) for x, y in zip(a, b))
        return rgb_to_hex(mixed), cycle_idx
