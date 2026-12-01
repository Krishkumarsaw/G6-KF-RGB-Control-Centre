"""Pure single-zone effect definitions and RGB algorithms.
No UI, device, plugin or third-party framework code is included.
"""

import colorsys
import math
import random
import re
ENGINE_DEFAULTS = {'flash_limit_hz': 2}
HEX_RE = re.compile('^#?[0-9A-Fa-f]{6}$')

def _param(key, label, default, minimum=None, maximum=None, kind='number', step=1):
    item = {'id': key, 'label': label, 'kind': kind, 'default': default}
    if minimum is not None:
        item.update(min=minimum, max=maximum, step=step)
    return item

def _effect(key, name, category, description, algorithm, params=(), execution='software'):
    return {'id': key, 'name': name, 'category': category, 'description': description, 'algorithm': algorithm, 'execution': execution, 'parameters': list(params)}

SPEED = _param('speed', 'Animation speed', 100, 1, 1000)
INTENSITY = _param('intensity', 'Intensity', 100, 0, 500)
MIN_LEVEL = _param('minimum', 'Minimum level', 12, 0, 90)
SINGLE_COLOR = _param('color_a', 'Colour', '#815CFF', kind='color')
SINGLE_COLOUR_EFFECTS = [
    _effect('sc_breathing', 'Single Colour Breathing', 'Single-Colour', 'Smooth single-colour breathing between minimum level and full brightness.', 'sc_breathing', [SPEED, SINGLE_COLOR, MIN_LEVEL]),
    _effect('sc_pulse', 'Single Colour Pulse', 'Single-Colour', 'Crisp rhythmic pulse in one solid colour with smooth decay.', 'sc_pulse', [SPEED, SINGLE_COLOR, MIN_LEVEL]),
    _effect('sc_fade', 'Single Colour Fade', 'Single-Colour', 'Calm single-colour fade with gentle holds at peak and rest.', 'sc_fade', [SPEED, SINGLE_COLOR, MIN_LEVEL]),
    _effect('sc_wave', 'Single Colour Wave', 'Single-Colour', 'Flowing single-hue brightness wave across the keyboard.', 'sc_wave', [SPEED, SINGLE_COLOR, INTENSITY]),
    _effect('sc_slow_glow', 'Single Colour Slow Glow', 'Single-Colour', 'Deep, slow ambient glow hovering softly in one solid colour.', 'sc_slow_glow', [SPEED, SINGLE_COLOR, MIN_LEVEL]),
    _effect('sc_heartbeat', 'Single Colour Heartbeat', 'Single-Colour', 'Double-beat lub-dub brightness pulse in a single colour.', 'sc_heartbeat', [SPEED, SINGLE_COLOR, MIN_LEVEL]),
    _effect('sc_shimmer', 'Single Colour Shimmer', 'Single-Colour', 'Gentle organic brightness shimmer keeping a single solid hue.', 'sc_shimmer', [SPEED, SINGLE_COLOR, INTENSITY]),
]
NATIVE = [_effect('breathe', 'Breathe', 'Native CLEVO', 'Verified native breathing mode.', 'native_breathe', [SPEED, _param('once', 'Play once', False, kind='bool')], 'native'), _effect('freshbreathe', 'Fresh Breathe', 'Native CLEVO', 'Verified cool-toned breathing mode.', 'native_breathe', [SPEED], 'native'), _effect('colourtransform', 'Colour Transform', 'Native CLEVO', 'Verified smooth colour transformation.', 'native_transform', [SPEED], 'native'), _effect('blink', 'Pulsating Blink', 'Native CLEVO', 'Verified pulsing blink.', 'native_pulse', [SPEED, _param('once', 'Play once', False, kind='bool')], 'native'), _effect('heartbeat', 'Heartbeat', 'Native CLEVO', 'Verified repeating double pulse.', 'native_heartbeat', [SPEED], 'native'), _effect('sakuratransform', 'Sakura Transform', 'Native CLEVO', 'Verified pink blossom transform.', 'native_transform', [SPEED], 'native'), _effect('pinkbreathe', 'Pink Breathe', 'Native CLEVO', 'Verified pink breathing mode.', 'native_breathe', [SPEED], 'native'), _effect('sunsetbreathe', 'Sunset Breathe', 'Native CLEVO', 'Verified warm breathing mode.', 'native_breathe', [SPEED], 'native'), _effect('sakurasunset', 'Sakura Sunset', 'Native CLEVO', 'Verified blossom-to-sunset transition.', 'native_transform', [SPEED], 'native')]
SOFTWARE = [_effect('deep_breathing', 'Deep Breathing', 'Breathing', 'Slow, deep single-zone inhale and exhale.', 'deep_breathing', [SPEED, INTENSITY]), _effect('box_breathing', 'Box Breathing', 'Breathing', 'Equal rise, hold, fall, and rest stages.', 'box_breathing', [SPEED, MIN_LEVEL]), _effect('double_heartbeat', 'Double Heartbeat', 'Rhythm', 'Two distinct pulses followed by a longer rest.', 'double_heartbeat', [SPEED, INTENSITY]), _effect('soft_pulse', 'Soft Pulse', 'Breathing', 'Rounded sine pulse with adjustable depth.', 'soft_pulse', [SPEED, MIN_LEVEL]), _effect('sharp_pulse', 'Sharp Pulse', 'Pulse', 'Short bright pulse with a quick return.', 'sharp_pulse', [SPEED, INTENSITY]), _effect('rainbow_cycle', 'Rainbow Cycle', 'Spectrum', 'Continuous full-saturation hue rotation.', 'rainbow_cycle', [SPEED, _param('saturation', 'Saturation', 100, 0, 100)]), _effect('pastel_spectrum', 'Pastel Spectrum', 'Spectrum', 'Hue rotation with soft pastel saturation.', 'pastel_spectrum', [SPEED]), _effect('spectrum_drift', 'Spectrum Drift', 'Spectrum', 'Slow hue oscillation that reverses at each end.', 'spectrum_drift', [SPEED, _param('range', 'Hue range', 120, 15, 180)]), _effect('two_colour_fade', 'Two-Colour Fade', 'Transitions', 'Smooth circular blend between two chosen colours.', 'two_colour_fade', [SPEED, _param('color_a', 'Colour A', '#815CFF', kind='color'), _param('color_b', 'Colour B', '#35D7FF', kind='color')]), _effect('sunset_transition', 'Sunset Transition', 'Transitions', 'Cycles through warm dusk, ember, and dawn tones.', 'sunset_transition', [SPEED]), _effect('random_smooth', 'Random Smooth Fade', 'Random', 'Seeded, non-repeating smooth colour changes.', 'random_smooth', [SPEED, INTENSITY]), _effect('candlelight', 'Candlelight', 'Atmosphere', 'Low warm glow with gentle deterministic flicker.', 'candlelight', [SPEED, INTENSITY]), _effect('fire_flicker', 'Fire Flicker', 'Atmosphere', 'Amber and ember tones with sharper light variation.', 'fire_flicker', [SPEED, INTENSITY]), _effect('ocean_mood', 'Ocean Mood', 'Atmosphere', 'Blue-to-teal colour drift with slow breathing.', 'ocean_mood', [SPEED, INTENSITY]), _effect('aurora', 'Aurora', 'Atmosphere', 'Global green-to-cyan hue drift and soft brightness waves.', 'aurora', [SPEED, INTENSITY]), _effect('neon_city', 'Neon City', 'Atmosphere', 'Cycles a vivid magenta, blue, and cyan palette.', 'neon_city', [SPEED]), _effect('strobe', 'Safety-Limited Strobe', 'Pulse', 'Global on/off strobe capped by the engine safety limit.', 'strobe', [SPEED, _param('color_a', 'Flash colour', '#FFFFFF', kind='color')]), _effect('sos', 'SOS Signal', 'Rhythm', 'Repeats the standard short-short-short / long-long-long signal.', 'sos', [SPEED, _param('color_a', 'Signal colour', '#FF3030', kind='color')]), _effect('metronome', 'Metronome', 'Rhythm', 'One full-brightness beat per configured minute tempo.', 'metronome', [_param('bpm', 'Beats per minute', 90, 30, 240), _param('color_a', 'Beat colour', '#57A6FF', kind='color')]), _effect('random_pastel', 'Random Pastel', 'Random', 'Smoothly chooses seeded pastel colours without repeats.', 'random_pastel', [SPEED]), _effect('random_warm', 'Random Warm', 'Random', 'Smoothly chooses colours from a warm hue range.', 'random_warm', [SPEED]), _effect('random_cool', 'Random Cool', 'Random', 'Smoothly chooses colours from a cool hue range.', 'random_cool', [SPEED]), _effect('lava_glow', 'Lava Glow', 'Atmosphere', 'Dark red-to-orange glow with slow heat surges.', 'lava_glow', [SPEED, INTENSITY]), _effect('moonlight', 'Moonlight', 'Atmosphere', 'Cool silver-blue fade with a long rest period.', 'moonlight', [SPEED, MIN_LEVEL]), _effect('reverse_rainbow', 'Reverse Rainbow', 'Spectrum', 'Full-spectrum hue rotation in reverse order.', 'reverse_rainbow', [SPEED]), _effect('rgb_cycle', 'RGB Cycle', 'Spectrum', 'Smoothly blends red, green and blue in sequence.', 'rgb_cycle', [SPEED]), _effect('three_colour_fade', 'Three-Colour Fade', 'Transitions', 'Smoothly loops through three user-selected colours.', 'three_colour_fade', [SPEED, _param('color_a', 'Colour A', '#FF3030', kind='color'), _param('color_b', 'Colour B', '#30FF70', kind='color'), _param('color_c', 'Colour C', '#3070FF', kind='color')]), _effect('sunrise', 'Sunrise', 'Atmosphere', 'Moves through night blue, dawn rose, and warm daylight.', 'sunrise', [SPEED, INTENSITY]), _effect('deep_sea', 'Deep Sea', 'Atmosphere', 'Slow deep-blue movement with rare cyan highlights.', 'deep_sea', [SPEED, INTENSITY]), _effect('arctic_ice', 'Arctic Ice', 'Atmosphere', 'Cycles through glacial cyan and cold white.', 'arctic_ice', [SPEED]), _effect('forest_mood', 'Forest Mood', 'Atmosphere', 'Cycles through pine, leaf and moss green.', 'forest_mood', [SPEED, INTENSITY]), _effect('eclipse', 'Eclipse', 'Atmosphere', 'Slow darkening and brightening with an amber corona.', 'eclipse', [SPEED, INTENSITY]), _effect('irregular_heartbeat', 'Irregular Heartbeat', 'Rhythm', 'Uneven triple beat with changing rests.', 'irregular_heartbeat', [SPEED, INTENSITY]), _effect('triple_pulse', 'Triple Pulse', 'Pulse', 'Three short pulses followed by a long rest.', 'triple_pulse', [SPEED, INTENSITY]), _effect('random_neon', 'Random Neon', 'Random', 'Seeded smooth changes across vivid neon hues.', 'random_neon', [SPEED]), _effect('random_brightness', 'Random Brightness', 'Random', 'Keeps the chosen colour while changing its brightness.', 'random_brightness', [SPEED, MIN_LEVEL]), _effect('rhythmic_fade', 'Rhythmic Fade', 'Rhythm', 'A tempo-based smooth pulse with adjustable BPM.', 'rhythmic_fade', [_param('bpm', 'Beats per minute', 90, 30, 240), INTENSITY]), _effect('double_metronome', 'Double Metronome', 'Rhythm', 'Two short accents per beat with a quiet interval.', 'double_metronome', [_param('bpm', 'Beats per minute', 90, 30, 240), _param('color_a', 'Beat colour', '#57A6FF', kind='color')]), _effect('sunset_breathe', 'Sunset Breathing', 'Atmosphere', 'Breathes a warm sunset palette through a global brightness wave.', 'sunset_breathe', [SPEED, INTENSITY])]
AUTO_COLOR_BASE_EFFECTS = frozenset({'box_breathing', 'deep_breathing', 'double_heartbeat', 'irregular_heartbeat', 'moonlight', 'random_brightness', 'rhythmic_fade', 'sharp_pulse', 'soft_pulse', 'triple_pulse'})
AUTO_COLOR_INPUT_EFFECTS = frozenset({'double_metronome', 'metronome', 'sos', 'strobe'})
AUTO_COLOR_HUE_STEPS = 12
AUTO_COLOR_PARAMETER = _param('auto_color', 'Auto switch colour', False, kind='bool')

