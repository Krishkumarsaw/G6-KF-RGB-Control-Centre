"""G6 KF RGB - modern Tk frontend powered exclusively by the Universal Independent RGB Engine."""

import ctypes
import json
import os
import re
import sys
import tempfile
import threading
import time
import tkinter as tk
from datetime import datetime
from pathlib import Path

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
_REPO_ROOT = os.path.dirname(_SRC_DIR)
for _p in (_SRC_DIR, _REPO_ROOT):
    if _p and _p not in sys.path:
        sys.path.insert(0, _p)

from engine.compatibility import build_compatibility_matrix  # noqa: E402
from engine.core.color import hex_to_rgb, scale_rgb  # noqa: E402
from engine.diagnostics.probe import build_diagnostics_report, format_diagnostics_text  # noqa: E402
from engine.effects import UniversalEffectRenderer  # noqa: E402
from engine.workers import MultiDeviceCoordinator  # noqa: E402

from effect_library import registry, default_parameters, validate_parameters, render_global, ui_speed_to_engine, effect_cycle_seconds, auto_cycle_color, parse_hex, resolve_legacy_effect
from cycle_color import RandomCycleTracker
from device_manager import DeviceManager
from reactive_input import ReactiveInputTracker
from modern_ui import APP_VERSION, build_ui
import schedules
import preset_model
import pystray
from PIL import Image, ImageDraw

def base_dir():
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        return meipass
    here = os.path.dirname(os.path.abspath(__file__))
    if os.path.isdir(os.path.join(here, 'assets')):
        return here
    parent = os.path.dirname(here)
    if os.path.isdir(os.path.join(parent, 'assets')):
        return parent
    return here

ICON_DIR = os.path.join(base_dir(), 'assets')
ICON_ICO = os.path.join(ICON_DIR, 'g6kf_icon.ico')
ICON_PNG = os.path.join(ICON_DIR, 'g6kf_icon_256.png')
APP_USER_MODEL_ID = 'G6KF.RGB.ControlCenter'
HARDWARE_FRAME_INTERVAL = 0.25
SOFTWARE_TRANSITION_SECONDS = 0.75
PREVIEW_FRAME_INTERVAL = 0.033
PRESET_FILE = os.path.join(os.environ.get('APPDATA', '.'), 'G6KF_RGB', 'presets.json')
EFFECT_FILE = os.path.join(os.environ.get('APPDATA', '.'), 'G6KF_RGB', 'effects.json')
EFFECTS = registry()
EFFECT_BY_NAME = {effect['name']: effect for effect in EFFECTS}
EFFECT_BY_ID = {effect['id']: effect for effect in EFFECTS}
NATIVE_IDS = frozenset(effect['id'] for effect in EFFECTS if effect['execution'] == 'native')
REACTIVE_IDS = frozenset(effect['id'] for effect in EFFECTS if effect['category'] == 'Reactive')
AUTO_COLOR_TARGETS = {effect['id']: effect['auto_color_target'] for effect in EFFECTS if effect.get('auto_color_target')}
BG, PANEL, FG, ACC = ('#101114', '#1B1E25', '#F3F5FA', '#8878FF')

def render_effect_frame(effect_id, elapsed, base_color, params, auto_color_cycle_base=0, cycle_tracker=None, run_seed=1, reactive_state=None):
    target = AUTO_COLOR_TARGETS.get(effect_id)
    use_random_cycle = bool(params.get('random_after_cycle') or params.get('auto_color')) and target
    if use_random_cycle:
        cycle = effect_cycle_seconds(effect_id, params)
        source = base_color if target == 'base' else params.get(target, '#FFFFFF')
        if cycle_tracker is not None and params.get('random_after_cycle'):
            color, _cycle_idx = cycle_tracker.resolve(source, elapsed, cycle, params, run_seed=run_seed)
        else:
            completed = max(0, (int((max(0.0, elapsed) / cycle)) - int(auto_color_cycle_base)))
            color = auto_cycle_color(source, completed)
        if target == 'base':
            base_color = color
        else:
            params = {**params, target: color}
    return render_global(effect_id, elapsed, base_color, params, seed=run_seed, reactive_state=reactive_state)

DEFAULT_SETTINGS = {'launchOnStartup': False, 'startMinimized': False, 'minimizeToTray': False, 'closeToTray': True, 'pageTransitions': True, 'restoreLastLighting': False, 'rememberLastEffect': False, 'appearance': 'dark', 'defaultBrightness': 100, 'defaultEffect': 'breathe', 'defaultColor': '815CFF', 'defaultSpeed': 100, 'sleepTimerEnabled': False, 'sleepTimerDurationMinutes': 30}
SETTING_KEYS = frozenset(DEFAULT_SETTINGS)
LEGACY_PREFERENCE_KEYS = (SETTING_KEYS | {'brightness', 'color', 'lastMode'})

def atomic_write_json(path, document):
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    fd, temporary = tempfile.mkstemp(prefix='.g6kf-settings-', suffix='.tmp', dir=folder)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(document, stream, indent=2, ensure_ascii=False)
            stream.write("""
""")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    finally:
        try:
            if os.path.exists(temporary):
                os.unlink(temporary)
        except OSError:
            pass

def is_admin():
    try:
        return bool(ctypes.windll.shell32.IsUserAnAdmin())
    except Exception:
        return False

def relaunch_admin():
    exe = sys.executable
    args = ' '.join(f'"{a}"' for a in sys.argv)
    if getattr(sys, 'frozen', False):
        args = ''
    ctypes.windll.shell32.ShellExecuteW(None, 'runas', exe, args, None, 1)

