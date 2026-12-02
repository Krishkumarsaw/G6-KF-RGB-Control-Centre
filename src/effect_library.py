"""Consolidated single-zone effect registry, category taxonomy, parameters, and smooth RGB algorithms."""

import colorsys
import math
import random
import re

from cycle_color import DEFAULT_USER_PALETTE, RANDOM_MODES, TRANSITION_MODES, normalize_hex, parse_palette_list

ENGINE_DEFAULTS = {'flash_limit_hz': 2}
HEX_RE = re.compile(r'^#?[0-9A-Fa-f]{6}$')

CATEGORY_ORDER = (
    'Static',
    'Breathing',
    'Pulse',
    'Wave',
    'Rainbow',
    'Gradient',
    'Reactive',
    'Animation',
    'Single Colour',
    'Atmosphere',
    'Native CLEVO',
)

DIRECTIONS = (('forward', 'Forward'), ('reverse', 'Reverse'))
BEAT_COUNTS = (('single', '1x Single click'), ('double', '2x Double click'))
WAVE_SHAPES = (('harmonic', 'Harmonic tide'), ('surge', 'Surging crest'))
RANDOM_MOODS = (
    ('spectrum', 'Full spectrum'),
    ('pastel', 'Pastel mist'),
    ('warm', 'Warm ember'),
    ('cool', 'Cool ocean'),
    ('neon', 'Electric neon'),
)


def _param(key, label, default, minimum=None, maximum=None, kind='number', step=1, choices=None, group=None):
    item = {'id': key, 'label': label, 'kind': kind, 'default': default}
    if minimum is not None:
        item.update(min=minimum, max=maximum, step=step)
    if choices is not None:
        item['choices'] = list(choices)
    if group is not None:
        item['group'] = group
    return item


def _effect(key, name, category, description, algorithm, params=(), execution='software', auto_cycle_target=None, color_mode='multi'):
    return {
        'id': key,
        'name': name,
        'category': category,
        'description': description,
        'algorithm': algorithm,
        'execution': execution,
        'parameters': list(params),
        'supports_random_cycle': bool(auto_cycle_target),
        'auto_color_target': auto_cycle_target,
        'color_mode': color_mode,
    }


SPEED = _param('speed', 'Animation speed', 100, 1, 1000)
INTENSITY = _param('intensity', 'Intensity', 100, 0, 500)
MIN_LEVEL = _param('minimum', 'Minimum level', 12, 0, 90)
COLOR_A = _param('color_a', 'Colour', '#815CFF', kind='color')
COLOR_B = _param('color_b', 'Second colour', '#35D7FF', kind='color')
COLOR_C = _param('color_c', 'Third colour', '#FF4D94', kind='color')
BPM = _param('bpm', 'Beats per minute', 90, 30, 240)
IDLE_TIMEOUT = _param('idle_seconds', 'Idle dim delay (s)', 4, 1, 30)
DIRECTION = _param('direction', 'Direction', 'forward', kind='choice', choices=DIRECTIONS)

RANDOM_CYCLE_PARAMS = (
    _param('random_after_cycle', 'Random Colour After Cycle', False, kind='bool', group='random_cycle'),
    _param('random_color_mode', 'Colour selection mode', 'avoid_previous', kind='choice', choices=RANDOM_MODES, group='random_cycle'),
    _param('random_palette', 'User colour palette', ', '.join(DEFAULT_USER_PALETTE[:6]), kind='palette', group='random_cycle'),
    _param('random_transition', 'Cycle switch behaviour', 'smooth', kind='choice', choices=TRANSITION_MODES, group='random_cycle'),
    _param('random_transition_ms', 'Transition duration (ms)', 450, 100, 2000, step=50, group='random_cycle'),
    _param('random_min_intensity', 'Random vibrancy floor (%)', 80, 30, 100, step=5, group='random_cycle'),
    _param('avoid_consecutive_repeat', 'Avoid consecutive duplicates', True, kind='bool', group='random_cycle'),
)

AUTO_COLOR_HUE_STEPS = 12


# ------------------------------------------------------------------ A. Static (2)
STATIC_EFFECTS = [
    _effect(
        'static_solid',
        'Solid Static Colour',
        'Static',
        'Steady single-colour illumination at your chosen colour and brightness.',
        'static_solid',
        [_param('color_a', 'Static colour', '#815CFF', kind='color')],
        color_mode='single',
    ),
    _effect(
        'static_white_balance',
        'Balanced White Light',
        'Static',
        'Tunable studio white light smoothly adjustable from warm desk halogen to cool glacier ice.',
        'static_white_balance',
        [_param('temperature', 'Colour temperature (Warm -> Cool)', 45, 0, 100)],
        color_mode='single',
    ),
]