for _item in SOFTWARE:
    if _item['id'] in AUTO_COLOR_BASE_EFFECTS:
        _item['auto_color_target'] = 'base'
    elif _item['id'] in AUTO_COLOR_INPUT_EFFECTS:
        _item['auto_color_target'] = 'color_a'
    else:
        continue
    _item['parameters'].append(dict(AUTO_COLOR_PARAMETER))

def parse_hex(value):
    if (not isinstance(value, str) or not HEX_RE.match(value.strip())):
        raise ValueError('Colour must be a six-digit HEX value.')
    value = value.strip().lstrip('#')
    return tuple((int(value[i:(i + 2)], 16) for i in (0, 2, 4)))

def hsv_to_rgb(hsv):
    return tuple((int(round((c * 255))) for c in colorsys.hsv_to_rgb(*hsv)))

def interpolate(a, b, amount, curve='smoothstep'):
    t = max(0.0, min(1.0, float(amount)))
    if curve == 'ease_in':
        t = t * t
    elif curve == 'ease_out':
        t = (1 - ((1 - t) * (1 - t)))
    elif curve == 'ease_in_out':
        t = ((t * t) * (3 - (2 * t)))
    elif curve == 'smoothstep':
        t = ((t * t) * (3 - (2 * t)))
    elif curve == 'sine':
        t = ((1 - math.cos((math.pi * t))) / 2)
    elif curve == 'exponential':
        t = 0 if t <= 0 else (2 ** ((10 * t) - 10))
    return tuple(((x + ((y - x) * t)) for x, y in zip(a, b)))