class SoftwareAnimator:
    """One bounded worker computes global/zone RGB frames while a coalescing writer dispatches via Universal Coordinator."""
    def __init__(self, log, preview, target_device_fn=None, coordinator_fn=None, renderer=None):
        self.log = log
        self.preview = preview
        self.target_device_fn = target_device_fn or (lambda: None)
        self.coordinator_fn = coordinator_fn or (lambda: None)
        self.renderer = renderer
        self._lock = threading.Lock()
        self._hw_cond = threading.Condition(self._lock)
        self._hw_pending = None
        self._wake = threading.Event()
        self._generation = 0
        self._revision = 0
        self._state = None
        self._process = None
        self._paused = False
        self._paused_at = None
        self._preview_visible = True
        self._closing = False
        self._accepted_generation = None
        self._last_preview_at = 0.0
        self._last_hardware_color = None
        self._cycle_tracker = RandomCycleTracker()
        self._run_counter = 0
        self.reactive = ReactiveInputTracker()
        self._hw_thread = threading.Thread(target=self._hw_worker, daemon=True, name='g6kf-hw-writer')
        self._hw_thread.start()
        self._thread = threading.Thread(target=self._run, daemon=True, name='g6kf-rgb-output')
        self._thread.start()

    def set_preview_visible(self, visible):
        with self._lock:
            changed = (bool(visible) != self._preview_visible)
            self._preview_visible = bool(visible)
        if changed:
            self._wake.set()

    def is_animating(self):
        with self._lock:
            return bool(self._state) and (not self._paused) and self._preview_visible

    def _sync_reactive_listener(self, effect_id):
        if effect_id in REACTIVE_IDS:
            self.reactive.start()
        else:
            self.reactive.stop()

    def start(self, effect_id, base_color, brightness, params, send_hardware=True):
        self._sync_reactive_listener(effect_id)
        with self._lock:
            self._generation += 1
            generation = self._generation
            self._revision += 1
            revision = self._revision
            self._run_counter += 1
            run_seed = self._run_counter
            started = time.monotonic()
            process = self._process
            self._process = None
            self._hw_pending = None
            self._paused_at = None
            self._cycle_tracker.reset()
            transition_from = self._last_hardware_color if send_hardware else None
            self._state = {'id': effect_id, 'base': base_color, 'brightness': int(brightness), 'params': dict(params), 'started': started, 'auto_color_cycle_base': 0, 'run_seed': run_seed, 'hardware': bool(send_hardware), 'generation': generation, 'revision': revision, 'transition_from': transition_from, 'transition_started': started}
            self._paused = False
        if process is not None:
            try:
                if process.poll() is None:
                    process.terminate()
            except OSError:
                pass
        self._wake.set()

    def update(self, base_color=None, brightness=None, params=None, reset_auto_color_cycle=False):
        with self._lock:
            if not self._state:
                return None
            if self._state.get('hardware') and self._last_hardware_color:
                self._state['transition_from'] = self._last_hardware_color
                self._state['transition_started'] = time.monotonic()
            if base_color is not None:
                self._state['base'] = base_color
            if brightness is not None:
                self._state['brightness'] = int(brightness)
            if params is not None:
                old_speed, new_speed = self._state['params'].get('speed'), params.get('speed')
                if old_speed and new_speed and old_speed != new_speed:
                    now = time.monotonic()
                    ratio = ui_speed_to_engine(old_speed) / ui_speed_to_engine(new_speed)
                    self._state['started'] = now - ((now - self._state['started']) * ratio)
                self._state['params'] = dict(params)
            if reset_auto_color_cycle:
                self._run_counter += 1
                self._state['run_seed'] = self._run_counter
                self._state['started'] = time.monotonic()
                self._cycle_tracker.reset()
                self._state['auto_color_cycle_base'] = 0
            self._revision += 1
            self._state['revision'] = self._revision
        self._wake.set()

    def transition_static(self, color):
        """Fade a static colour smoothly through the coalescing CLEVO worker."""
        self.reactive.stop()
        color = ('#' + color.lstrip('#').upper())
        with self._lock:
            self._generation += 1
            generation = self._generation
            self._revision += 1
            revision = self._revision
            self._hw_pending = None
            self._paused_at = None
            self._cycle_tracker.reset()
            source = self._last_hardware_color
            if source == color:
                process = self._process
                self._process = None
                self._state = None
                self._paused = False
                no_change = True
            else:
                process = self._process
                self._process = None
                no_change = False
            started = time.monotonic()
            if not no_change:
                self._state = {'id': None, 'base': color, 'brightness': 100, 'params': {}, 'started': started, 'hardware': True, 'generation': generation, 'revision': revision, 'static_transition': ((source or color), color), 'transition_started': started}
                self._paused = False
        if process is not None:
            try:
                if process.poll() is None:
                    process.terminate()
            except OSError:
                pass
        self._wake.set()

    def stop(self, generation=None):
        with self._lock:
            if generation is not None and (not self._state or self._state.get('generation') != generation):
                return None
            self._generation += 1
            self._state = None
            self._hw_pending = None
            self._paused_at = None
            self._cycle_tracker.reset()
            process = self._process
            self._process = None
            self._paused = False
        if generation is None:
            self.reactive.stop()
        if process is not None:
            try:
                if process.poll() is None:
                    process.terminate()
            except OSError:
                pass
        self._wake.set()

    def pause(self):
        with self._lock:
            if not self._paused:
                self._paused = True
                self._paused_at = time.monotonic()
                self._hw_pending = None
        self._wake.set()

    def resume(self):
        with self._lock:
            now = time.monotonic()
            if self._paused and self._paused_at is not None and self._state:
                pause_delta = max(0.0, now - self._paused_at)
                self._state['started'] = self._state.get('started', now) + pause_delta
                if self._state.get('transition_started') is not None:
                    self._state['transition_started'] += pause_delta
            self._paused = False
            self._paused_at = None
        self._wake.set()

    def close(self):
        self.stop()
        self.reactive.stop()
        with self._lock:
            self._closing = True
            self._hw_pending = None
            self._hw_cond.notify_all()
        self._wake.set()

    def _hw_worker(self):
        while True:
            with self._lock:
                while not self._closing and self._hw_pending is None:
                    self._hw_cond.wait(timeout=1.0)
                if self._closing:
                    return
                item, self._hw_pending = self._hw_pending, None
                current_gen = self._generation
            state, color, dev = item
            if state['generation'] != current_gen:
                continue
            try:
                ok = self._send(state, color, dev)
            except Exception as exc:
                self.log('Could not apply effect output: ' + str(exc))
                self.stop(state['generation'])
                continue
            if ok and state.get('static_final'):
                self.stop(state['generation'])

    @staticmethod
    def _rgb_delta(a_hex, b_hex):
        if not a_hex or not b_hex:
            return 255
        try:
            ra, ga, ba = parse_hex(a_hex)
            rb, gb, bb = parse_hex(b_hex)
            return max(abs(ra - rb), abs(ga - gb), abs(ba - bb))
        except Exception:
            return 255

    def _run(self):
        last_hw_queued_at = 0.0
        last_hw_queued_color = self._last_hardware_color
        last_preview = ''
        seen_generation = None
        static_final_queued = False
        while not self._closing:
            self._wake.clear()
            with self._lock:
                state = dict(self._state) if self._state else None
                paused = self._paused
                preview_visible = self._preview_visible
                hw_committed = self._last_hardware_color
                hw_busy = self._hw_pending is not None or self._process is not None
            if not state:
                self._wake.wait(1.0)
                continue
            if state['generation'] != seen_generation:
                seen_generation = state['generation']
                last_preview = ''
                last_hw_queued_color = hw_committed
                last_hw_queued_at = 0.0
                static_final_queued = False
            if paused:
                self._wake.wait(0.25)
                continue
            if static_final_queued:
                self._wake.wait(0.05)
                continue
            frame_start = time.monotonic()
            effect_id = state['id']
            wait_dt = PREVIEW_FRAME_INTERVAL if preview_visible else (HARDWARE_FRAME_INTERVAL if state['hardware'] else 0.25)
            try:
                elapsed = frame_start - state['started']
                amount = 1.0
                if state.get('static_transition'):
                    source, target = state['static_transition']
                    raw = min(1.0, max(0.0, (frame_start - state['transition_started']) / SOFTWARE_TRANSITION_SECONDS))
                    amount = (raw * raw) * (3.0 - (2.0 * raw))
                    rgb = tuple(round(a + ((b - a) * amount)) for a, b in zip(parse_hex(source), parse_hex(target)))
                    if raw >= 1.0:
                        amount = 1.0
                else:
                    reactive_state = self.reactive.read_state() if effect_id in REACTIVE_IDS else None
                    rgb = render_effect_frame(
                        effect_id,
                        elapsed,
                        state['base'],
                        state['params'],
                        state.get('auto_color_cycle_base', 0),
                        cycle_tracker=self._cycle_tracker,
                        run_seed=state.get('run_seed', 1),
                        reactive_state=reactive_state,
                    )
                    scale = state['brightness'] / 100.0
                    rgb = tuple(round(c * scale) for c in rgb)
                    transition_from = state.get('transition_from')
                    transition_started = state.get('transition_started')
                    if transition_from and transition_started is not None:
                        raw = min(1.0, max(0.0, (frame_start - transition_started) / SOFTWARE_TRANSITION_SECONDS))
                        amount = (raw * raw) * (3.0 - (2.0 * raw))
                        start_rgb = parse_hex(transition_from)
                        rgb = tuple(round(a + ((b - a) * amount)) for a, b in zip(start_rgb, rgb))
                color = '#%02X%02X%02X' % rgb

                if preview_visible and color != last_preview and (frame_start - self._last_preview_at) >= (PREVIEW_FRAME_INTERVAL * 0.8):
                    self._post_preview(state, color)
                    last_preview = color
                    self._last_preview_at = frame_start

                if state['hardware']:
                    dev = self.target_device_fn()
                    dev_connected = (dev is None) or bool(dev.get('connected', True))
                    if dev_connected:
                        is_static_final = bool(state.get('static_transition') and amount >= 1.0)
                        delta = self._rgb_delta(color, last_hw_queued_color)
                        due = (frame_start - last_hw_queued_at) >= HARDWARE_FRAME_INTERVAL
                        if (is_static_final and (color != hw_committed or hw_busy)) or (delta >= 2 and due):
                            queued_state = dict(state)
                            if is_static_final:
                                queued_state['static_final'] = True
                                static_final_queued = True
                            with self._lock:
                                if not self._closing and self._state and state['generation'] == self._generation:
                                    self._hw_pending = (queued_state, color, dev)
                                    self._hw_cond.notify()
                            last_hw_queued_color = color
                            last_hw_queued_at = frame_start
                        elif is_static_final:
                            self.stop(state['generation'])
                    elif state.get('static_transition') and amount >= 1.0:
                        self.stop(state['generation'])
            except Exception as exc:
                self.log('Effect stopped after a rendering error: ' + str(exc))
                self.stop(state['generation'])
            spent = time.monotonic() - frame_start
            self._wake.wait(max(0.008, wait_dt - spent))

    def _post_preview(self, state, color):
        """Hand a colour to the UI only while its run is still the current one (a frame that was being computed
        when the effect was stopped or replaced must not repaint over the newer state)."""
        with self._lock:
            current = bool(self._state) and state['generation'] == self._generation
        if current:
            self.preview(color)

    def _send(self, state, color, target_device=None):
        coord = self.coordinator_fn()
        did = target_device['id'] if target_device else 'clevo_internal_kb'
        worker = coord.get_worker(did) if coord is not None else None
        if worker is None:
            self.log(f'Universal RGB Engine has no active driver worker for device {did!r}.')
            self.stop(state['generation'])
            return False
        try:
            with self._lock:
                if not self._state or state['generation'] != self._generation:
                    return False
            rgb = hex_to_rgb(color)
            caps = worker.driver.get_capabilities()
            if caps.multi_zone_rgb and caps.zone_count > 1 and self.renderer is not None and state.get('id'):
                elapsed = max(0.0, time.monotonic() - state['started'])
                frame = self.renderer.render_frame(
                    state['id'],
                    elapsed,
                    caps,
                    base_color_hex=state['base'],
                    params=state['params'],
                    seed=state.get('run_seed', 1),
                    cycle_tracker=self._cycle_tracker,
                )
                bright = state.get('brightness', 100)
                scaled_zones = {z: scale_rgb(c, bright) for z, c in frame.zone_colors.items()}
                if scaled_zones:
                    worker.submit_control('set_zone_colors', scaled_zones, wait=True)
                else:
                    worker.submit_control('set_color', rgb, wait=True)
            else:
                worker.submit_control('set_color', rgb, wait=True)
            with self._lock:
                if not self._state or state['generation'] != self._generation:
                    return False
                self._last_hardware_color = color
            if self._accepted_generation != state['generation']:
                self._accepted_generation = state['generation']
                iface = worker.driver.get_diagnostics().get('transport_name') or worker.driver.driver_id
                self.log(f'Universal Engine accepted global colour output ({iface}); physical result has no readback.')
            return True
        except Exception as exc:
            self.log('Hardware output error: ' + str(exc))
            self.stop(state['generation'])
            return False

