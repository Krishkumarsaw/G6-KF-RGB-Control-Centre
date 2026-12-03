"""Universal hardware discovery adapter and per-device state manager for the UI."""

import os
import re
import sys
import threading

_HEX_RE = re.compile(r'^[0-9A-F]{6}$')
DEFAULT_COLOR = '815CFF'
DEFAULT_BRIGHTNESS = 100


def _coerce_color(value, fallback=DEFAULT_COLOR):
    """Return a bare 6-digit uppercase HEX string, falling back when the value is unusable."""
    text = str(value if value is not None else '').strip().lstrip('#').upper()
    return text if _HEX_RE.match(text) else fallback


def _coerce_brightness(value, fallback=DEFAULT_BRIGHTNESS):
    """Clamp a brightness value to 0..100, falling back on non-numeric input."""
    try:
        return max(0, min(100, int(round(float(value)))))
    except (TypeError, ValueError):
        return fallback


def _normalize_state(state):
    """Build a validated per-device state dict. Never raises on malformed input."""
    return {
        'color': _coerce_color(state.get('color')),
        'brightness': _coerce_brightness(state.get('brightness')),
        'selected_effect_id': str(state.get('selected_effect_id') or 'breathe'),
        'active_effect_id': state.get('active_effect_id'),
        'light_on': bool(state.get('light_on', True)),
        'last_preset': state.get('last_preset'),
        'last_mode': state.get('last_mode', 'static'),
    }

_REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if _REPO_ROOT not in sys.path:
    sys.path.insert(0, _REPO_ROOT)

from engine.discovery import DiscoveryPipeline  # noqa: E402


def make_device(
    device_id,
    name,
    short_name=None,
    transport='Windows ACPI-WMI (WMBB)',
    zones='Single-Zone RGB',
    connected=True,
    controllable=True,
    status='Connected',
    instance_id='',
    engine_target='keyboard',
):
    return {
        'id': str(device_id),
        'name': str(name),
        'short_name': str(short_name or name),
        'transport': str(transport),
        'zones': str(zones),
        'connected': bool(connected),
        'controllable': bool(controllable),
        'status': str(status),
        'instance_id': str(instance_id),
        'engine_target': str(engine_target),
    }


class DeviceManager:
    """Discovers compatible RGB keyboard devices via DiscoveryPipeline and stores per-device state."""

    def __init__(self, engine_dir_hint=None, is_admin_fn=None, extra_probe=None):
        self.engine_dir_hint = engine_dir_hint
        self.is_admin_fn = is_admin_fn or (lambda: True)
        self.extra_probe = extra_probe
        self._lock = threading.Lock()
        self.devices = []              # Controllable devices shown in selector
        self.unsupported_devices = []  # Non-RGB external HID keyboards (read-only info)
        self.matches = []              # Matched DriverMatch descriptors for MultiDeviceCoordinator
        self.discovery_result = None
        self.selected_device_id = None
        self.device_states = {}        # device_id -> dict
        self._runtime_disconnected = set()
        self._probe_thread = None
        self._pipeline = DiscoveryPipeline()

    def set_device_connected(self, device_id, connected, reason=None):
        """Mark a device disconnected or reconnected safely (e.g. on hardware write failure or mock test)."""
        with self._lock:
            if connected:
                self._runtime_disconnected.discard(device_id)
            else:
                self._runtime_disconnected.add(device_id)
            for dev in self.devices:
                if dev['id'] == device_id:
                    dev['connected'] = bool(connected)
                    if not connected:
                        dev['status'] = reason or 'Disconnected'
                    else:
                        dev['status'] = reason or ('Connected' if self.is_admin_fn() else 'Needs admin')

    def detect_devices(self):
        """Run universal non-blocking hardware discovery across SMBIOS, ACPI-WMI, USB HID, and LampArray."""
        disc = self._pipeline.discover(
            context_overrides={'is_admin_fn': self.is_admin_fn}
        )
        controllable = []
        unsupported = list(disc.get('unsupported', []))
        matches = list(disc.get('matches', []))

        for dinfo in disc.get('devices', []):
            dev = dinfo.to_legacy_dict()
            if dev['id'] in self._runtime_disconnected:
                dev['connected'] = False
                dev['status'] = 'Disconnected'
            controllable.append(dev)

        if callable(self.extra_probe):
            try:
                for dev in self.extra_probe(self):
                    if dev and dev.get('controllable', True):
                        did = dev['id']
                        if did in self._runtime_disconnected:
                            dev['connected'] = False
                            dev['status'] = 'Disconnected'
                        controllable.append(dev)
                    elif dev:
                        unsupported.append(dev)
            except Exception:
                pass

        with self._lock:
            self.discovery_result = disc
            self.matches = matches
            self.devices = controllable
            self.unsupported_devices = unsupported
            valid_ids = {d['id'] for d in controllable}
            if self.selected_device_id not in valid_ids:
                self.selected_device_id = controllable[0]['id'] if controllable else None
        return list(controllable)

    def refresh_async(self, on_done=None):
        """Run device detection off the UI thread so the sidebar never freezes."""
        with self._lock:
            if self._probe_thread and self._probe_thread.is_alive():
                return

        def worker():
            devs = self.detect_devices()
            if callable(on_done):
                try:
                    on_done(devs)
                except Exception:
                    pass

        t = threading.Thread(target=worker, daemon=True, name='rgb-device-probe')
        with self._lock:
            self._probe_thread = t
        t.start()

    def get_selected_device(self):
        with self._lock:
            for d in self.devices:
                if d['id'] == self.selected_device_id:
                    return dict(d)
            return dict(self.devices[0]) if self.devices else None

    def select_device(self, device_id):
        with self._lock:
            for d in self.devices:
                if d['id'] == device_id:
                    self.selected_device_id = device_id
                    return dict(d)
        return None

    def save_state(self, device_id, state):
        if not device_id or not isinstance(state, dict):
            return
        with self._lock:
            self.device_states[str(device_id)] = _normalize_state(state)

    def load_state(self, device_id):
        with self._lock:
            raw = self.device_states.get(str(device_id))
            return dict(raw) if raw else None

    def export_states(self):
        with self._lock:
            return {k: dict(v) for k, v in self.device_states.items()}

    def import_states(self, raw):
        if not isinstance(raw, dict):
            return
        # Validate everything before touching live state: a malformed payload must
        # never wipe the per-device settings already in memory.
        imported = {
            str(did): _normalize_state(st)
            for did, st in raw.items()
            if isinstance(st, dict)
        }
        if not imported:
            return
        with self._lock:
            self.device_states.clear()
            self.device_states.update(imported)