def ui_speed_to_engine(value):
    """Map UI speed 1–1000 to engine 1–250, anchoring UI 100 at legacy 350."""
    value = max(1, min(1000, int(round(float(value)))))
    legacy_speed = (1 + (((value - 1) * 349) / 99)) if value <= 100 else (350 + (((value - 100) * 650) / 900))
    return max(1, min(250, int(round((1 + (((legacy_speed - 1) * 249) / 999))))))

def effect_cycle_seconds(effect_id, params):
    """Return one complete repeat period for an auto-colour-compatible effect."""
    speed = ui_speed_to_engine(params.get('speed', 100))
    if effect_id in frozenset({'double_metronome', 'metronome', 'rhythmic_fade'}):
        return (60.0 / max(30, min(240, int(params.get('bpm', 90)))))
    if effect_id == 'strobe':
        hz = min(ENGINE_DEFAULTS['flash_limit_hz'], max(0.25, (speed / 100.0)))
        return (1.0 / (2.0 * hz))
    if effect_id == 'sos':
        unit = max(0.06, (18.0 / speed))
        return 29.0 * unit
    if effect_id == 'irregular_heartbeat':
        return 90.0 / speed
    phase_cycle = 600.0 / speed
    if effect_id == 'box_breathing':
        return phase_cycle * 4
    if effect_id == 'triple_pulse':
        return phase_cycle / 2
    return phase_cycle