class App(tk.Tk):
    def __init__(self):
        super().__init__()
        self.configure(bg=BG)
        self._set_alpha(0.0)    # invisible while the UI is built and painted: no default-white window flashing at start-up
        self.ICON_ICO, self.ICON_PNG = ICON_ICO, ICON_PNG
        self.is_admin = is_admin
        self.device_manager = DeviceManager(is_admin_fn=is_admin)
        self.hw_renderer = UniversalEffectRenderer()
        self.coordinator = MultiDeviceCoordinator(
            min_frame_interval_s=HARDWARE_FRAME_INTERVAL,
            on_error=lambda did, exc: self.log_line(f'[{did}] Engine error: {exc}'),
            on_log=self.log_line,
        )
        self.rgb = (129, 92, 255)
        self.preview_color = '#815CFF'
        self.EFFECTS = EFFECTS
        self.preview_canvases = []
        self.light_on = True
        self.tray_icon = None
        self.tray_thread = None
        self.quitting = False
        self.effect_by_id = {effect['id']: effect for effect in EFFECTS}
        saved = self.load_effect_settings()
        old_parameter_scale = saved.get('parameterScale', 1)
        self._parameter_scale_migrated = old_parameter_scale != 3
        self._default_values_migrated = False
        if self._parameter_scale_migrated:
            speed_factor = 2 if old_parameter_scale == 2 else 4
            intensity_factor = 2.5 if old_parameter_scale == 2 else 5
            old_settings = saved.get('settings', {})
            if isinstance(old_settings, dict):
                for params in old_settings.values():
                    if not isinstance(params, dict):
                        continue
                    if type(params.get('speed')) is int:
                        params['speed'] = min(1000, (params['speed'] * speed_factor))
                    if not type(params.get('intensity')) is int:
                        continue
                    params['intensity'] = min(500, int(round((params['intensity'] * intensity_factor))))
                    continue
            old_preferences = saved.get('preferences', {})
            if isinstance(old_preferences, dict) and type(old_preferences.get('defaultSpeed')) is int:
                old_preferences['defaultSpeed'] = min(1000, (old_preferences['defaultSpeed'] * speed_factor))
        old_settings = saved.get('settings', {})
        if isinstance(old_settings, dict):
            for params in old_settings.values():
                if not isinstance(params, dict):
                    continue
                if params.get('speed') == 400:
                    params['speed'] = 100
                    self._default_values_migrated = True
                if not params.get('intensity') == 350:
                    continue
                params['intensity'] = 100
                self._default_values_migrated = True
                continue
        old_preferences = saved.get('preferences', {})
        if isinstance(old_preferences, dict) and old_preferences.get('defaultSpeed') == 400:
            old_preferences['defaultSpeed'] = 100
            self._default_values_migrated = True
        saved_settings = saved.get('settings', {})
        saved_settings = saved_settings if isinstance(saved_settings, dict) else {}
        migrated_settings = {}
        for key, value in saved_settings.items():
            cid, merged = resolve_legacy_effect(key, value if isinstance(value, dict) else {})
            if cid:
                migrated_settings.setdefault(cid, validate_parameters(cid, merged))
        self.effect_settings = migrated_settings
        loaded_preferences = dict(saved.get('preferences', {})) if isinstance(saved.get('preferences', {}), dict) else {}
        loaded_preferences.pop('engineMode', None)
        self.preferences = {**DEFAULT_SETTINGS, **loaded_preferences}
        for key in ('launchOnStartup', 'startMinimized', 'minimizeToTray', 'closeToTray', 'pageTransitions', 'restoreLastLighting', 'rememberLastEffect', 'sleepTimerEnabled'):
            if not type(self.preferences.get(key)) is not bool:
                continue
            self.preferences[key] = DEFAULT_SETTINGS[key]
        if self.preferences.get('appearance') not in ('dark', 'light'):
            self.preferences['appearance'] = 'dark'
        for key, low, high, fallback in (('sleepTimerDurationMinutes', 1, 1440, DEFAULT_SETTINGS['sleepTimerDurationMinutes']), ('defaultBrightness', 5, 100, 100), ('defaultSpeed', 1, 1000, 100)):
            value = self.preferences.get(key)
            if type(value) is not int or not (low <= value <= high):
                self.preferences[key] = fallback
        def_eff = self.preferences.get('defaultEffect', 'breathe')
        def_cid, _ = resolve_legacy_effect(def_eff)
        self.preferences['defaultEffect'] = def_cid or 'breathe'
        if (not isinstance(self.preferences.get('defaultColor'), str) or not re.fullmatch('#?[0-9A-Fa-f]{6}', self.preferences['defaultColor'])):
            self.preferences['defaultColor'] = '815CFF'
        default_color = str(self.preferences.get('defaultColor', '815CFF')).lstrip('#')
        if re.fullmatch('[0-9A-Fa-f]{6}', default_color):
            self.rgb = tuple((int(default_color[i:(i + 2)], 16) for i in (0, 2, 4)))
            self.preview_color = ('#' + default_color.upper())
        migrated_favs = set()
        for fav_id in saved.get('favouriteEffects', []):
            fcid, _ = resolve_legacy_effect(fav_id)
            if fcid and fcid in self.effect_by_id:
                migrated_favs.add(fcid)
        self.effect_favorites = migrated_favs
        self.preset_favorites = set(saved.get('favouritePresets', []))
        self.preset_recent = list(saved.get('recentPresets', []))[:5]
        default_effect = self.preferences.get('defaultEffect', 'breathe')
        remember_effect = self.preferences.get('rememberLastEffect', self.preferences.get('restoreLastLighting', False))
        saved_id = saved.get('effectId', default_effect) if (remember_effect or self.preferences.get('restoreLastLighting', False)) else default_effect
        self.active_effect_id = None
        self.effect_paused = False
        resolved_saved, _ = resolve_legacy_effect(saved_id) if isinstance(saved_id, str) else (None, {})
        if resolved_saved and resolved_saved in self.effect_by_id:
            self.selected_effect_id = resolved_saved
        else:
            self.selected_effect_id = 'breathe'
        self._effect_save_job = None
        self._brightness_job = None
        self.previous_color = None
        self._preview_queue_lock = threading.Lock()
        self._preview_pending_color = None
        self._ui_call_lock = threading.Lock()
        self._ui_call_queue = []
        self._ui_pump_job = None
        self.sleep_timer_duration = 0
        self.sleep_timer_remaining = 0.0
        self.sleep_timer_idle = False
        self.sleep_timer_lighting_off = False
        self.sleep_timer_state = 'inactive'
        self._sleep_timer_job = None
        self._tray_menu_job = None
        self._tray_status_update_at = 0.0
        self.presets = self.load_presets()
        self.schedules = schedules.sanitize(saved.get('schedules'))
        self._schedule_fired = {}
        self._schedule_job = None
        self.device_presets = saved.get('devicePresets') if isinstance(saved.get('devicePresets'), dict) else {}
        self.device_manager.import_states(saved.get('deviceStates'))
        if saved.get('selectedDevice'):
            self.device_manager.selected_device_id = str(saved['selectedDevice'])
        self.device_manager.detect_devices()
        self.sync_engine_devices()
        self._apply_loaded_device_state(self.device_manager.selected_device_id)
        self.build()
        self.animator = SoftwareAnimator(
            self.log_line,
            self.queue_preview,
            target_device_fn=self.selected_device,
            coordinator_fn=lambda: self.coordinator,
            renderer=self.hw_renderer,
        )
        if self._parameter_scale_migrated or self._default_values_migrated:
            self.save_effect_settings()
        self.protocol('WM_DELETE_WINDOW', self.on_window_close)
        self.bind('<Unmap>', self._handle_minimize, add='+')
        self.set_colour(self.rgb)
        self.start_tray_icon()
        self._schedule_job = self.after(3000, self._schedule_tick)
        self._ui_pump_job = self.after(50, self._pump_ui_queues)
        if not is_admin():
            self.log_line('WARNING: not running as administrator - hardware WMI-ACPI writes require elevation.')
        if self.preferences.get('startMinimized', False):
            self.after_idle(self._start_hidden)
        else:
            self._present_window()
        if self.preferences.get('restoreLastLighting', False):
            self.after(700, self.restore_last_lighting)
            return None

    def build(self):
        build_ui(self)

    def _set_alpha(self, value):
        try:
            self.attributes('-alpha', value)
        except tk.TclError:
            pass

    def _present_window(self):
        """Lay out and paint the first page completely while the window is still transparent, then reveal it."""
        try:
            self.update_idletasks()
            ui = getattr(self, 'ui', None)
            if ui is not None:
                ui.atmosphere.run_now(force=True)
                if ui._current is not None:
                    ui._current.refresh_keyboard()
            self.update_idletasks()
            self.update()
        except tk.TclError:
            pass
        self._set_alpha(1.0)

    def _start_hidden(self):
        self.hide_to_tray()
        self._set_alpha(1.0)

    def draw_keyboard_preview(self):
        if hasattr(self, 'ui'):
            self.ui.draw_keyboard_previews()
            return None

    def post_ui(self, fn):
        """Enqueue a UI-thread callback from any worker thread without touching Tcl/Tk across threads."""
        if self.quitting:
            return None
        with self._ui_call_lock:
            self._ui_call_queue.append(fn)
        return None

    def _reschedule_ui_pump(self, fast=False):
        if self.quitting:
            return None
        if self._ui_pump_job:
            try:
                self.after_cancel(self._ui_pump_job)
            except tk.TclError:
                pass
            self._ui_pump_job = None
        try:
            self._ui_pump_job = self.after(25 if fast else 80, self._pump_ui_queues)
        except tk.TclError:
            pass

    def _pump_ui_queues(self):
        self._ui_pump_job = None
        if self.quitting:
            return None
        self._drain_preview_queue()
        with self._ui_call_lock:
            pending = self._ui_call_queue
            self._ui_call_queue = []
        for fn in pending:
            try:
                fn()
            except Exception:
                pass
        if self.quitting:
            return None
        fast = hasattr(self, 'animator') and self.animator.is_animating()
        try:
            self._ui_pump_job = self.after(25 if fast else 80, self._pump_ui_queues)
        except tk.TclError:
            pass
        return None

    def queue_preview(self, color):
        """Thread-safe preview color handoff (pure Python lock, never calls Tcl from worker threads)."""
        with self._preview_queue_lock:
            self._preview_pending_color = color

    def _drain_preview_queue(self):
        with self._preview_queue_lock:
            color = self._preview_pending_color
            self._preview_pending_color = None
        if color is not None:
            self._apply_preview(color)
            return None

    def set_preview(self, color):
        # a direct UI-thread update supersedes any animator colour that is queued but not painted yet
        with self._preview_queue_lock:
            self._preview_pending_color = None
        self._apply_preview(color)

    def _apply_preview(self, color):
        self.preview_color = color
        if hasattr(self, 'ui'):
            self.ui.update_keyboard_color()
            return None

    def set_colour(self, rgb):
        self.rgb = tuple((max(0, min(255, int(v))) for v in rgb))
        for v, c in zip(self.vars, self.rgb):
            v.set(c)
        h = '%02X' * 3 % self.rgb
        self.hex.set(('#' + h))
        self.preferences['color'] = h
        if hasattr(self, '_effect_save_job'):
            self.queue_save_effects()
        if hasattr(self, 'animator') and self.active_effect_id:
            self.animator.update(base_color=('#' + h))
        if hasattr(self, 'ui'):
            self.ui.update_color()
            return None

    def from_spin(self):
        try:
            self.set_colour([v.get() for v in self.vars])
        except tk.TclError:
            pass

    def from_hex(self, _e=None):
        h = self.hex.get().strip().lstrip('#')
        try:
            if len(h) != 6:
                raise ValueError(h)
            self.set_colour([int(h[i:(i + 2)], 16) for i in (0, 2, 4)])
            return True
        except ValueError:
            self.hex.set('#%02X%02X%02X' % tuple(self.rgb))
            self.ui.notify('Use the format #RRGGBB.', 'warn')
            return False

    def scaled_hex(self):
        k = (self.bright.get() / 100)
        return ('%02X' * 3 % tuple((int((c * k)) for c in self.rgb)))

    def selected_device(self):
        return self.device_manager.get_selected_device() if hasattr(self, 'device_manager') else None

    def _snapshot_device_state(self):
        did = self.device_manager.selected_device_id if hasattr(self, 'device_manager') else None
        if not did:
            return
        self.device_manager.save_state(did, {
            'color': '%02X%02X%02X' % tuple(self.rgb),
            'brightness': int(self.bright.get()) if hasattr(self, 'bright') else 100,
            'selected_effect_id': self.selected_effect_id,
            'active_effect_id': self.active_effect_id,
            'light_on': self.light_on,
            'last_preset': self.device_presets.get(did),
            'last_mode': self.preferences.get('lastMode', 'static'),
        })

    def _apply_loaded_device_state(self, device_id):
        if not device_id:
            return
        st = self.device_manager.load_state(device_id)
        if not st:
            return
        hx = str(st.get('color', '')).lstrip('#')
        if len(hx) == 6:
            try:
                self.rgb = tuple(int(hx[i:i + 2], 16) for i in (0, 2, 4))
                self.preview_color = '#' + hx.upper()
            except ValueError:
                pass
        if st.get('selected_effect_id') in self.effect_by_id:
            self.selected_effect_id = st['selected_effect_id']
        self.light_on = bool(st.get('light_on', True))
        if hasattr(self, 'bright'):
            self.bright.set(max(0, min(100, int(st.get('brightness', 100)))))

    def select_device(self, device_id):
        """Switch active RGB target device while preserving per-device lighting state & presets."""
        prev_id = self.device_manager.selected_device_id
        self._snapshot_device_state()
        dev = self.device_manager.select_device(device_id)
        if dev is None:
            return None
        # Stop outgoing animation worker before loading the new device state so no stale frames cross devices
        self.animator.stop()
        self.active_effect_id = None
        if prev_id != dev['id']:
            self._apply_loaded_device_state(dev['id'])
            for v, c in zip(self.vars, self.rgb):
                v.set(c)
            self.hex.set('#%02X%02X%02X' % self.rgb)
        if not dev.get('connected', True):
            self.set_preview('#252A36' if not self.light_on else ('#%02X%02X%02X' % self.rgb))
            self.log_line(f"Selected device '{dev['name']}' is currently disconnected.")
        else:
            self.log_line(f"Selected keyboard device: {dev['name']} ({dev['status']}).")
        self.select_effect_controls(self.selected_effect_id)
        self.queue_save_effects()
        if hasattr(self, 'ui'):
            self.ui.update_color()
            self.ui.update_selection()
            self.ui.update_lighting_button()
            self.ui.draw_keyboard_previews()
            if hasattr(self.ui, 'refresh_device_selector'):
                self.ui.refresh_device_selector()
            self.ui.refresh_connection()
        self.refresh_tray_menu()
        return dev

    def sync_engine_devices(self):
        matches = getattr(self.device_manager, 'matches', None) or []
        self.coordinator.sync_matches(matches)

    def get_hardware_diagnostics(self):
        dev = self.selected_device()
        did = dev['id'] if dev else 'clevo_internal_kb'
        worker = self.coordinator.get_worker(did) if hasattr(self, 'coordinator') else None
        drv_diag = worker.driver.get_diagnostics() if worker else {}
        w_metrics = worker.get_metrics() if worker else {}
        disc = getattr(self.device_manager, 'discovery_result', None) or {}
        ctx = disc.get('context', {})
        specs = drv_diag.get('specs') or {}
        detector_tuple = None
        if disc:
            detector_tuple = (
                disc.get('devices', []),
                disc.get('unsupported', []),
                {
                    'smbios': ctx.get('smbios', {}),
                    'pci_subsystems': ctx.get('pci_subsystems', []),
                    'acpi': ctx.get('acpi', {}),
                    'wmi_block_available': ctx.get('wmi_block_available', False),
                    'is_admin': ctx.get('is_admin', is_admin()),
                },
            )
        return build_diagnostics_report(
            engine_mode='independent',
            active_interface=dev.get('transport', 'None') if dev else 'None',
            initialized=bool(drv_diag.get('initialized', False)),
            last_command=str(drv_diag.get('last_command') or 'None'),
            last_command_time=drv_diag.get('last_command_time'),
            last_error=str(drv_diag.get('last_error') or 'None'),
            communication_status='Ready' if drv_diag.get('initialized') else ('Idle' if dev else 'No supported device'),
            commands_sent=int(drv_diag.get('commands_sent', 0)),
            commands_failed=int(drv_diag.get('commands_failed', 0)),
            coalesced_frames=int(w_metrics.get('coalesced_frames', 0)),
            bios_features_1=drv_diag.get('bios_features_1'),
            keyboard_type_code=specs.get('keyboard_type_code'),
            detector_result=detector_tuple,
        )

    def get_hardware_diagnostics_text(self):
        return format_diagnostics_text(self.get_hardware_diagnostics())

    def get_compatibility_matrix(self):
        disc = getattr(self.device_manager, 'discovery_result', None) or {}
        return build_compatibility_matrix(
            detected_devices=disc.get('devices', []),
            unsupported_devices=self.device_manager.unsupported_devices,
            g6kf_physically_verified=True,
        )

    def refresh_devices(self, async_mode=True):
        def finish(_devs=None):
            if self.quitting:
                return
            self.sync_engine_devices()
            if hasattr(self, 'ui'):
                if hasattr(self.ui, 'refresh_device_selector'):
                    self.ui.refresh_device_selector()
                self.ui.refresh_connection()
            self.refresh_tray_menu()

        if async_mode:
            self.device_manager.refresh_async(on_done=lambda devs: self.post_ui(lambda: finish(devs)))
        else:
            self.device_manager.detect_devices()
            finish()

    def set_device_connected(self, device_id, connected, reason=None):
        self.device_manager.set_device_connected(device_id, connected, reason=reason)
        if not connected and self.device_manager.selected_device_id == device_id:
            self.animator.stop()
        if hasattr(self, 'ui'):
            if hasattr(self.ui, 'refresh_device_selector'):
                self.ui.refresh_device_selector()
            self.ui.refresh_connection()
        self.refresh_tray_menu()

    def go(self, args, wait=False):
        dev = self.selected_device()
        if dev is not None and not dev.get('connected', True):
            self.log_line(f"Skipped command: device '{dev['name']}' is {dev.get('status', 'disconnected')}.")
            return None
        needs_admin = True
        for m in getattr(self.device_manager, 'matches', []):
            if dev and m.device_id == dev.get('id'):
                needs_admin = bool(m.requires_admin)
                break
        if dev is not None and not getattr(self.device_manager, 'matches', []):
            needs_admin = bool(dev.get('requires_admin', True))
        if needs_admin and not is_admin():
            self.ui.alert('Administrator required', 'Restart the app as administrator to write directly to hardware.')
            return None
        did = dev['id'] if dev else 'clevo_internal_kb'
        self.log_line(('> ' + ' '.join(args)))
        try:
            if args == ['backlight', 'on']:
                self.coordinator.set_lighting_state(did, True, wait=wait)
            elif args == ['backlight', 'off']:
                self.coordinator.set_lighting_state(did, False, wait=wait)
            elif len(args) >= 2 and args[0] in ('colour', 'lightbar'):
                self.coordinator.set_color(did, hex_to_rgb(args[1]), wait=wait)
        except Exception as e:
            self.ui.alert('Hardware command failed', str(e))
        return None

    def apply_static(self):
        self.previous_color = '%02X' * 3 % self.rgb
        self.animator.stop()
        self.active_effect_id = None
        self.effect_paused = False
        was_off = not self.light_on
        self.light_on = True
        self.preferences.update({'lastMode': 'static', 'color': ('%02X' * 3 % self.rgb), 'brightness': int(self.bright.get())})
        if was_off:
            self.go(['backlight', 'on'])
            self.after(350, (lambda: self.animator.transition_static(self.scaled_hex())))
        else:
            self.animator.transition_static(self.scaled_hex())
            self._reschedule_ui_pump(fast=True)
        if hasattr(self, 'ui'):
            self.ui.update_selection()
            self.ui.update_lighting_button()
            self.ui.draw_keyboard_previews()
        self.refresh_tray_menu()

    def _effect_params(self, effect_id):
        if effect_id not in self.effect_settings:
            params = default_parameters(effect_id)
            if 'speed' in params:
                try:
                    params['speed'] = max(1, min(1000, int(self.preferences.get('defaultSpeed', 100))))
                except (TypeError, ValueError):
                    params['speed'] = 100
            self.effect_settings[effect_id] = params
        return self.effect_settings[effect_id]

    def refresh_effect_options(self):
        if hasattr(self, 'ui'):
            self.ui.refresh_effects()
            return None

    def start_theme(self, _event=None, effect_id=None, _after_light=False):
        effect = self.effect_by_id.get(effect_id) if effect_id else EFFECT_BY_NAME.get(getattr(self, 'theme', tk.StringVar()).get())
        if not effect:
            return None
        was_off = not self.light_on
        effect_id = effect['id']
        self.selected_effect_id = effect_id
        self.active_effect_id = effect_id
        self.effect_paused = False
        self.light_on = True
        self.queue_save_effects()
        self.select_effect_controls(effect_id)
        params = dict(self._effect_params(effect_id))
        params['speed'] = int(round(float(self.speed.get())))
        if 'once' in params:
            params['once'] = self.once.get()
        self.preferences.update({'lastMode': 'theme', 'color': ('%02X' * 3 % self.rgb), 'brightness': int(self.bright.get())})
        self.animator.start(effect_id, ('#%02X%02X%02X' % self.rgb), self.bright.get(), params, send_hardware=(not was_off))
        self._reschedule_ui_pump(fast=True)
        if was_off:
            self.go(['backlight', 'on'])
            self.after(350, (lambda: self.start_theme(effect_id=effect_id, _after_light=True)))
        else:
            self.log_line((('Started ' + effect['name']) + ' · Universal Independent RGB output.'))
        if hasattr(self, 'ui'):
            self.ui.update_selection()
            self.ui.update_lighting_button()
            self.ui.draw_keyboard_previews()
        self.refresh_tray_menu()

    def select_effect_controls(self, effect_id):
        effect = self.effect_by_id[effect_id]
        params = self._effect_params(effect_id)
        self.effect_info.set(((effect['description'] + '  ·  ') + effect['category']))
        self._updating_controls = True
        self.speed.set(params.get('speed', 100))
        self.once.set(bool(params.get('once', False)))
        self._updating_controls = False
        self.speed_value.set(f"{params.get('speed', 100)} / 1000" if 'speed' in params else '—')
        if hasattr(self, 'ui'):
            self.ui.show_effect_parameters(effect, params)

    def set_effect_parameter(self, key, value):
        if not self.selected_effect_id:
            return None
        params = self._effect_params(self.selected_effect_id)
        try:
            clean = validate_parameters(self.selected_effect_id, {**params, key: value})
        except (TypeError, ValueError):
            return None
        if clean.get(key) == params.get(key):
            return None
        params.update(clean)
        self.queue_save_effects()
        if hasattr(self, 'ui') and key in ('random_after_cycle', 'random_color_mode', 'random_transition'):
            self.ui.refresh_effect_parameter_visibility()
        if self.active_effect_id == self.selected_effect_id:
            reset_cycle = key in ('auto_color', 'random_after_cycle', 'random_color_mode', 'random_palette', 'random_min_intensity', 'avoid_consecutive_repeat', 'speed', 'bpm', 'color_a')
            self.animator.update(params=params, brightness=self.bright.get(), base_color=('#%02X%02X%02X' % self.rgb), reset_auto_color_cycle=reset_cycle)
            return None

    def on_speed(self, _value=None):
        if (getattr(self, '_updating_controls', False) or not self.selected_effect_id):
            return None
        params = self._effect_params(self.selected_effect_id)
        if 'speed' not in params:
            return None
        params['speed'] = int(round(float(self.speed.get())))
        if hasattr(self, 'speed_value'):
            self.speed_value.set(f"{params['speed']} / 1000")
        self.queue_save_effects()
        if self.active_effect_id == self.selected_effect_id:
            self.animator.update(params=params, reset_auto_color_cycle=bool(params.get('auto_color')))
            return None

    def on_once(self):
        if not self.selected_effect_id:
            return None
        params = self._effect_params(self.selected_effect_id)
        if 'once' not in params:
            return None
        params['once'] = self.once.get()
        self.queue_save_effects()
        if self.active_effect_id == self.selected_effect_id:
            self.animator.update(params=params)
            return None

    def on_brightness(self, _value=None):
        if not self.light_on:
            self.set_preview('#252A36')
            return None
        self.preferences['brightness'] = int(self.bright.get())
        self.queue_save_effects()
        if self.active_effect_id:
            self.animator.update(brightness=self.bright.get())
            return None
        if getattr(self, '_brightness_job', None):
            try:
                self.after_cancel(self._brightness_job)
            except tk.TclError:
                pass
        self._brightness_job = self.after(140, self.apply_static)
        return None

    def toggle_effect_favorite(self, effect_id):
        if effect_id in self.effect_favorites:
            self.effect_favorites.remove(effect_id)
        else:
            self.effect_favorites.add(effect_id)
        self.queue_save_effects()
        self.ui.refresh_effects()
        self.ui.refresh_favorite_effects()

    def toggle_lighting(self):
        if self.light_on:
            self.animator.stop()
            self.active_effect_id = None
            self.effect_paused = False
            self.light_on = False
            self.go(['backlight', 'off'])
            self.set_preview('#252A36')
        else:
            self.light_on = True
            self.go(['backlight', 'on'])
            mode = self.preferences.get('lastMode', 'static')
            if mode == 'theme':
                self.after(350, (lambda: self.start_theme(effect_id=self.selected_effect_id)))
            else:
                self.after(350, self.apply_static)
        if hasattr(self, 'ui'):
            self.ui.update_selection()
            self.ui.update_lighting_button()
            self.ui.draw_keyboard_previews()
        self.refresh_tray_menu()

    def start_sleep_timer(self, seconds):
        if not self.preferences.get('sleepTimerEnabled', False):
            raise ValueError('Enable the sleep timer in Settings first.')
        seconds = max(60, min(86400, int(seconds)))
        lighting_off_for_sleep = self.sleep_timer_lighting_off
        self.cancel_sleep_timer()
        self.sleep_timer_lighting_off = lighting_off_for_sleep
        self.sleep_timer_duration = seconds
        self.sleep_timer_remaining = float(seconds)
        self.sleep_timer_idle = False
        self.sleep_timer_state = 'running'
        self._tray_status_update_at = 0.0
        self._schedule_sleep_timer_tick()
        self.ui.refresh_sleep_timer()
        self.refresh_tray_menu()

    def pause_sleep_timer(self):
        if self.sleep_timer_state != 'running':
            return None
        if self._sleep_timer_job:
            try:
                self.after_cancel(self._sleep_timer_job)
            except tk.TclError:
                pass
        self._sleep_timer_job = None
        self.sleep_timer_state = 'paused'
        self.ui.refresh_sleep_timer()
        self.refresh_tray_menu()

    def resume_sleep_timer(self):
        if self.sleep_timer_state != 'paused':
            return None
        if not self.preferences.get('sleepTimerEnabled', False):
            raise ValueError('Enable the sleep timer in Settings first.')
        self.sleep_timer_state = 'running'
        self._schedule_sleep_timer_tick()
        self.ui.refresh_sleep_timer()
        self.refresh_tray_menu()

    def cancel_sleep_timer(self):
        if self._sleep_timer_job:
            try:
                self.after_cancel(self._sleep_timer_job)
            except tk.TclError:
                pass
        self._sleep_timer_job = None
        self.sleep_timer_duration = 0
        self.sleep_timer_remaining = 0.0
        self.sleep_timer_idle = False
        self.sleep_timer_lighting_off = False
        self.sleep_timer_state = 'inactive'
        if hasattr(self, 'ui'):
            self.ui.refresh_sleep_timer()
        self.refresh_tray_menu()

    def _schedule_sleep_timer_tick(self):
        if self._sleep_timer_job:
            try:
                self.after_cancel(self._sleep_timer_job)
            except tk.TclError:
                pass
        self._sleep_timer_job = self.after(1000, self._sleep_timer_tick)

    def _sleep_timer_tick(self):
        self._sleep_timer_job = None
        if self.sleep_timer_state != 'running' or self.sleep_timer_duration <= 0:
            return None
        try:
            idle = self.system_idle_seconds()
        except OSError as exc:
            self._sleep_timer_error(exc)
        else:
            self.sleep_timer_idle = idle >= 0.5
            self.sleep_timer_remaining = max(0.0, (self.sleep_timer_duration - idle))
            if self.sleep_timer_lighting_off and idle < 0.5:
                self.sleep_timer_lighting_off = False
                self.toggle_lighting()
                self.sleep_timer_remaining = float(self.sleep_timer_duration)
            elif self.sleep_timer_remaining <= 0 and not self.sleep_timer_lighting_off and self.light_on:
                self.toggle_lighting()
                self.sleep_timer_lighting_off = True
            self.ui.refresh_sleep_timer()
            now = time.monotonic()
            if now >= self._tray_status_update_at:
                self.refresh_tray_menu()
                self._tray_status_update_at = now + 1.0
            self._schedule_sleep_timer_tick()
        return None

    def system_idle_seconds(self):
        if os.name != 'nt':
            raise OSError('Windows system-idle detection is only available on Windows.')
        class LASTINPUTINFO(ctypes.Structure):
            _fields_ = [('cbSize', ctypes.c_uint), ('dwTime', ctypes.c_uint)]

        info = LASTINPUTINFO()
        info.cbSize = ctypes.sizeof(LASTINPUTINFO)
        user32 = ctypes.windll.user32
        user32.GetLastInputInfo.argtypes = [ctypes.POINTER(LASTINPUTINFO)]
        user32.GetLastInputInfo.restype = ctypes.c_bool
        if not user32.GetLastInputInfo(ctypes.byref(info)):
            raise ctypes.WinError(ctypes.get_last_error())
        kernel32 = ctypes.windll.kernel32
        kernel32.GetTickCount.restype = ctypes.c_uint
        now = (kernel32.GetTickCount() & 4294967295)
        elapsed_ms = ((now - info.dwTime) & 4294967295)
        return elapsed_ms / 1000.0

    def _sleep_timer_error(self, exc):
        self.log_line(('System idle timer stopped: ' + str(exc)))
        self.cancel_sleep_timer()
        self.preferences['sleepTimerEnabled'] = False
        self.save_effect_settings()
        if hasattr(self, 'ui') and hasattr(self.ui, 'sleep_timer_enabled_var'):
            self.ui.sleep_timer_enabled_var.set(False)
            self.ui.refresh_sleep_timer()
        try:
            self.ui.alert('Sleep timer stopped', f"Windows idle time could not be read. The timer was canceled.\n\n{exc}")
        except tk.TclError:
            pass

    def _finish_sleep_timer(self):
        if self.light_on:
            self.toggle_lighting()
            self.sleep_timer_lighting_off = True
            return None

    def restore_last_lighting(self):
        if not self.light_on:
            return None
        brightness = int(self.preferences.get('brightness', self.preferences.get('defaultBrightness', 100)))
        self.bright.set(max(5, min(100, brightness)))
        color = self.preferences.get('color')
        if isinstance(color, str) and len(color.lstrip('#')) == 6:
            self.set_colour([int(color.lstrip('#')[i:(i + 2)], 16) for i in (0, 2, 4)])
        if self.preferences.get('lastMode') == 'theme':
            self.start_theme(effect_id=self.selected_effect_id)
            return None
        self.apply_static()

    def update_preference(self, key, value):
        if key != 'appearance' and self.preferences.get(key) == value:
            return None
        self.preferences[key] = value
        if key == 'appearance' and hasattr(self, 'ui'):
            self.ui.set_appearance(value)
        if key in ('defaultBrightness', 'defaultEffect', 'defaultColor', 'defaultSpeed'):
            self.queue_save_effects()
            return None
        self.save_effect_settings()

    def settings_backup_document(self):
        preferences = dict(DEFAULT_SETTINGS)
        for key in SETTING_KEYS:
            if not key in self.preferences:
                continue
            preferences[key] = self.preferences[key]
        preferences['launchOnStartup'] = self.is_startup_enabled()
        return {'format': 'g6kf-rgb-settings', 'version': 1, 'app': 'G6 KF RGB', 'preferences': preferences}

    def validate_settings_backup(self, document):
        if not isinstance(document, dict):
            raise ValueError('The JSON root must be an object.')
        if document.get('format') is not None:
            if (document.get('format') != 'g6kf-rgb-settings' or type(document.get('version')) is not int or document['version'] != 1):
                raise ValueError('This settings backup format or version is not supported.')
            if document.get('app') not in (None, 'G6 KF RGB'):
                raise ValueError('This backup belongs to a different application.')
            allowed_root = {'app', 'format', 'preferences', 'version'}
        else:
            allowed_root = {'effectId', 'favouriteEffects', 'favouritePresets', 'preferences', 'recentPresets', 'settings'}
        extra_root = (set(document) - allowed_root)
        if extra_root:
            raise ValueError(('Unsupported backup fields: ' + ', '.join(sorted(extra_root))))
        if 'effectId' in document and (not isinstance(document['effectId'], str) or document['effectId'] not in self.effect_by_id):
            raise ValueError("The backup's selected effect is not supported by this version.")
        if 'settings' in document:
            if not isinstance(document['settings'], dict):
                raise ValueError('Legacy effect settings must be an object.')
            for effect_id, params in document['settings'].items():
                if (effect_id not in self.effect_by_id or not isinstance(params, dict)):
                    raise ValueError('Legacy effect settings contain an unsupported effect or invalid values.')
                try:
                    validate_parameters(effect_id, params)
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"Invalid parameters for {effect_id}: {exc}") from exc
        for key in ('favouriteEffects', 'favouritePresets', 'recentPresets'):
            if not key in document:
                continue
            if isinstance(document[key], list) and not any(((not isinstance(item, str)) for item in document[key])):
                continue
            raise ValueError(f"Legacy {key} must be a list of names or IDs.")
        if 'favouriteEffects' in document and any((item not in self.effect_by_id for item in document['favouriteEffects'])):
            raise ValueError('Legacy favourite effects contain unsupported effect IDs.')
        if 'recentPresets' in document and len(document['recentPresets']) > 20:
            raise ValueError('Legacy recent presets contain too many entries.')
        prefs = document.get('preferences')
        if not isinstance(prefs, dict):
            raise ValueError('The backup must contain a preferences object.')
        prefs = {k: v for k, v in prefs.items() if k != 'engineMode'}
        extra = (set(prefs) - LEGACY_PREFERENCE_KEYS)
        if extra:
            raise ValueError(('Unsupported preference fields: ' + ', '.join(sorted(extra))))
        clean = dict(DEFAULT_SETTINGS)
        for key in SETTING_KEYS:
            if not key in prefs:
                continue
            clean[key] = prefs[key]
        for key in ('launchOnStartup', 'startMinimized', 'minimizeToTray', 'closeToTray', 'pageTransitions', 'restoreLastLighting', 'rememberLastEffect', 'sleepTimerEnabled'):
            if type(clean[key]) is not bool:
                raise ValueError(f"{key} must be true or false.")
        if clean['appearance'] not in ('dark', 'light'):
            raise ValueError("appearance must be 'dark' or 'light'.")
        brightness = clean['defaultBrightness']
        if type(brightness) is not int or not (5 <= brightness <= 100):
            raise ValueError('defaultBrightness must be a whole number from 5 to 100.')
        speed = clean['defaultSpeed']
        if type(speed) is not int or not (1 <= speed <= 1000):
            raise ValueError('defaultSpeed must be a whole number from 1 to 1000.')
        duration = clean['sleepTimerDurationMinutes']
        if type(duration) is not int or not (1 <= duration <= 1440):
            raise ValueError('sleepTimerDurationMinutes must be a whole number from 1 to 1440.')
        effect = clean['defaultEffect']
        if not isinstance(effect, str):
            raise ValueError('defaultEffect must identify a registered effect.')
        names = {item['name']: item['id'] for item in self.EFFECTS}
        if effect in names:
            effect = names[effect]
        resolved_def, _ = resolve_legacy_effect(effect)
        if resolved_def:
            effect = resolved_def
        if effect not in self.effect_by_id:
            raise ValueError("defaultEffect is not in this version's single-zone effect library.")
        clean['defaultEffect'] = effect
        colour = clean['defaultColor']
        if (not isinstance(colour, str) or not re.fullmatch('#?[0-9A-Fa-f]{6}', colour)):
            raise ValueError('defaultColor must be a six-digit HEX colour.')
        clean['defaultColor'] = colour.lstrip('#').upper()
        if 'brightness' in prefs:
            if type(prefs['brightness']) is not int or not (5 <= prefs['brightness'] <= 100):
                raise ValueError('Legacy brightness must be a whole number from 5 to 100.')
        if 'color' in prefs and (not isinstance(prefs['color'], str) or not re.fullmatch('#?[0-9A-Fa-f]{6}', prefs['color'])):
            raise ValueError('Legacy colour must be a six-digit HEX value.')
        if 'lastMode' in prefs and prefs['lastMode'] not in ('static', 'theme'):
            raise ValueError('Legacy lighting mode is unsupported.')
        return clean

    def settings_import_preview(self, preferences):
        labels = (('launchOnStartup', 'Launch with Windows'), ('startMinimized', 'Start minimized to tray'), ('minimizeToTray', 'Minimize to tray'), ('closeToTray', 'Close to tray'), ('pageTransitions', 'Animate page changes'), ('restoreLastLighting', 'Restore previous lighting'), ('rememberLastEffect', 'Remember last-used effect'), ('appearance', 'Appearance'), ('sleepTimerEnabled', 'Sleep timer enabled'), ('sleepTimerDurationMinutes', 'Idle duration, minutes'), ('defaultBrightness', 'Default brightness'), ('defaultEffect', 'Default effect'), ('defaultColor', 'Default colour'), ('defaultSpeed', 'Default effect speed'))
        lines = ['Review these settings before they are applied. Missing values use G6 KF RGB defaults:', '']
        for key, label in labels:
            value = preferences[key]
            if key == 'defaultEffect':
                value = self.effect_by_id[value]['name']
            elif key == 'defaultColor':
                value = '#' + value
            elif key == 'appearance':
                value = (value.title() + ' mode')
            elif isinstance(value, bool):
                value = 'On' if value else 'Off'
            elif key in ('defaultBrightness',):
                value = f"{value}%"
            elif key == 'defaultSpeed':
                value = str(value)
            lines.append(f"{label}: {value}")
        lines.extend(('', 'Windows startup may be updated. Current active lighting is not changed.'))
        return """
""".join(lines)

    def _settings_file_document(self, preferences):
        self._snapshot_device_state()
        return {
            'parameterScale': 3,
            'effectId': self.selected_effect_id,
            'settings': self.effect_settings,
            'schedules': self.schedules,
            'preferences': preferences,
            'favouriteEffects': sorted(self.effect_favorites),
            'favouritePresets': sorted(self.preset_favorites),
            'recentPresets': self.preset_recent,
            'selectedDevice': self.device_manager.selected_device_id if hasattr(self, 'device_manager') else None,
            'deviceStates': self.device_manager.export_states() if hasattr(self, 'device_manager') else {},
            'devicePresets': getattr(self, 'device_presets', {}),
        }

    def apply_imported_settings(self, preferences):
        clean = self.validate_settings_backup({'format': 'g6kf-rgb-settings', 'version': 1, 'app': 'G6 KF RGB', 'preferences': preferences})
        candidate = dict(self.preferences)
        candidate.update(clean)
        startup_before = self.is_startup_enabled()
        startup_changed = startup_before != clean['launchOnStartup']
        if startup_changed:
            self._write_startup_registry(clean['launchOnStartup'])
        try:
            atomic_write_json(EFFECT_FILE, self._settings_file_document(candidate))
        except OSError as exc:
            if startup_changed:
                try:
                    self._write_startup_registry(startup_before)
                except OSError as rollback:
                    raise RuntimeError(f"Settings were not saved, and Windows startup could not be restored: {rollback}") from exc
            raise
        else:
            self.preferences = candidate
            self.refresh_devices(async_mode=False)
            self.ui.refresh_preferences()
            if not clean['sleepTimerEnabled']:
                self.cancel_sleep_timer()
            elif self.sleep_timer_state != 'inactive':
                self.cancel_sleep_timer()
            self.ui.refresh_connection()
            self.log_line('Settings backup imported and saved.')

    def reset_preferences(self):
        self.ui.confirm('Restore defaults', 'Reset startup and lighting preferences? Your presets and effect settings will stay saved.', self._reset_preferences_now, yes_text='Restore defaults', danger=True)

    def _reset_preferences_now(self):
        try:
            if self.is_startup_enabled():
                self._write_startup_registry(False)
        except OSError as exc:
            self.ui.alert('Restore defaults', f"Could not disable Windows startup.\n\n{exc}")
            return None
        preserved = {key: self.preferences[key] for key in ('brightness', 'color', 'lastMode') if key in self.preferences}
        self.preferences = {**DEFAULT_SETTINGS, **preserved, 'lastMode': preserved.get('lastMode', 'static')}
        self.cancel_sleep_timer()
        self.bright.set(100)
        self.save_effect_settings()
        self.ui.refresh_preferences()
        self.ui.refresh_connection()
        self.ui.notify('Preferences restored to defaults.', 'ok')

    def is_startup_enabled(self):
        if os.name != 'nt':
            return False
        try:
            import winreg
            key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, 'Software\\Microsoft\\Windows\\CurrentVersion\\Run', 0, winreg.KEY_READ)
            value, _ = winreg.QueryValueEx(key, 'G6KF RGB')
            winreg.CloseKey(key)
            return bool(value)
        except OSError:
            return False

    def set_startup(self, enabled):
        if os.name != 'nt':
            self.ui.alert('Windows startup', 'This option is available on Windows.', kind='info')
            self.ui.refresh_preferences()
            return None
        try:
            self._write_startup_registry(enabled)
            self.preferences['launchOnStartup'] = bool(enabled)
            self.save_effect_settings()
            self.ui.refresh_preferences()
            self.log_line('Windows startup setting updated.')
        except OSError as exc:
            self.preferences['launchOnStartup'] = False
            self.ui.refresh_preferences()
            self.ui.alert('Windows startup', str(exc))
        return None

    def _write_startup_registry(self, enabled):
        if os.name != 'nt':
            raise OSError('Windows startup is only available on Windows.')
        import winreg
        key = winreg.CreateKey(winreg.HKEY_CURRENT_USER, 'Software\\Microsoft\\Windows\\CurrentVersion\\Run')
        try:
            if enabled:
                command = f"\"{sys.executable}\"" if getattr(sys, 'frozen', False) else f"\"{sys.executable}\" \"{Path(__file__).resolve()}\""
                winreg.SetValueEx(key, 'G6KF RGB', 0, winreg.REG_SZ, command)
            else:
                try:
                    winreg.DeleteValue(key, 'G6KF RGB')
                except FileNotFoundError:
                    pass
        finally:
            winreg.CloseKey(key)

    def load_effect_settings(self):
        try:
            with open(EFFECT_FILE, encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
            return {}
        except Exception:
            return {}

    def queue_save_effects(self):
        if self._effect_save_job:
            try:
                self.after_cancel(self._effect_save_job)
            except tk.TclError:
                pass
        self._effect_save_job = self.after(300, self.save_effect_settings)

    def save_effect_settings(self):
        self._effect_save_job = None
        try:
            atomic_write_json(EFFECT_FILE, self._settings_file_document(self.preferences))
        except OSError as exc:
            self.log_line(('Could not save effect settings: ' + str(exc)))
        return None

    # ---- schedules: real automatic switching while the app (or its tray icon) is running ----
    def schedule_target_label(self, schedule):
        if schedule['action'] == 'effect':
            effect = self.effect_by_id.get(schedule['target'])
            return effect['name'] if effect else schedule['target'] + ' (unavailable)'
        if schedule['action'] == 'preset' and schedule['target'] not in self.presets:
            return schedule['target'] + ' (deleted)'
        return schedule['target']

    def save_schedule(self, name, time_text, days, action, target, enabled=True, schedule_id=None, date=None):
        """Validate and store a schedule; raises ValueError with a friendly message."""
        if schedule_id is None and len(self.schedules) >= schedules.MAX_SCHEDULES:
            raise ValueError('You can have at most %d schedules.' % schedules.MAX_SCHEDULES)
        new_id = schedule_id or schedules.new_id(self.schedules)
        clean = schedules.build(name, time_text, days, action, target, enabled, new_id, date)
        if schedule_id is None:
            self.schedules.append(clean)
        else:
            self.schedules = [clean if item['id'] == schedule_id else item for item in self.schedules]
        self.save_effect_settings()
        return new_id

    def delete_schedule(self, schedule_id):
        self.schedules = [item for item in self.schedules if item['id'] != schedule_id]
        self._schedule_fired.pop(schedule_id, None)
        self.save_effect_settings()

    def toggle_schedule(self, schedule_id):
        for item in self.schedules:
            if item['id'] == schedule_id:
                item['enabled'] = not item['enabled']
        self.save_effect_settings()

    def duplicate_schedule(self, schedule_id):
        source = next((item for item in self.schedules if item['id'] == schedule_id), None)
        if source is None or len(self.schedules) >= schedules.MAX_SCHEDULES:
            raise ValueError('You can have at most %d schedules.' % schedules.MAX_SCHEDULES)
        copy = schedules.duplicate(source, self.schedules)
        self.schedules.append(copy)
        self.save_effect_settings()
        return copy['id']

    def run_schedule_now(self, schedule_id):
        item = next((entry for entry in self.schedules if entry['id'] == schedule_id), None)
        if item is not None:
            self._schedule_fired[schedule_id] = datetime.now().strftime('%Y-%m-%d %H:%M')
            self._run_schedule(item)

    # ---- presets addressed by name (used by the Presets page cards) ----
    def create_preset(self, name, hex_value):
        name = preset_model.validate_name(name, self.presets)
        self.presets[name] = preset_model.normalize_hex(hex_value)
        self.persist()
        self.refresh_presets()
        return name

    def edit_preset(self, old_name, new_name, hex_value):
        if old_name not in self.presets:
            raise ValueError('That preset no longer exists.')
        new_name = preset_model.validate_name(new_name, self.presets, ignore=old_name)
        hex_value = preset_model.normalize_hex(hex_value)
        if new_name != old_name:
            self.presets = {(new_name if key == old_name else key): value for key, value in self.presets.items()}
            if old_name in self.preset_favorites:
                self.preset_favorites.discard(old_name)
                self.preset_favorites.add(new_name)
            self.preset_recent = [new_name if item == old_name else item for item in self.preset_recent]
            for item in self.schedules:
                if item['action'] == 'preset' and item['target'] == old_name:
                    item['target'] = new_name
        self.presets[new_name] = hex_value
        self.persist()
        self.queue_save_effects()
        self.save_effect_settings()
        self.refresh_presets()
        return new_name

    def duplicate_preset_named(self, name):
        if name not in self.presets:
            raise ValueError('That preset no longer exists.')
        copy = preset_model.unique_copy_name(name, self.presets)
        self.presets[copy] = self.presets[name]
        self.persist()
        self.refresh_presets()
        return copy

    def delete_preset_named(self, name):
        if name not in self.presets:
            return None
        del self.presets[name]
        self.preset_favorites.discard(name)
        self.preset_recent = [item for item in self.preset_recent if item != name]
        self.persist()
        self.queue_save_effects()
        self.refresh_presets()

    def toggle_preset_favorite_named(self, name):
        if name not in self.presets:
            return None
        if name in self.preset_favorites:
            self.preset_favorites.discard(name)
        else:
            self.preset_favorites.add(name)
        self.queue_save_effects()
        self.refresh_presets()

    def apply_preset_named(self, name):
        hex_value = str(self.presets.get(name, '')).lstrip('#')
        if len(hex_value) != 6:
            return False
        self.set_colour([int(hex_value[i:(i + 2)], 16) for i in (0, 2, 4)])
        self.apply_static()
        self.preset_recent = ([name] + [item for item in self.preset_recent if item != name])[:5]
        did = self.device_manager.selected_device_id if hasattr(self, 'device_manager') else None
        if did:
            self.device_presets[did] = name
        self.queue_save_effects()
        if hasattr(self, 'ui'):
            self.ui.refresh_preset_quick_access()
        self.refresh_tray_menu()
        return True

    def _run_schedule(self, item):
        action = item['action']
        self.log_line(f"Schedule '{item['name']}' running: {schedules.ACTIONS[action]}.")
        if action == 'effect':
            if item['target'] not in self.effect_by_id:
                self.log_line(f"Schedule '{item['name']}' skipped: effect is not available.")
                return None
            self.start_theme(effect_id=item['target'])
        elif action == 'preset':
            if not self.apply_preset_named(item['target']):
                self.log_line(f"Schedule '{item['name']}' skipped: preset '{item['target']}' no longer exists.")
        elif action == 'on':
            if not self.light_on:
                self.toggle_lighting()
        elif action == 'off':
            if self.light_on:
                self.toggle_lighting()

    def _schedule_tick(self):
        self._schedule_job = None
        try:
            now = datetime.now()
            for item in schedules.due(self.schedules, now, self._schedule_fired):
                self._schedule_fired[item['id']] = now.strftime('%Y-%m-%d %H:%M')
                try:
                    self._run_schedule(item)
                except Exception as exc:
                    self.log_line(f"Schedule '{item['name']}' failed: {exc}")
                if item.get('date'):
                    item['enabled'] = False      # one-time schedules switch themselves off after running
                    self.save_effect_settings()
                if hasattr(self, 'ui'):
                    self.ui.refresh_schedule_dashboard()
        finally:
            try:
                self._schedule_job = self.after(15000, self._schedule_tick)
            except tk.TclError:
                pass

    def stop_effect(self):
        self.animator.stop()
        self.active_effect_id = None
        self.effect_paused = False
        self.set_preview(('#%02X%02X%02X' % self.rgb))
        if hasattr(self, 'ui'):
            self.ui.update_selection()
            self.ui.update_lighting_button()
            self.ui.draw_keyboard_previews()
        self.refresh_tray_menu()
        self.log_line('Lighting effect stopped.')

    def pause_effect(self):
        if not self.active_effect_id:
            return None
        self.animator.pause()
        self.effect_paused = True
        if hasattr(self, 'ui'):
            self.ui.update_selection()
        self.refresh_tray_menu()

    def resume_effect(self):
        if not self.active_effect_id:
            return None
        self.animator.resume()
        self.effect_paused = False
        if hasattr(self, 'ui'):
            self.ui.update_selection()
        self.refresh_tray_menu()

    def log_line(self, s):
        def f():
            if hasattr(self, 'ui'):
                self.ui.status_text.set(s[-220:])
                self.ui.refresh_connection()
            low = s.lower()
            if 'does not support' in low or 'not supported' in low:
                self.ui.alert('Unsupported', s, kind='warn')
            if 'cannot load' in low:
                self.ui.alert('DLL problem', s)
                return None

        self.post_ui(f)

    def load_presets(self):
        defaults = {'Red': 'FF0000', 'Cyan': '00FFFF', 'Purple': '7C5CFF'}
        try:
            with open(PRESET_FILE, encoding='utf-8') as f:
                data = json.load(f)
            if not isinstance(data, dict):
                return defaults
            # a saved file is authoritative: presets the user deleted must not come back on restart
            return {str(k): str(v).lstrip('#').upper() for k, v in data.items() if isinstance(k, str) and isinstance(v, str) and preset_model.HEX_RE.match(v)}
        except Exception:
            return defaults

    def refresh_presets(self):
        if hasattr(self, 'ui'):
            self.ui.refresh_preset_cards()
        self.refresh_tray_menu()

    def persist(self):
        os.makedirs(os.path.dirname(PRESET_FILE), exist_ok=True)
        with open(PRESET_FILE, 'w', encoding='utf-8') as f:
            json.dump(self.presets, f, indent=2)

    def make_tray_image(self):
        try:    # the official app icon (assets/g6kf_icon_256.png); the drawn fallback below keeps the tray working without it
            with Image.open(ICON_PNG) as icon:
                return icon.convert('RGBA').resize((64, 64), Image.LANCZOS)
        except (OSError, ValueError):
            pass
        image = Image.new('RGBA', (64, 64), (15, 17, 21, 255))
        draw = ImageDraw.Draw(image)
        draw.rounded_rectangle((5, 5, 59, 59), radius=13, fill=(124, 92, 255, 255))
        draw.ellipse((17, 17, 47, 47), fill=(255, 255, 255, 255))
        draw.ellipse((24, 24, 40, 40), fill=(124, 92, 255, 255))
        return image

    def _tray_dispatch(self, callback, *args):
        self.post_ui(lambda: self._run_tray_action(callback, *args))

    def _tray_action(self, callback, *args):
        return (lambda icon, item: self._tray_dispatch(callback, *args))

    def _run_tray_action(self, callback, *args):
        try:
            callback(*args)
        except Exception as exc:
            self.log_line(('System tray action failed: ' + str(exc)))
            try:
                self.ui.alert('G6 KF RGB', str(exc))
            except tk.TclError:
                pass
        self.refresh_tray_menu()

    def refresh_tray_menu(self, immediate=False):
        icon = getattr(self, 'tray_icon', None)
        if not icon or self.quitting:
            return
        if immediate:
            job = getattr(self, '_tray_menu_job', None)
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                self._tray_menu_job = None
            self._flush_tray_menu()
            return
        if getattr(self, '_tray_menu_job', None) is None:
            try:
                self._tray_menu_job = self.after(150, self._flush_tray_menu)
            except (tk.TclError, RuntimeError):
                self._flush_tray_menu()

    def _flush_tray_menu(self):
        self._tray_menu_job = None
        icon = getattr(self, 'tray_icon', None)
        if icon and not self.quitting:
            try:
                icon.update_menu()
            except (RuntimeError, AttributeError):
                pass

    def _tray_set_effect(self, effect_id):
        self.start_theme(effect_id=effect_id)

    def _tray_apply_preset(self, name):
        if not self.apply_preset_named(name):
            self.log_line(f"Preset '{name}' is no longer available.")

    def _tray_is_preset_active(self, name):
        if not self.light_on or self.active_effect_id is not None:
            return False
        hex_value = str(self.presets.get(name, '')).lstrip('#').upper()
        if not hex_value or hex_value != ('%02X%02X%02X' % self.rgb):
            return False
        if self.preset_recent and self.presets.get(self.preset_recent[0], '').lstrip('#').upper() == hex_value:
            return self.preset_recent[0] == name
        return True

    def _tray_preset_items(self):
        if not self.presets:
            return (pystray.MenuItem('No saved presets', None, enabled=False),)
        return tuple(
            pystray.MenuItem(
                name,
                self._tray_action(self._tray_apply_preset, name),
                checked=(lambda item, preset_name=name: self._tray_is_preset_active(preset_name)),
            )
            for name in self.presets
        )

    def _tray_apply_static_color(self):
        self.apply_static()

    def _tray_start_timer(self, seconds):
        self.preferences['sleepTimerEnabled'] = True
        self.preferences['sleepTimerDurationMinutes'] = max(1, (int(seconds) // 60))
        self.save_effect_settings()
        self.ui.refresh_preferences()
        self.start_sleep_timer(seconds)

    def _tray_cancel_timer(self):
        self.cancel_sleep_timer()
        self.preferences['sleepTimerEnabled'] = False
        self.save_effect_settings()
        if hasattr(self.ui, 'sleep_timer_enabled_var'):
            self.ui.sleep_timer_enabled_var.set(False)
        self.ui.refresh_sleep_timer()

    def _tray_timer_status(self, item):
        if self.sleep_timer_lighting_off:
            return 'Lighting off · resumes on activity'
        if self.sleep_timer_state == 'running':
            left = max(0, int(self.sleep_timer_remaining + 0.999))
            return f"Armed · {left // 60:02d}:{left % 60:02d} until idle"
        return 'No active timer'

    def start_tray_icon(self):
        cat_menus = []
        seen_cats = []
        for eff in self.EFFECTS:
            if eff['category'] not in seen_cats:
                seen_cats.append(eff['category'])
        for cat in seen_cats:
            items = tuple(
                pystray.MenuItem(
                    effect['name'],
                    self._tray_action(self._tray_set_effect, effect['id']),
                    checked=(lambda item, effect_id=effect['id']: self.selected_effect_id == effect_id),
                )
                for effect in self.EFFECTS if effect['category'] == cat
            )
            cat_menus.append(pystray.MenuItem(cat, pystray.Menu(*items)))
        effects = pystray.Menu(*cat_menus)
        quick_presets = pystray.Menu(self._tray_preset_items)
        durations = (1, 5, 10, 15, 20, 30, 45, 60, 90, 120)
        timer_items = [pystray.MenuItem((f"{minutes} minute" + ('' if minutes == 1 else 's')), self._tray_action(self._tray_start_timer, (minutes * 60))) for minutes in durations]
        timer_items.extend((pystray.Menu.SEPARATOR, pystray.MenuItem(self._tray_timer_status, None, enabled=(lambda item: self.sleep_timer_state == 'running')), pystray.MenuItem('Off Sleep Timer', (lambda icon, item: self._tray_dispatch(self._tray_cancel_timer)), enabled=(lambda item: self.sleep_timer_state != 'inactive' or bool(self.preferences.get('sleepTimerEnabled', False))))))
        menu = pystray.Menu(pystray.MenuItem((lambda item: 'Lighting: On' if self.light_on else 'Lighting: Off'), (lambda icon, item: self._tray_dispatch(self.toggle_lighting)), checked=(lambda item: self.light_on)), pystray.MenuItem('Effects', effects), pystray.MenuItem('Quick Presets', quick_presets), pystray.MenuItem('Apply current colour as static', (lambda icon, item: self._tray_dispatch(self._tray_apply_static_color))), pystray.MenuItem('Sleep timer', pystray.Menu(*timer_items)), pystray.Menu.SEPARATOR, pystray.MenuItem('Open Control Centre', (lambda icon, item: self._tray_dispatch(self.show_window)), default=True), pystray.MenuItem('Exit Application', (lambda icon, item: self._tray_dispatch(self.quit_app))))
        self.tray_icon = pystray.Icon('G6KF_RGB', self.make_tray_image(), 'G6 KF RGB', menu)
        self.tray_thread = threading.Thread(target=self.tray_icon.run, daemon=True, name='g6kf-tray')
        self.tray_thread.start()

    def hide_to_tray(self):
        ui = getattr(self, 'ui', None)
        if hasattr(self, 'animator'):
            self.animator.set_preview_visible(False)
        if ui is not None:
            ui.theme.notify_interaction(None)
            ui.capture_restore_snapshot()
            ui._window_visible = False
        self._set_alpha(0.0)
        self.withdraw()
        self.log_line('Application minimized to system tray. RGB effect continues running.')

    def _handle_minimize(self, event=None):
        if event is not None and getattr(event, 'widget', self) is not self:
            return None
        if self.preferences.get('minimizeToTray', False):
            try:
                if self.state() == 'iconic':
                    self.after_idle(self.hide_to_tray)
            except tk.TclError:
                pass

    def on_window_close(self):
        if self.preferences.get('closeToTray', True):
            self.hide_to_tray()
            return None
        self.quit_app()

    def show_window(self):
        if self.quitting:
            return None
        ui = getattr(self, 'ui', None)
        try:
            self._set_alpha(0.0)
            st = ''
            try:
                st = self.state()
            except tk.TclError:
                pass
            if st == 'withdrawn':
                self.deiconify()
            try:
                if self.state() != 'normal':
                    self.state('normal')
            except tk.TclError:
                pass
            if ui is not None:
                ui._show_continuity_overlay()
                ui.prepare_for_restore()
            self.update_idletasks()
            self.update()
            if ui is not None:
                ui._clear_continuity_overlay()
            self.lift()
        except tk.TclError:
            pass
        finally:
            self._set_alpha(1.0)
        try:
            self.focus_force()
        except Exception:
            pass
        # Schedule a short idle safety check so opacity can never stay stale if WM_SHOWWINDOW lagged
        if ui is not None:
            if ui._alpha_safety_job is not None:
                try:
                    self.after_cancel(ui._alpha_safety_job)
                except tk.TclError:
                    pass
            try:
                ui._alpha_safety_job = self.after(120, self._ensure_opaque)
            except tk.TclError:
                pass

    def _ensure_opaque(self):
        ui = getattr(self, 'ui', None)
        if ui is not None:
            ui._alpha_safety_job = None
        if not self.quitting:
            try:
                if self.state() == 'normal':
                    self._set_alpha(1.0)
            except tk.TclError:
                pass

    def quit_app(self):
        if self.quitting:
            return None
        self.quitting = True
        self.cancel_sleep_timer()
        for attr in ('_schedule_job', '_effect_save_job', '_brightness_job', '_tray_menu_job', '_ui_pump_job'):
            job = getattr(self, attr, None)
            if job:
                try:
                    self.after_cancel(job)
                except tk.TclError:
                    pass
                setattr(self, attr, None)
        self.preferences['sleepTimerEnabled'] = False
        self.save_effect_settings()
        if hasattr(self, 'ui') and hasattr(self.ui, 'shutdown'):
            try:
                self.ui.shutdown()
            except Exception:
                pass
        self.animator.close()
        if hasattr(self, 'coordinator'):
            try:
                self.coordinator.shutdown_all()
            except Exception:
                pass
        if self.tray_icon:
            try:
                self.tray_icon.stop()
            except Exception:
                pass
        self.destroy()

    def close(self):
        self.hide_to_tray()

def enable_high_dpi():
    """Ask Windows for native per-monitor scaling before Tk creates its HWND."""
    if os.name != 'nt':
        return None
    try:
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except (AttributeError, OSError):
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except (AttributeError, OSError):
            pass

def set_app_identity():
    """Give the process its own taskbar identity so Windows shows the G6 icon (and groups windows) instead of python's."""
    if os.name != 'nt':
        return
    try:
        import ctypes
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_USER_MODEL_ID)
    except (AttributeError, OSError):
        pass

if __name__ == "__main__":
    set_app_identity()
    enable_high_dpi()
    if os.name == 'nt' and not is_admin() and os.environ.get('G6KF_NO_RELAUNCH') != '1':
        relaunch_admin()
        sys.exit()
    app = App()
    app.mainloop()