# ------------------------------------------------------------------ B. Breathing (4)
BREATHING_EFFECTS = [
    _effect(
        'sc_breathing',
        'Single-Colour Breathing',
        'Breathing',
        'Smooth single-colour inhale and exhale with configurable depth curve and minimum glow.',
        'sc_breathing',
        [SPEED, COLOR_A, MIN_LEVEL, _param('smoothness', 'Breath depth curve (%)', 40, 0, 100)],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'box_breathing',
        'Box & Hold Breathing',
        'Breathing',
        'Balanced inhale, peak hold, exhale, and rest stages with adjustable hold time.',
        'box_breathing',
        [SPEED, COLOR_A, MIN_LEVEL, _param('hold', 'Hold stage duration (%)', 25, 5, 40)],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'breath_dual',
        'Dual-Tone Breathing',
        'Breathing',
        'Alternates cleanly between Colour A and Colour B across each completed breath.',
        'breath_dual',
        [SPEED, _param('color_a', 'Colour A', '#815CFF', kind='color'), COLOR_B, MIN_LEVEL],
        color_mode='multi',
    ),
    _effect(
        'breath_crimson',
        'Ember Glow Breathing',
        'Breathing',
        'Smoldering burgundy darkening and flaring into warm molten amber.',
        'breath_crimson',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
]

# ------------------------------------------------------------------ C. Pulse (7)
PULSE_EFFECTS = [
    _effect(
        'sc_pulse',
        'Single-Colour Pulse',
        'Pulse',
        'Rhythmic single-colour pulse tunable from soft silky glow to sharp punchy flash.',
        'sc_pulse',
        [SPEED, COLOR_A, MIN_LEVEL, _param('sharpness', 'Pulse sharpness (%)', 55, 0, 100)],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'pulse_double',
        'Double Pulse',
        'Pulse',
        'Twin smooth single-colour bursts followed by a calm recovery rest.',
        'pulse_double',
        [SPEED, COLOR_A, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'triple_pulse',
        'Triple Pulse',
        'Pulse',
        'Three shaped luminous bursts per cycle followed by an extended pause.',
        'triple_pulse',
        [SPEED, COLOR_A, INTENSITY, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'sc_heartbeat',
        'Single-Colour Heartbeat',
        'Pulse',
        'Organic double-beat lub-dub cardiac curve in one crisp colour.',
        'sc_heartbeat',
        [SPEED, COLOR_A, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'double_heartbeat',
        'Dual-Colour Heartbeat',
        'Pulse',
        'Two-beat cardiac pulse contrasting primary and secondary accent colours.',
        'double_heartbeat',
        [SPEED, COLOR_A, COLOR_B, MIN_LEVEL],
        color_mode='multi',
    ),
    _effect(
        'rhythmic_fade',
        'Rhythmic BPM Fade',
        'Pulse',
        'Tempo-locked smooth cosine pulse driven by exact beats per minute.',
        'rhythmic_fade',
        [BPM, COLOR_A, INTENSITY],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'metronome',
        'Metronome Beat',
        'Pulse',
        'Precision musical beat flash with selectable single or subdivided double click.',
        'metronome',
        [BPM, _param('color_a', 'Beat colour', '#57A6FF', kind='color'), _param('beats', 'Beat pattern', 'single', kind='choice', choices=BEAT_COUNTS)],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
]

# ------------------------------------------------------------------ D. Wave (4)
WAVE_EFFECTS = [
    _effect(
        'sc_wave',
        'Single-Colour Wave',
        'Wave',
        'Harmonic single-hue luminance wave with selectable harmonic tide or surging crest shape.',
        'sc_wave',
        [SPEED, COLOR_A, INTENSITY, _param('wave_shape', 'Wave profile', 'harmonic', kind='choice', choices=WAVE_SHAPES)],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'wave_gradient',
        'Silk Gradient Wave',
        'Wave',
        'Interwoven brightness crest gliding between Colour A and Colour B.',
        'wave_gradient',
        [SPEED, _param('color_a', 'Crest colour A', '#815CFF', kind='color'), COLOR_B, INTENSITY, DIRECTION],
        color_mode='multi',
    ),
    _effect(
        'wave_cyber',
        'Cyberpunk Swell',
        'Wave',
        'Electric magenta, violet and cyan wave with high-contrast shimmer.',
        'wave_cyber',
        [SPEED, INTENSITY, DIRECTION],
        color_mode='multi',
    ),
    _effect(
        'wave_reverse_pulse',
        'Ember Horizon Wave',
        'Wave',
        'Warm gold, coral and plum horizon wave flowing smoothly across direction modes.',
        'wave_reverse_pulse',
        [SPEED, INTENSITY, _param('direction', 'Direction', 'reverse', kind='choice', choices=DIRECTIONS)],
        color_mode='multi',
    ),
]

# ------------------------------------------------------------------ E. Rainbow (5)
RAINBOW_EFFECTS = [
    _effect(
        'rainbow_cycle',
        'Rainbow Cycle',
        'Rainbow',
        'Continuous full-spectrum rotation with configurable saturation (vivid to pastel) and direction.',
        'rainbow_cycle',
        [SPEED, _param('saturation', 'Saturation', 100, 15, 100), DIRECTION],
        color_mode='multi',
    ),
    _effect(
        'rainbow_wave',
        'Rainbow Swell Wave',
        'Rainbow',
        'Full rainbow hue rotation modulated by a gentle luminance swell.',
        'rainbow_wave',
        [SPEED, INTENSITY, DIRECTION],
        color_mode='multi',
    ),
    _effect(
        'rainbow_breathe',
        'Spectrum Breathing',
        'Rainbow',
        'Breathes smoothly in and out while stepping cleanly to a fresh spectrum hue per breath.',
        'rainbow_breathe',
        [SPEED, MIN_LEVEL, _param('hue_step', 'Hue shift per breath (°)', 50, 15, 180)],
        color_mode='multi',
    ),
    _effect(
        'rainbow_pulse',
        'Rainbow Pulse',
        'Rainbow',
        'Rhythmic spectrum pulses stepping vividly through rainbow hues.',
        'rainbow_pulse',
        [SPEED, MIN_LEVEL],
        color_mode='multi',
    ),
    _effect(
        'spectrum_drift',
        'Spectrum Arc Drift',
        'Rainbow',
        'Reversing pendulum drift gliding back and forth across a configurable hue arc.',
        'spectrum_drift',
        [SPEED, _param('range', 'Hue range (°)', 120, 15, 180)],
        color_mode='multi',
    ),
]

# ------------------------------------------------------------------ F. Gradient (6)
GRADIENT_EFFECTS = [
    _effect(
        'two_colour_fade',
        'Two-Colour Fade',
        'Gradient',
        'Silky seamless blend rocking between Colour A and Colour B.',
        'two_colour_fade',
        [SPEED, _param('color_a', 'Colour A', '#815CFF', kind='color'), _param('color_b', 'Colour B', '#35D7FF', kind='color')],
        color_mode='multi',
    ),
    _effect(
        'three_colour_fade',
        'Three-Colour Fade',
        'Gradient',
        'Three-stop custom studio gradient flowing in a seamless loop (classic RGB by default).',
        'three_colour_fade',
        [SPEED, _param('color_a', 'Colour A', '#FF3030', kind='color'), _param('color_b', 'Colour B', '#30FF70', kind='color'), _param('color_c', 'Colour C', '#3070FF', kind='color')],
        color_mode='multi',
    ),
    _effect(
        'sunset_transition',
        'Sunset Gradient',
        'Gradient',
        'Warm golden dusk gliding through ember orange and plum with optional twilight dip.',
        'sunset_transition',
        [SPEED, _param('pulse_depth', 'Twilight breathing dip (%)', 15, 0, 75)],
        color_mode='multi',
    ),
    _effect(
        'grad_static_blend',
        'Balanced Gradient Mix',
        'Gradient',
        'Holds a precision static colour blend between Colour A and Colour B.',
        'grad_static_blend',
        [_param('color_a', 'Colour A', '#815CFF', kind='color'), COLOR_B, _param('mix', 'Blend ratio (%)', 50, 0, 100)],
        color_mode='multi',
    ),
    _effect(
        'grad_prism_sweep',
        'Prism Jewel Sweep',
        'Gradient',
        'Ruby, amber, emerald, sapphire and amethyst gem-tone smooth sweep.',
        'grad_prism_sweep',
        [SPEED],
        color_mode='multi',
    ),
    _effect(
        'random_smooth',
        'Random Palette Morph',
        'Gradient',
        'Non-repeating organic morphs across selectable mood palettes (Spectrum, Pastel, Warm, Cool, Neon).',
        'random_smooth',
        [SPEED, INTENSITY, _param('mood', 'Palette mood', 'spectrum', kind='choice', choices=RANDOM_MOODS)],
        color_mode='multi',
    ),
]

# ------------------------------------------------------------------ G. Reactive (4)
REACTIVE_EFFECTS = [
    _effect(
        'reactive_type_glow',
        'Typing Reactive Glow',
        'Reactive',
        'Zone-wide reactive lighting: flares to bright Colour on keypresses and fades smoothly when idle.',
        'reactive_type_glow',
        [COLOR_A, MIN_LEVEL, IDLE_TIMEOUT],
        color_mode='single',
    ),
    _effect(
        'reactive_type_pulse',
        'Keystroke Flash Decay',
        'Reactive',
        'Fires a clean luminous decay pulse across the keyboard when keystrokes are detected.',
        'reactive_type_pulse',
        [SPEED, COLOR_A, MIN_LEVEL],
        color_mode='single',
    ),
    _effect(
        'reactive_cadence_heat',
        'Typing Cadence Heat',
        'Reactive',
        'Shifts hue dynamically from cool indigo at rest to magenta and amber as typing speed climbs.',
        'reactive_cadence_heat',
        [INTENSITY, MIN_LEVEL],
        color_mode='multi',
    ),
    _effect(
        'reactive_activity_fade',
        'Activity Presence Dimmer',
        'Reactive',
        'Maintains full backlight while typing or moving mouse; gently dims after idle timeout.',
        'reactive_activity_fade',
        [COLOR_A, IDLE_TIMEOUT, MIN_LEVEL],
        color_mode='single',
    ),
]

# ------------------------------------------------------------------ H. Animation (8)
ANIMATION_EFFECTS = [
    _effect(
        'strobe',
        'Safety-Limited Strobe',
        'Animation',
        'Crisp single-colour strobe hardware-capped at a safe 2 Hz rate.',
        'strobe',
        [SPEED, _param('color_a', 'Flash colour', '#FFFFFF', kind='color')],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'anim_double_flash',
        'Double Strobe Beacon',
        'Animation',
        'Twin tight strobe bursts followed by calm minimum glow recovery.',
        'anim_double_flash',
        [SPEED, COLOR_A, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'anim_alternating',
        'Alternating Colour Snap',
        'Animation',
        'Crisp alternating switch with fast micro-ramps between Colour A and Colour B.',
        'anim_alternating',
        [SPEED, _param('color_a', 'Colour A', '#FF2D55', kind='color'), COLOR_B],
        color_mode='multi',
    ),
    _effect(
        'anim_colour_chase',
        'Tri-Colour Chase',
        'Animation',
        'Rhythmic three-step sequential accent pattern across A -> B -> C.',
        'anim_colour_chase',
        [SPEED, COLOR_A, COLOR_B, COLOR_C],
        color_mode='multi',
    ),
    _effect(
        'anim_rainbow_strobe',
        'Rainbow Strobe',
        'Animation',
        'Safety-limited strobe stepping cleanly around the rainbow wheel.',
        'anim_rainbow_strobe',
        [SPEED],
        color_mode='multi',
    ),
    _effect(
        'anim_multi_flash',
        'Multi-Colour Spark Flash',
        'Animation',
        'Energetic randomized vivid colour flashes with zero consecutive repeats.',
        'anim_multi_flash',
        [SPEED],
        color_mode='multi',
    ),
    _effect(
        'anim_random_pop',
        'Randomized Cadence Flash',
        'Animation',
        'Single-colour glint bursts with irregular organic timing.',
        'anim_random_pop',
        [SPEED, COLOR_A, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'sos',
        'SOS Signal',
        'Animation',
        'Standard Morse SOS optical beacon in your chosen signal colour.',
        'sos',
        [SPEED, _param('color_a', 'Signal colour', '#FF3030', kind='color')],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
]

# ------------------------------------------------------------------ I. Single Colour (2)
SINGLE_COLOUR_EFFECTS = [
    _effect(
        'sc_shimmer',
        'Single-Colour Shimmer',
        'Single Colour',
        'Organic starlight brightness shimmer preserving your chosen hue above a minimum floor.',
        'sc_shimmer',
        [SPEED, COLOR_A, INTENSITY, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'sc_alternating_dim',
        'Contrast Plateau Step',
        'Single Colour',
        'Steps rhythmically between full peak and subtle night glow in one colour.',
        'sc_alternating_dim',
        [SPEED, COLOR_A, MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
]

# ------------------------------------------------------------------ J. Atmosphere (9)
ATMOSPHERE_EFFECTS = [
    _effect(
        'candlelight',
        'Candlelight & Fireplace',
        'Atmosphere',
        'Organic warm amber glow adjustable from tranquil bedside candle to crackling fireplace embers.',
        'candlelight',
        [SPEED, _param('intensity', 'Flame intensity', 120, 0, 500)],
        color_mode='single',
    ),
    _effect(
        'ocean_mood',
        'Ocean Mood',
        'Atmosphere',
        'Calming azure-to-aquamarine harmonic swell with tunable tidal depth.',
        'ocean_mood',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
    _effect(
        'aurora',
        'Polar Aurora',
        'Atmosphere',
        'Shimmering emerald, cyan, cobalt and violet solar wind ribbon.',
        'aurora',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
    _effect(
        'lava_glow',
        'Molten Lava',
        'Atmosphere',
        'Smoldering obsidian crimson swelling seamlessly into molten gold.',
        'lava_glow',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
    _effect(
        'moonlight',
        'Moonlight',
        'Atmosphere',
        'Serene cool glow with gentle lunar tides and optional tint colour.',
        'moonlight',
        [SPEED, _param('color_a', 'Tint colour', '#AFC6FF', kind='color'), MIN_LEVEL],
        auto_cycle_target='color_a',
        color_mode='single',
    ),
    _effect(
        'sunrise',
        'Daybreak Sunrise',
        'Atmosphere',
        'Slow nocturnal indigo rising into rose dawn and sunlit cream.',
        'sunrise',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
    _effect(
        'arctic_ice',
        'Arctic Frost',
        'Atmosphere',
        'Glacial frost sapphire drifting cleanly into crisp ice white and back.',
        'arctic_ice',
        [SPEED],
        color_mode='multi',
    ),
    _effect(
        'forest_mood',
        'Emerald Forest',
        'Atmosphere',
        'Dappled pine, fern and sunlit canopy greens in a continuous organic loop.',
        'forest_mood',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
    _effect(
        'eclipse',
        'Solar Eclipse',
        'Atmosphere',
        'Darkening umbra crowned by a smooth warm amber corona flare.',
        'eclipse',
        [SPEED, INTENSITY],
        color_mode='multi',
    ),
]

# ------------------------------------------------------------------ K. Native CLEVO Firmware Modes (9)
NATIVE_EFFECTS = [
    _effect('breathe', 'Breathe', 'Native CLEVO', 'Hardware firmware breathing mode via CLEVO controller.', 'native_breathe', [SPEED, _param('once', 'Play once', False, kind='bool')], 'native', color_mode='single'),
    _effect('freshbreathe', 'Fresh Breathe', 'Native CLEVO', 'Hardware cool-toned breathing mode via CLEVO controller.', 'native_breathe', [SPEED], 'native', color_mode='single'),
    _effect('colourtransform', 'Colour Transform', 'Native CLEVO', 'Hardware smooth spectrum transformation mode.', 'native_transform', [SPEED], 'native', color_mode='multi'),
    _effect('blink', 'Pulsating Blink', 'Native CLEVO', 'Hardware pulsating blink mode.', 'native_pulse', [SPEED, _param('once', 'Play once', False, kind='bool')], 'native', color_mode='single'),
    _effect('heartbeat', 'Heartbeat', 'Native CLEVO', 'Hardware double-pulse heartbeat mode.', 'native_heartbeat', [SPEED], 'native', color_mode='single'),
    _effect('sakuratransform', 'Sakura Transform', 'Native CLEVO', 'Hardware pink blossom colour transform.', 'native_transform', [SPEED], 'native', color_mode='multi'),
    _effect('pinkbreathe', 'Pink Breathe', 'Native CLEVO', 'Hardware blossom pink breathing mode.', 'native_breathe', [SPEED], 'native', color_mode='single'),
    _effect('sunsetbreathe', 'Sunset Breathe', 'Native CLEVO', 'Hardware warm amber breathing mode.', 'native_breathe', [SPEED], 'native', color_mode='single'),
    _effect('sakurasunset', 'Sakura Sunset', 'Native CLEVO', 'Hardware blossom-to-sunset firmware sequence.', 'native_transform', [SPEED], 'native', color_mode='multi'),
]

# Mapping from consolidated legacy effect IDs -> (canonical_id, default_param_overrides)
LEGACY_EFFECT_ALIASES = {
    'static_warm_white': ('static_white_balance', {'temperature': 12}),
    'static_cool_ice': ('static_white_balance', {'temperature': 85}),
    'static_dimmed': ('static_solid', {}),
    'deep_breathing': ('sc_breathing', {'smoothness': 80}),
    'sc_fade': ('box_breathing', {'hold': 15}),
    'breath_multi': ('rainbow_breathe', {'hue_step': 75}),
    'breath_slow_ocean': ('ocean_mood', {}),
    'soft_pulse': ('sc_pulse', {'sharpness': 10}),
    'sharp_pulse': ('sc_pulse', {'sharpness': 90}),
    'irregular_heartbeat': ('triple_pulse', {}),
    'double_metronome': ('metronome', {'beats': 'double'}),
    'wave_moving': ('sc_wave', {'wave_shape': 'surge'}),
    'wave_colour_shift': ('rainbow_wave', {}),
    'wave_ocean_swell': ('ocean_mood', {}),
    'reverse_rainbow': ('rainbow_cycle', {'direction': 'reverse'}),
    'pastel_spectrum': ('rainbow_cycle', {'saturation': 45}),
    'rgb_cycle': ('three_colour_fade', {}),
    'grad_aurora_drift': ('aurora', {}),
    'grad_pastel_clouds': ('random_smooth', {'mood': 'pastel'}),
    'random_pastel': ('random_smooth', {'mood': 'pastel'}),
    'random_warm': ('random_smooth', {'mood': 'warm'}),
    'random_cool': ('random_smooth', {'mood': 'cool'}),
    'random_neon': ('random_smooth', {'mood': 'neon'}),
    'anim_single_flash': ('sc_pulse', {'sharpness': 92}),
    'neon_city': ('wave_cyber', {}),
    'sc_slow_glow': ('sc_breathing', {'minimum': 25, 'smoothness': 25}),
    'sc_fade_in_out': ('sc_breathing', {'minimum': 0, 'smoothness': 38}),
    'random_brightness': ('sc_shimmer', {'intensity': 140}),
    'fire_flicker': ('candlelight', {'intensity': 280}),
    'deep_sea': ('ocean_mood', {'intensity': 240}),
    'sunset_breathe': ('sunset_transition', {'pulse_depth': 55}),
}

EFFECTS = tuple(
    STATIC_EFFECTS
    + BREATHING_EFFECTS
    + PULSE_EFFECTS
    + WAVE_EFFECTS
    + RAINBOW_EFFECTS
    + GRADIENT_EFFECTS
    + REACTIVE_EFFECTS
    + ANIMATION_EFFECTS
    + SINGLE_COLOUR_EFFECTS
    + ATMOSPHERE_EFFECTS
    + NATIVE_EFFECTS
)

for _item in EFFECTS:
    if _item['supports_random_cycle']:
        for _rp in RANDOM_CYCLE_PARAMS:
            _item['parameters'].append(dict(_rp))
    _item['_search_blob'] = (
        f"{_item['name']} {_item['category']} {_item['description']} "
        f"{'single colour single-colour' if _item.get('color_mode') == 'single' else 'multi colour multi-colour'} "
        f"{'native hardware' if _item.get('execution') == 'native' else 'software'}"
    ).lower()

_EFFECT_BY_ID = {effect['id']: effect for effect in EFFECTS}


def resolve_legacy_effect(effect_id, params=None):
    """Map removed/consolidated legacy effect IDs to their canonical effect + parameter defaults on config load."""
    if effect_id in _EFFECT_BY_ID:
        return effect_id, dict(params or {})
    alias = LEGACY_EFFECT_ALIASES.get(effect_id)
    if alias:
        target_id, extra = alias
        merged = dict(extra)
        if isinstance(params, dict):
            merged.update(params)
        return target_id, merged
    return None, dict(params or {})


def parse_hex(value):
    if not isinstance(value, str) or not HEX_RE.match(value.strip()):
        raise ValueError('Colour must be a six-digit HEX value.')
    value = value.strip().lstrip('#')
    return tuple(int(value[i:(i + 2)], 16) for i in (0, 2, 4))


def hsv_to_rgb(hsv):
    return tuple(int(round(c * 255)) for c in colorsys.hsv_to_rgb(*hsv))


def interpolate(a, b, amount, curve='smoothstep'):
    t = max(0.0, min(1.0, float(amount)))
    if curve == 'ease_in':
        t = t * t
    elif curve == 'ease_out':
        t = 1 - ((1 - t) * (1 - t))
    elif curve in ('ease_in_out', 'smoothstep'):
        t = (t * t) * (3 - (2 * t))
    elif curve == 'sine':
        t = (1 - math.cos(math.pi * t)) / 2
    elif curve == 'exponential':
        t = 0 if t <= 0 else (2 ** ((10 * t) - 10))
    return tuple(x + ((y - x) * t) for x, y in zip(a, b))


def ui_speed_to_engine(value):
    """Map UI speed 1–1000 to engine 1–250, anchoring UI 100 at legacy 350."""
    value = max(1, min(1000, int(round(float(value)))))
    legacy_speed = (1 + (((value - 1) * 349) / 99)) if value <= 100 else (350 + (((value - 100) * 650) / 900))
    return max(1, min(250, int(round(1 + (((legacy_speed - 1) * 249) / 999)))))


def effect_cycle_seconds(effect_id, params):
    """Return one exact repeat period (seconds) for an effect, synced to phase boundaries."""
    speed = ui_speed_to_engine(params.get('speed', 100))
    if effect_id in ('metronome', 'rhythmic_fade'):
        return 60.0 / max(30, min(240, int(params.get('bpm', 90))))
    if effect_id in ('strobe', 'anim_rainbow_strobe'):
        hz = min(ENGINE_DEFAULTS['flash_limit_hz'], max(0.25, speed / 100.0))
        return 1.0 / (2.0 * hz)
    if effect_id == 'anim_double_flash':
        return 1.0 / max(0.25, speed / 140.0)
    if effect_id == 'anim_random_pop':
        return 180.0 / speed
    if effect_id == 'sos':
        unit = max(0.06, 18.0 / speed)
        return 29.0 * unit
    phase_cycle = 600.0 / speed
    if effect_id == 'box_breathing':
        return phase_cycle * 4.0
    if effect_id == 'triple_pulse':
        return phase_cycle * 0.5
    return phase_cycle


def auto_cycle_color(source_color, completed_cycles):
    """Legacy deterministic hue-step helper kept for compatibility."""
    source = parse_hex(source_color)
    hue, saturation, value = colorsys.rgb_to_hsv(*(ch / 255.0 for ch in source))
    cycle = max(0, int(completed_cycles))
    if cycle == 0:
        return '#%02X%02X%02X' % source
    hue = (hue + ((cycle % AUTO_COLOR_HUE_STEPS) / AUTO_COLOR_HUE_STEPS)) % 1.0
    saturation = max(0.92, saturation)
    value = max(0.95, value)
    rgb = colorsys.hsv_to_rgb(hue, saturation, value)
    return '#%02X%02X%02X' % tuple(int(round(ch * 255)) for ch in rgb)


def _speed_phase(t, params, cycle=6.0):
    speed = ui_speed_to_engine(params.get('speed', 100))
    return (max(0.0, t) * speed / 100.0) / cycle


def _pulse(p):
    return 0.5 - (0.5 * math.cos(2.0 * math.pi * p))


def _ease(t):
    t = max(0.0, min(1.0, float(t)))
    return (t * t) * (3.0 - (2.0 * t))


def _pick_palette(palette, p, curve='smoothstep'):
    p = p % 1.0
    pos = p * (len(palette) - 1)
    idx = min(len(palette) - 2, int(pos))
    return interpolate(palette[idx], palette[idx + 1], pos - idx, curve)


def _algorithm(effect, t, base, params, engine, seed, reactive_state=None):
    key = effect['algorithm']
    speed = ui_speed_to_engine(params.get('speed', 100))
    phase = _speed_phase(t, params)
    p = phase % 1.0
    intensity = max(0, min(500, int(params.get('intensity', 100)))) / 500.0
    minimum = max(0, min(90, int(params.get('minimum', 12)))) / 100.0
    rev = str(params.get('direction', 'forward')) == 'reverse'
    dp = (1.0 - p) % 1.0 if rev else p

    def primary_rgb():
        if 'color_a' in params:
            try:
                return parse_hex(params['color_a'])
            except Exception:
                pass
        return base

    # ---- A. Static
    if key == 'static_solid':
        return primary_rgb()
    if key == 'static_white_balance':
        temp = max(0, min(100, int(params.get('temperature', 45)))) / 100.0
        if temp <= 0.5:
            return interpolate((255, 198, 132), (255, 250, 244), temp / 0.5)
        return interpolate((255, 250, 244), (140, 224, 255), (temp - 0.5) / 0.5)

    # ---- B. Breathing
    if key == 'sc_breathing':
        rgb = primary_rgb()
        smoothness = max(0, min(100, int(params.get('smoothness', 40)))) / 100.0
        exp = 1.0 + (1.5 * smoothness)
        level = minimum + ((1.0 - minimum) * (_pulse(p) ** exp))
        return tuple(c * level for c in rgb)
    if key == 'box_breathing':
        rgb = primary_rgb()
        hold = max(5, min(40, int(params.get('hold', 25)))) / 100.0
        ramp = (1.0 - (2.0 * hold)) / 2.0
        q = (phase * 0.25) % 1.0
        if q < ramp:
            amt = _ease(q / max(0.01, ramp))
        elif q < ramp + hold:
            amt = 1.0
        elif q < ramp + hold + ramp:
            amt = 1.0 - _ease((q - ramp - hold) / max(0.01, ramp))
        else:
            amt = 0.0
        level = minimum + ((1.0 - minimum) * amt)
        return tuple(c * level for c in rgb)
    if key in ('native_breathe', 'moonlight'):
        rgb = primary_rgb()
        if key == 'moonlight':
            level = minimum + ((1.0 - minimum) * (0.5 + 0.5 * math.sin(2.0 * math.pi * p)))
            return tuple(c * level for c in rgb)
        curve = _pulse(p)
        level = 0.15 + (0.85 * curve)
        eid = effect['id']
        if eid == 'freshbreathe' and rgb == (129, 92, 255):
            rgb = (90, 215, 255)
        elif eid == 'pinkbreathe' and rgb == (129, 92, 255):
            rgb = (255, 118, 184)
        elif eid == 'sunsetbreathe' and rgb == (129, 92, 255):
            rgb = (255, 138, 62)
        return tuple(c * level for c in rgb)
    if key == 'breath_dual':
        ca = primary_rgb()
        cb = parse_hex(params.get('color_b', '#35D7FF'))
        cycle_idx = int(phase)
        rgb = ca if (cycle_idx % 2 == 0) else cb
        level = minimum + ((1.0 - minimum) * (_pulse(p) ** 1.25))
        return tuple(c * level for c in rgb)
    if key == 'breath_crimson':
        rgb = interpolate((110, 8, 22), (255, 132, 32), _pulse(p))
        level = 0.22 + (0.78 * min(1.0, 0.5 + intensity) * _pulse(p))
        return tuple(c * level for c in rgb)

    # ---- C. Pulse & Heartbeat
    if key == 'sc_pulse':
        sharpness = max(0, min(100, int(params.get('sharpness', 55)))) / 100.0
        rise_end = 0.36 - (0.28 * sharpness)
        decay_span = 0.72 - (0.48 * sharpness)
        if p < rise_end:
            env = _ease(p / max(0.02, rise_end))
        else:
            tail = max(0.0, 1.0 - ((p - rise_end) / max(0.10, decay_span)))
            env = tail ** (1.2 + 1.4 * sharpness)
        level = minimum + ((1.0 - minimum) * env)
        return tuple(c * level for c in primary_rgb())
    if key == 'pulse_double':
        rgb = primary_rgb()
        level = minimum
        for start, width, peak in ((0.00, 0.16, 1.0), (0.22, 0.16, 1.0)):
            if start <= p < start + width:
                amt = math.sin(math.pi * (p - start) / width)
                level = max(level, minimum + (peak - minimum) * amt)
        return tuple(c * level for c in rgb)
    if key == 'triple_pulse':
        q = (phase * 2.0) % 1.0
        level = minimum
        for lo, hi in ((0.0, 0.11), (0.16, 0.27), (0.32, 0.43)):
            if lo <= q < hi:
                amt = math.sin(math.pi * (q - lo) / (hi - lo))
                level = max(level, minimum + ((1.0 - minimum) * (amt ** 0.75)))
                break
        return tuple(c * level for c in primary_rgb())
    if key in ('sc_heartbeat', 'native_heartbeat'):
        floor = minimum if key == 'sc_heartbeat' else 0.12
        level = floor
        for lo, hi, peak in ((0.0, 0.13, 1.0), (0.18, 0.33, 0.76)):
            if lo <= p < hi:
                amt = math.sin(math.pi * (p - lo) / (hi - lo))
                level = max(level, floor + (peak - floor) * amt)
                break
        return tuple(c * level for c in primary_rgb())
    if key == 'double_heartbeat':
        ca = primary_rgb()
        cb = parse_hex(params.get('color_b', '#FF3878'))
        if 0.0 <= p < 0.13:
            amt = math.sin(math.pi * p / 0.13)
            scale = minimum + ((1.0 - minimum) * amt)
            return tuple(c * scale for c in ca)
        if 0.18 <= p < 0.33:
            amt = math.sin(math.pi * (p - 0.18) / 0.15)
            return interpolate(tuple(c * minimum for c in ca), cb, amt, 'sine')
        return tuple(c * minimum for c in ca)
    if key == 'rhythmic_fade':
        phase_bpm = (t * max(30, int(params.get('bpm', 90))) / 60.0) % 1.0
        depth = max(0.15, min(1.0, intensity * 2.2))
        level = (1.0 - depth) + (depth * _pulse(phase_bpm))
        return tuple(c * level for c in primary_rgb())
    if key == 'metronome':
        beat = (t * max(30, int(params.get('bpm', 90))) / 60.0) % 1.0
        double_mode = str(params.get('beats', 'single')) == 'double'
        if double_mode:
            on = (beat < 0.08) or (0.16 <= beat < 0.24)
        else:
            on = beat < 0.09
        level = 1.0 if on else 0.09
        return tuple(c * level for c in primary_rgb())

    # ---- D. Wave
    if key == 'sc_wave':
        if str(params.get('wave_shape', 'harmonic')) == 'surge':
            crest = ((1.0 - math.cos(2.0 * math.pi * p)) / 2.0) ** 1.7
            sub = 0.20 * max(0.0, math.sin(2.0 * math.pi * p))
            wave = min(1.0, crest + sub)
        else:
            wave = 0.5 + (0.35 * math.sin(2.0 * math.pi * p)) + (0.15 * math.sin(4.0 * math.pi * p + 0.7))
        depth = 0.35 + (0.65 * min(1.0, intensity * 2.5))
        level = (1.0 - depth) + (depth * max(0.0, min(1.0, wave)))
        return tuple(c * level for c in primary_rgb())
    if key == 'wave_gradient':
        ca = primary_rgb()
        cb = parse_hex(params.get('color_b', '#35D7FF'))
        col = interpolate(ca, cb, _pulse(dp))
        level = 0.35 + (0.65 * _pulse((dp * 2.0) % 1.0))
        return tuple(c * level for c in col)
    if key == 'wave_cyber':
        col = _pick_palette([(255, 24, 156), (128, 56, 255), (0, 224, 255), (255, 24, 156)], dp)
        level = 0.45 + (0.55 * _pulse((dp * 2.0) % 1.0))
        return tuple(c * level for c in col)
    if key == 'wave_reverse_pulse':
        col = _pick_palette([(255, 196, 68), (255, 86, 94), (176, 36, 134), (255, 196, 68)], dp)
        level = 0.45 + (0.55 * _pulse(dp))
        return tuple(c * level for c in col)

    # ---- E. Rainbow
    if key == 'rainbow_cycle':
        sat = max(15, min(100, int(params.get('saturation', 100)))) / 100.0
        return hsv_to_rgb((dp, sat, 0.96))
    if key == 'rainbow_wave':
        amp = 0.45 + (0.55 * min(1.0, 0.45 + intensity * 1.4) * _pulse((dp * 2.0) % 1.0))
        return hsv_to_rgb((dp, 0.96, amp))
    if key == 'rainbow_breathe':
        cycle_idx = int(phase)
        step_frac = max(15, min(180, int(params.get('hue_step', 50)))) / 360.0
        h = (cycle_idx * step_frac) % 1.0
        level = minimum + ((1.0 - minimum) * _pulse(p))
        return hsv_to_rgb((h, 0.98, level))
    if key == 'rainbow_pulse':
        cycle_idx = int(phase * 2.0)
        q = (phase * 2.0) % 1.0
        h = (cycle_idx * 0.16) % 1.0
        level = minimum + ((1.0 - minimum) * max(0.0, 1.0 - (q / 0.55))) if q < 0.55 else minimum
        return hsv_to_rgb((h, 0.98, level))
    if key == 'spectrum_drift':
        hue_range = max(15, min(180, int(params.get('range', 120))))
        h = (0.5 + (0.5 * math.sin(2.0 * math.pi * p) * hue_range / 360.0)) % 1.0
        return hsv_to_rgb((h, 0.90, 0.92))

    # ---- F. Gradient
    if key == 'two_colour_fade':
        return interpolate(parse_hex(params.get('color_a', '#815CFF')), parse_hex(params.get('color_b', '#35D7FF')), _pulse(p))
    if key == 'three_colour_fade':
        stops = [
            parse_hex(params.get('color_a', '#FF3030')),
            parse_hex(params.get('color_b', '#30FF70')),
            parse_hex(params.get('color_c', '#3070FF')),
            parse_hex(params.get('color_a', '#FF3030')),
        ]
        return _pick_palette(stops, p)
    if key == 'sunset_transition':
        col = _pick_palette([(255, 218, 135), (255, 119, 81), (180, 58, 80), (67, 38, 91), (255, 218, 135)], p)
        dip = max(0, min(75, int(params.get('pulse_depth', 15)))) / 100.0
        level = (1.0 - dip) + (dip * _pulse(p))
        return tuple(c * level for c in col)
    if key == 'grad_static_blend':
        mix = max(0, min(100, int(params.get('mix', 50)))) / 100.0
        return interpolate(parse_hex(params.get('color_a', '#815CFF')), parse_hex(params.get('color_b', '#35D7FF')), mix)
    if key == 'grad_prism_sweep':
        return _pick_palette([(255, 42, 92), (255, 156, 36), (48, 232, 168), (58, 134, 255), (176, 62, 255), (255, 42, 92)], p)
    if key == 'random_smooth':
        mood = str(params.get('mood', 'spectrum'))
        rate = 1.0 if mood == 'spectrum' else 1.8
        slot = math.floor(phase * rate)
        frac = (phase * rate) % 1.0

        def sample_hsv(idx):
            rng = random.Random(seed + idx)
            if mood == 'neon':
                return rng.random(), 1.0, 0.96
            if mood == 'pastel':
                return rng.random(), 0.40 + (rng.random() * 0.16), 0.96
            if mood == 'warm':
                return rng.uniform(0.0, 0.15), 0.90, 0.96
            if mood == 'cool':
                return rng.uniform(0.48, 0.78), 0.84, 0.95
            sat_val = 0.55 + min(0.45, intensity * 0.45)
            return rng.random(), sat_val, 0.95

        h1, s1, v1 = sample_hsv(slot)
        h2, s2, v2 = sample_hsv(slot + 1)
        blend = _pulse(frac)
        delta = ((h2 - h1 + 0.5) % 1.0) - 0.5
        return hsv_to_rgb(((h1 + delta * blend) % 1.0, s1 + (s2 - s1) * blend, v1 + (v2 - v1) * blend))

    # ---- G. Reactive
    if key in ('reactive_type_glow', 'reactive_type_pulse', 'reactive_cadence_heat', 'reactive_activity_fade'):
        st = reactive_state or {'since_key': 0.2, 'since_any': 0.2, 'cadence': 0.25}
        since_key = float(st.get('since_key', 999.0))
        since_any = float(st.get('since_any', 999.0))
        cadence = float(st.get('cadence', 0.0))
        rgb = primary_rgb()
        if key == 'reactive_type_glow':
            hold = max(1.0, float(params.get('idle_seconds', 4)))
            amt = max(0.0, min(1.0, 1.0 - (since_any / (hold + 0.8))))
            level = minimum + ((1.0 - minimum) * _ease(amt))
            return tuple(c * level for c in rgb)
        if key == 'reactive_type_pulse':
            tau = max(0.35, 1.8 - (speed / 180.0))
            amt = math.exp(-since_key / tau) if since_key < 8.0 else 0.0
            level = minimum + ((1.0 - minimum) * min(1.0, amt))
            return tuple(c * level for c in rgb)
        if key == 'reactive_cadence_heat':
            heat = max(0.0, min(1.0, cadence * max(0.4, intensity * 2.2)))
            col = _pick_palette([(38, 108, 255), (146, 72, 255), (255, 52, 168), (255, 168, 36)], heat)
            level = minimum + ((1.0 - minimum) * (0.35 + 0.65 * heat))
            return tuple(c * level for c in col)
        if key == 'reactive_activity_fade':
            timeout = max(1.0, float(params.get('idle_seconds', 4)))
            if since_any <= timeout:
                level = 1.0
            else:
                fade = min(1.0, (since_any - timeout) / 1.5)
                level = 1.0 - ((1.0 - minimum) * _ease(fade))
            return tuple(c * level for c in rgb)

    # ---- H. Animation
    if key == 'strobe':
        hz = min(engine['flash_limit_hz'], max(0.25, speed / 100.0))
        on = ((t * hz * 2.0) % 1.0) < 0.30
        return primary_rgb() if on else (0, 0, 0)
    if key == 'anim_double_flash':
        rate = max(0.25, speed / 140.0)
        q = (t * rate) % 1.0
        on = (0.0 <= q < 0.10) or (0.18 <= q < 0.28)
        level = 1.0 if on else minimum
        return tuple(c * level for c in primary_rgb())
    if key == 'anim_alternating':
        ca = primary_rgb()
        cb = parse_hex(params.get('color_b', '#35D7FF'))
        q = (phase * 2.0) % 1.0
        if q < 0.42:
            return ca
        if q < 0.50:
            return interpolate(ca, cb, _ease((q - 0.42) / 0.08))
        if q < 0.92:
            return cb
        return interpolate(cb, ca, _ease((q - 0.92) / 0.08))
    if key == 'anim_colour_chase':
        stops = [
            primary_rgb(),
            parse_hex(params.get('color_b', '#35D7FF')),
            parse_hex(params.get('color_c', '#FF4D94')),
        ]
        slot = int(phase * 3.0) % 3
        sub = (phase * 3.0) % 1.0
        if sub < 0.72:
            return stops[slot]
        return interpolate(stops[slot], stops[(slot + 1) % 3], _ease((sub - 0.72) / 0.28))
    if key == 'anim_rainbow_strobe':
        hz = min(engine['flash_limit_hz'], max(0.25, speed / 100.0))
        step = int(t * hz * 2.0)
        on = ((t * hz * 2.0) % 1.0) < 0.35
        return hsv_to_rgb(((step * 0.13) % 1.0, 1.0, 1.0)) if on else (0, 0, 0)
    if key == 'anim_multi_flash':
        hz = min(engine['flash_limit_hz'], max(0.35, speed / 95.0))
        slot = int(t * hz * 2.0)
        q = (t * hz * 2.0) % 1.0
        h = ((random.Random(seed + slot).randint(0, 11) * 0.083) + 0.02) % 1.0
        return hsv_to_rgb((h, 1.0, 1.0)) if q < 0.42 else hsv_to_rgb((h, 1.0, 0.12))
    if key == 'anim_random_pop':
        pos = (t * speed) / 180.0
        slot = int(pos)
        q = pos % 1.0
        offset = random.Random(seed + slot).uniform(0.05, 0.78)
        on = offset <= q < (offset + 0.14)
        level = 1.0 if on else minimum
        return tuple(c * level for c in primary_rgb())
    if key == 'sos':
        pattern = '...---...'
        unit = max(0.06, 18.0 / speed)
        durations = [unit if x == '.' else (unit * 3) for x in pattern]
        gap = unit
        cycle = sum(durations) + (gap * (len(pattern) - 1)) + (unit * 6)
        x = t % cycle
        on = False
        for length in durations:
            if x < length:
                on = True
                break
            x -= length + gap
        return primary_rgb() if on else (0, 0, 0)

    # ---- I. Single Colour
    if key == 'sc_shimmer':
        shimmer_phase = (max(0.0, t) * 4.5 * speed) / 100.0
        slot = max(0, int(shimmer_phase))
        floor = max(minimum, min(0.85, 1.0 - min(0.75, 0.25 + intensity * 1.2)))
        cur_v = floor + ((1.0 - floor) * random.Random(seed + slot).random())
        nxt_v = floor + ((1.0 - floor) * random.Random(seed + slot + 1).random())
        level = cur_v + ((nxt_v - cur_v) * _ease(shimmer_phase - slot))
        return tuple(c * level for c in primary_rgb())
    if key == 'sc_alternating_dim':
        level = 1.0 if p < 0.5 else minimum
        return tuple(c * level for c in primary_rgb())

    # ---- J. Atmosphere (seamless cyclic endpoints!)
    if key == 'candlelight':
        liveliness = max(0.0, min(1.0, intensity))
        rate = 3.0 + (5.0 * liveliness)
        flicker_phase = (max(0.0, t) * rate * speed) / 100.0
        flicker_step = max(0, int(flicker_phase))
        base_warm = interpolate((255, 178, 82), (255, 122, 32), liveliness)
        low = 0.66 - (0.24 * liveliness)

        def flicker_level(step):
            return low + ((1.0 - low) * random.Random(seed + step).random())

        cur_l = flicker_level(flicker_step)
        nxt_l = flicker_level(flicker_step + 1)
        level = min(1.0, cur_l + ((nxt_l - cur_l) * _ease(flicker_phase - flicker_step)))
        return tuple(c * level for c in base_warm)
    if key == 'ocean_mood':
        hue = 0.53 + (0.09 * math.sin(2.0 * math.pi * p))
        depth = max(0.25, min(0.85, 0.35 + intensity * 0.7))
        val = min(1.0, (1.0 - depth) + (depth * _pulse(p)))
        return hsv_to_rgb((hue, 0.88, val))
    if key == 'aurora':
        hue = 0.36 + (0.18 * ((math.sin(2.0 * math.pi * p) + 1.0) / 2.0))
        val = min(1.0, 0.38 + (0.58 * min(1.5, intensity) * (0.5 + 0.5 * math.sin(4.0 * math.pi * p))))
        return hsv_to_rgb((hue, 0.78, val))
    if key == 'lava_glow':
        return _pick_palette([(52, 4, 10), (155, 20, 4), (255, 78, 8), (255, 180, 26), (52, 4, 10)], p)
    if key == 'sunrise':
        return _pick_palette([(18, 32, 82), (116, 79, 157), (255, 115, 104), (255, 210, 132), (255, 247, 214), (18, 32, 82)], p)
    if key == 'arctic_ice':
        return _pick_palette([(22, 84, 148), (72, 208, 242), (216, 250, 255), (72, 208, 242), (22, 84, 148)], p)
    if key == 'forest_mood':
        return _pick_palette([(7, 45, 28), (29, 113, 55), (121, 174, 70), (29, 113, 55), (7, 45, 28)], p)
    if key == 'eclipse':
        v = _pulse(p)
        corona = max(0.0, 1.0 - (abs(v - 0.82) * 8.0))
        return (int(9 + 230 * corona), int(8 + 102 * corona), int(25 + 12 * corona))

    # ---- K. Native CLEVO preview approximations
    if key == 'native_pulse':
        amt = math.sin(math.pi * p / 0.28) if p < 0.28 else 0.0
        return tuple(c * (0.14 + 0.86 * amt) for c in base)
    if key == 'native_transform':
        eid = effect['id']
        if eid == 'sakuratransform':
            return _pick_palette([(255, 146, 195), (255, 224, 238), (255, 92, 168), (255, 146, 195)], p)
        if eid == 'sakurasunset':
            return _pick_palette([(255, 132, 186), (255, 164, 76), (222, 68, 128), (255, 132, 186)], p)
        return hsv_to_rgb((p, 0.92, 0.96))

    return base


_EFFECT_BY_ID_MAP = _EFFECT_BY_ID


def registry():
    return [dict(item, parameters=[dict(p) for p in item['parameters']]) for item in EFFECTS]


def get_effect(effect_id):
    try:
        return _EFFECT_BY_ID[effect_id]
    except KeyError as exc:
        raise ValueError('Unknown effect: ' + str(effect_id)) from exc


def categories():
    seen = []
    for c in CATEGORY_ORDER:
        if any(e['category'] == c for e in EFFECTS):
            seen.append(c)
    for e in EFFECTS:
        if e['category'] not in seen:
            seen.append(e['category'])
    return seen


def category_counts():
    counts = {}
    for e in EFFECTS:
        counts[e['category']] = counts.get(e['category'], 0) + 1
    return counts


def default_parameters(effect_id):
    return {p['id']: p['default'] for p in get_effect(effect_id)['parameters']}


def validate_parameters(effect_id, values):
    result = default_parameters(effect_id)
    if not isinstance(values, dict):
        return result
    merged = dict(values)
    if merged.get('auto_color') is True and 'random_after_cycle' in result and 'random_after_cycle' not in merged:
        merged['random_after_cycle'] = True
        merged.setdefault('random_color_mode', 'avoid_previous')

    definitions = {p['id']: p for p in get_effect(effect_id)['parameters']}
    for key, value in merged.items():
        definition = definitions.get(key)
        if not definition:
            continue
        kind = definition['kind']
        try:
            if kind == 'number':
                value = int(round(float(value)))
                value = max(definition.get('min', 0), min(definition.get('max', 100), value))
            elif kind == 'bool':
                if not isinstance(value, bool):
                    continue
            elif kind == 'color':
                parse_hex(value)
                value = '#' + value.strip().lstrip('#').upper()
            elif kind == 'choice':
                valid = {k for k, _lbl in definition.get('choices', ())}
                if str(value) not in valid:
                    continue
                value = str(value)
            elif kind == 'palette':
                value = ', '.join(parse_palette_list(value))
            result[key] = value
        except (TypeError, ValueError, OverflowError):
            pass
    return result


def render_global(effect_id, elapsed, base_color='#815CFF', params=None, seed=1, reactive_state=None):
    effect = get_effect(effect_id)
    values = default_parameters(effect_id)
    if params:
        values.update(validate_parameters(effect_id, params))
    rgb = _algorithm(
        effect,
        max(0.0, float(elapsed)),
        parse_hex(base_color),
        values,
        ENGINE_DEFAULTS,
        int(seed),
        reactive_state=reactive_state,
    )
    return tuple(max(0, min(255, int(round(channel)))) for channel in rgb)