def auto_cycle_color(source_color, completed_cycles):
    """Keep the selected colour for cycle zero, then step through 12 hues."""
    source = parse_hex(source_color)
    hue, saturation, value = colorsys.rgb_to_hsv(*((channel / 255.0) for channel in source))
    cycle = max(0, int(completed_cycles))
    if cycle == 0:
        return '#%02X%02X%02X' % source
    hue = ((hue + ((cycle % AUTO_COLOR_HUE_STEPS) / AUTO_COLOR_HUE_STEPS)) % 1.0)
    saturation = max(0.92, saturation)
    value = max(0.95, value)
    rgb = colorsys.hsv_to_rgb(hue, saturation, value)
    return ('#%02X%02X%02X' % tuple((int(round((channel * 255))) for channel in rgb)))

def _speed_phase(t, params, cycle=6.0):
    speed = ui_speed_to_engine(params.get('speed', 100))
    return (((max(0.0, t) * speed) / 100.0) / cycle)

def _pulse(p):
    return (0.5 - (0.5 * math.cos(((2 * math.pi) * p))))

def _ease(t):
    t = max(0.0, min(1.0, float(t)))
    return ((t * t) * (3.0 - (2.0 * t)))

def _pick_palette(palette, p, curve='smoothstep'):
    p = p % 1.0
    position = (p * (len(palette) - 1))
    index = min((len(palette) - 2), int(position))
    return interpolate(palette[index], palette[(index + 1)], (position - index), curve)

def _custom_frame(effect, t):
    """Palette effects are not used by any built-in effect; kept for the 'custom_palette' key."""
    palette = effect.get('palette')
    if not palette or len(palette) < 2:
        raise ValueError('Custom palette effect has no palette.')
    return _pick_palette(list(palette), (t * effect.get('_speed', 1) / 6.0))

def _algorithm(effect, t, base, params, engine, seed):
    key = effect['algorithm']
    speed = ui_speed_to_engine(params.get('speed', 100))
    phase = _speed_phase(t, params)
    p = phase % 1.0
    intensity = (max(0, min(500, int(params.get('intensity', 100)))) / 500.0)
    minimum = (params.get('minimum', 12) / 100.0)
    if key == 'custom_palette':
        return _custom_frame({**effect, '_speed': speed}, t)
    if key in ('native_breathe', 'deep_breathing', 'box_breathing', 'soft_pulse', 'moonlight'):
        if key == 'box_breathing':
            q = ((phase * 0.25) % 1)
            if q < 0.25:
                level = interpolate((0.0,), (1.0,), (((q / 0.25) ** 2) * (3 - (2 * (q / 0.25)))))[0]
            elif q < 0.5:
                level = 1.0
            elif q < 0.75:
                falling = ((q - 0.5) / 0.25)
                level = (1.0 - ((falling * falling) * (3 - (2 * falling))))
            else:
                level = 0.0
            level = (minimum + ((1 - minimum) * max(0, min(1, level))))
        elif key == 'moonlight':
            level = (0.12 + (0.55 * (0.5 + (0.5 * math.sin(((2 * math.pi) * p))))))
        else:
            curve = _pulse(p)
            exponent = 2.2 if key == 'deep_breathing' else 1.0
            level = (minimum + ((1 - minimum) * (curve ** exponent)))
            if key == 'native_breathe':
                level = (0.15 + (0.85 * curve))
        return tuple(((c * level) for c in base))
    if key == 'native_pulse':
        return tuple(((c * ((0.12 + ((0.88 * (1 if p < 0.24 else 0.12)))))) for c in base))
    if key in ('native_heartbeat', 'double_heartbeat'):
        # Two beats per cycle ("lub-dub") over a dim resting level.
        if key == 'native_heartbeat':
            beats = ((0.0, 0.11, 1.0), (0.2, 0.31, 0.7))
        else:
            beats = ((0.0, 0.10, 1.0), (0.18, 0.28, 0.85))
        level = 0.12
        for lo, hi, peak in beats:
            if lo <= p < hi:
                level = peak
                break
        return tuple(((c * level) for c in base))
    if key in ('native_transform',):
        start = base if base != (129, 92, 255) else (255, 146, 195)
        end = (255, 255, 255) if effect['id'] == 'sakuratransform' else (255, 78, 168)
        return interpolate(start, end, _pulse(p))
    if key == 'soft_pulse':
        return tuple(((c * (minimum + ((1 - minimum) * _pulse(p)))) for c in base))
    if key == 'sharp_pulse':
        return tuple(((c * (1 if p < 0.08 else minimum)) for c in base))
    if key in ('rainbow_cycle', 'reverse_rainbow', 'rgb_cycle', 'pastel_spectrum', 'spectrum_drift', 'random_pastel', 'random_warm', 'random_cool', 'random_neon', 'neon_city'):
        if key == 'spectrum_drift':
            h = (0.5 + (((0.5 * math.sin(((2 * math.pi) * p))) * params.get('range', 120)) / 360))
            sat = 0.9
            val = 0.9
        elif key in ('random_pastel', 'random_warm', 'random_cool', 'random_neon'):
            slot = math.floor((phase * 2))
            rng = random.Random((seed + slot))
            if key == 'random_neon':
                h, sat, val = rng.random(), 1.0, 0.95
            elif key == 'random_pastel':
                h, sat, val = rng.random(), 0.42 + (rng.random() * 0.16), 0.96
            elif key == 'random_warm':
                h, sat, val = rng.uniform(0.0, 0.16), 0.9, 0.95
            else:
                h, sat, val = rng.uniform(0.48, 0.78), 0.8, 0.95
            next_rng = random.Random(((seed + slot) + 1))
            if key == 'random_neon':
                h2, s2, v2 = next_rng.random(), 1.0, 0.95
            elif key == 'random_pastel':
                h2, s2, v2 = next_rng.random(), 0.5, 0.96
            elif key == 'random_warm':
                h2, s2, v2 = next_rng.uniform(0.0, 0.16), 0.9, 0.95
            else:
                h2, s2, v2 = next_rng.uniform(0.48, 0.78), 0.8, 0.95
            blend = _pulse(((phase * 2) % 1))
            delta = ((((h2 - h) + 0.5) % 1) - 0.5)
            h = ((h + (delta * blend)) % 1)
            sat += ((s2 - sat) * blend)
            val += ((v2 - val) * blend)
        elif key == 'neon_city':
            h, sat, val = (p * 3) % 1, 1.0, 0.9 + (0.1 * _pulse(p))
        else:
            h = (1 - p) if key == 'reverse_rainbow' else p
            if key == 'rgb_cycle':
                rgb_palette = [(255, 0, 0), (0, 255, 0), (0, 0, 255), (255, 0, 0)]
                return _pick_palette(rgb_palette, p)
            sat = (params.get('saturation', 45) / 100) if key == 'pastel_spectrum' else (params.get('saturation', 100) / 100)
            val = 0.95
        return hsv_to_rgb((h, sat, val))
    if key in ('two_colour_fade', 'three_colour_fade', 'sunset_transition', 'sunrise', 'sunset_breathe', 'deep_sea', 'arctic_ice', 'forest_mood', 'eclipse', 'random_smooth', 'candlelight', 'fire_flicker', 'ocean_mood', 'aurora', 'lava_glow'):
        if key == 'two_colour_fade':
            return interpolate(parse_hex(params.get('color_a', '#815CFF')), parse_hex(params.get('color_b', '#35D7FF')), _pulse(p))
        if key == 'three_colour_fade':
            return _pick_palette([parse_hex(params.get('color_a', '#FF3030')), parse_hex(params.get('color_b', '#30FF70')), parse_hex(params.get('color_c', '#3070FF')), parse_hex(params.get('color_a', '#FF3030'))], p)
        if key == 'sunset_transition':
            palette = [(255, 218, 135), (255, 119, 81), (180, 58, 80), (67, 38, 91), (255, 218, 135)]
            return _pick_palette(palette, p)
        if key == 'sunrise':
            return _pick_palette([(18, 32, 82), (116, 79, 157), (255, 115, 104), (255, 210, 132), (255, 247, 214), (18, 32, 82)], p)
        if key == 'sunset_breathe':
            palette = _pick_palette([(255, 204, 116), (255, 105, 82), (171, 61, 104), (63, 42, 96)], p)
            return tuple(((c * (0.25 + ((0.75 * intensity) * _pulse(p)))) for c in palette))
        if key == 'deep_sea':
            level = (0.25 + ((0.55 * intensity) * _pulse(p)))
            if p < 0.5:
                return interpolate((2, 12, 48), (0, 142, 176), (_pulse(p) ** 2))
            return tuple(((c * level) for c in (1, 42, 110)))
        if key == 'arctic_ice':
            return _pick_palette([(22, 84, 148), (72, 208, 242), (216, 250, 255), (72, 208, 242)], p)
        if key == 'forest_mood':
            return _pick_palette([(7, 45, 28), (29, 113, 55), (121, 174, 70), (18, 81, 41)], p)
        if key == 'eclipse':
            v = _pulse(p)
            corona = max(0, (1 - (abs((v - 0.82)) * 8)))
            return (int((9 + (230 * corona))), int((8 + (102 * corona))), int((25 + (12 * corona))))
        if key == 'random_smooth':
            slot = math.floor(phase)
            rng = random.Random((seed + slot))
            a = hsv_to_rgb((rng.random(), (0.45 + (intensity * 0.5)), (0.45 + (intensity * 0.5))))
            rng2 = random.Random(((seed + slot) + 1))
            b = hsv_to_rgb((rng2.random(), (0.45 + (intensity * 0.5)), (0.45 + (intensity * 0.5))))
            return interpolate(a, b, _pulse((phase % 1)))
        if key in ('candlelight', 'fire_flicker'):
            flicker_phase = (((((max(0.0, t) * (3 if key == 'candlelight' else 8))) * speed)) / 100)
            flicker_step = max(0, int(flicker_phase))
            base_warm = (255, 126, 34) if key == 'fire_flicker' else (255, 174, 76)
            low = 0.45 if key == 'fire_flicker' else 0.65
            def flicker_level(step):
                rng = random.Random((seed + step))
                return (low + (((1 - low) * rng.random()) * intensity))

            current = flicker_level(flicker_step)
            following = flicker_level((flicker_step + 1))
            level = (current + ((following - current) * _ease((flicker_phase - flicker_step))))
            return tuple(((c * level) for c in base_warm))
        if key == 'ocean_mood':
            hue = (0.53 + (0.1 * math.sin(((2 * math.pi) * p))))
            val = (0.45 + ((0.45 * intensity) * _pulse(p)))
            return hsv_to_rgb((hue, 0.88, val))
        if key == 'aurora':
            hue = (0.36 + (0.18 * ((math.sin(((2 * math.pi) * p)) + 1) / 2)))
            val = (0.38 + ((0.58 * intensity) * (0.5 + (0.5 * math.sin(((4 * math.pi) * p))))))
            return hsv_to_rgb((hue, 0.78, val))
        if key == 'lava_glow':
            return _pick_palette([(52, 4, 10), (155, 20, 4), (255, 78, 8), (255, 180, 26), (52, 4, 10)], p)
    if key == 'strobe':
        hz = min(engine['flash_limit_hz'], max(0.25, (speed / 100)))
        on = (((t * hz) * 2) % 1) < 0.3
        c = parse_hex(params.get('color_a', '#FFFFFF'))
        if on:
            return c
        return (0, 0, 0)
    if key == 'sos':
        pattern = '...---...'
        unit = max(0.06, (18.0 / speed))
        durations = [unit if x == '.' else (unit * 3) for x in pattern]
        gap = unit
        cycle = ((sum(durations) + (gap * (len(pattern) - 1))) + (unit * 6))
        x = t % cycle
        on = False
        for i, length in enumerate(durations):
            if x < length:
                on = True
                break
            x -= length + gap
            continue
        if on:
            return parse_hex(params.get('color_a', '#FF3030'))
        return (0, 0, 0)
    if key == 'metronome':
        bpm = int(params.get('bpm', 90))
        beat = (((t * bpm) / 60) % 1)
        level = 1 if beat < 0.08 else 0.1
        return tuple(((c * level) for c in parse_hex(params.get('color_a', '#57A6FF'))))
    if key == 'double_metronome':
        beat = (((t * int(params.get('bpm', 90))) / 60) % 1)
        level = 1.0 if (beat < 0.07 or 0.15 < beat < 0.22) else 0.08
        return tuple(((c * level) for c in parse_hex(params.get('color_a', '#57A6FF'))))
    if key == 'rhythmic_fade':
        phase_bpm = (((t * int(params.get('bpm', 90))) / 60) % 1)
        return tuple(((c * ((1 - intensity) + (intensity * _pulse(phase_bpm)))) for c in base))
    if key == 'random_brightness':
        changing_phase = phase * 2
        slot = math.floor(changing_phase)
        def random_level(index):
            rng = random.Random((seed + index))
            return (minimum + ((1 - minimum) * rng.random()))

        current = random_level(slot)
        following = random_level((slot + 1))
        level = (current + ((following - current) * _ease((changing_phase - slot))))
        return tuple(((c * level) for c in base))
    if key == 'irregular_heartbeat':
        q = (((t * speed) / 90) % 1)
        level = 0.12
        for lo, hi in ((0.0, 0.07), (0.14, 0.21), (0.44, 0.5)):
            if lo <= q < hi:
                level = 1.0
                break
        return tuple(((c * level) for c in base))
    if key == 'triple_pulse':
        q = ((phase * 2) % 1)
        level = minimum
        for lo, hi in ((0.0, 0.08), (0.16, 0.24), (0.32, 0.4)):
            if lo <= q < hi:
                level = 1.0
                break
        return tuple(((c * level) for c in base))
    if key.startswith('sc_'):
        sc_rgb = parse_hex(params.get('color_a', '#815CFF'))
        if key == 'sc_breathing':
            level = minimum + ((1.0 - minimum) * (_pulse(p) ** 1.4))
        elif key == 'sc_pulse':
            rise = p / 0.14 if p < 0.14 else max(0.0, 1.0 - ((p - 0.14) / 0.52))
            level = minimum + ((1.0 - minimum) * (rise ** 1.8))
        elif key == 'sc_fade':
            if p < 0.35:
                amt = _ease(p / 0.35)
            elif p < 0.50:
                amt = 1.0
            elif p < 0.85:
                amt = 1.0 - _ease((p - 0.50) / 0.35)
            else:
                amt = 0.0
            level = minimum + ((1.0 - minimum) * amt)
        elif key == 'sc_wave':
            wave = 0.5 + (0.35 * math.sin(2.0 * math.pi * p)) + (0.15 * math.sin(4.0 * math.pi * p + 0.7))
            depth = 0.35 + (0.65 * min(1.0, intensity * 2.5))
            level = (1.0 - depth) + (depth * max(0.0, min(1.0, wave)))
        elif key == 'sc_slow_glow':
            slow_p = (phase * 0.45) % 1.0
            floor = max(minimum, 0.25)
            level = floor + ((1.0 - floor) * _pulse(slow_p))
        elif key == 'sc_heartbeat':
            level = minimum
            for lo, hi, peak in ((0.0, 0.10, 1.0), (0.18, 0.28, 0.82)):
                if lo <= p < hi:
                    level = max(minimum, peak)
                    break
        elif key == 'sc_shimmer':
            shimmer_phase = (max(0.0, t) * 4.5 * speed) / 100.0
            slot = max(0, int(shimmer_phase))
            floor = max(0.25, 1.0 - min(0.75, 0.25 + intensity * 1.2))
            cur_v = floor + ((1.0 - floor) * random.Random(seed + slot).random())
            nxt_v = floor + ((1.0 - floor) * random.Random(seed + slot + 1).random())
            level = cur_v + ((nxt_v - cur_v) * _ease(shimmer_phase - slot))
        else:
            level = 1.0
        return tuple((c * level) for c in sc_rgb)
    return base

EFFECTS = tuple((NATIVE + SOFTWARE + SINGLE_COLOUR_EFFECTS))
_EFFECT_BY_ID = {effect['id']: effect for effect in EFFECTS}

def registry():
    return [dict(item, parameters=[dict(p) for p in item['parameters']]) for item in EFFECTS]

def get_effect(effect_id):
    try:
        return _EFFECT_BY_ID[effect_id]
    except KeyError as exc:
        raise ValueError(('Unknown effect: ' + str(effect_id))) from exc

def default_parameters(effect_id):
    return {p['id']: p['default'] for p in get_effect(effect_id)['parameters']}

def validate_parameters(effect_id, values):
    result = default_parameters(effect_id)
    if not isinstance(values, dict):
        return result
    definitions = {p['id']: p for p in get_effect(effect_id)['parameters']}
    for key, value in values.items():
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
                value = ('#' + value.strip().lstrip('#').upper())
            result[key] = value
        except (TypeError, ValueError, OverflowError):
            pass
        continue
    return result

def render_global(effect_id, elapsed, base_color='#815CFF', params=None, seed=1):
    effect = get_effect(effect_id)
    values = default_parameters(effect_id)
    if params:
        values.update(validate_parameters(effect_id, params))
    rgb = _algorithm(effect, max(0.0, float(elapsed)), parse_hex(base_color), values, ENGINE_DEFAULTS, int(seed))
    return tuple((max(0, min(255, int(round(channel)))) for channel in rgb))
