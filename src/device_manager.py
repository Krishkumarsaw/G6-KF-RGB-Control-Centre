"""Real Windows device detection, OEM engine/DLL discovery, and per-device state management."""

import ctypes
import glob
import os
import sys
import threading

try:
    import winreg
except ImportError:  # pragma: no cover
    winreg = None


def _base_dirs():
    dirs = []
    meipass = getattr(sys, '_MEIPASS', None)
    if meipass:
        dirs.append(meipass)
    if getattr(sys, 'frozen', False):
        dirs.append(os.path.dirname(os.path.abspath(sys.executable)))
    here = os.path.dirname(os.path.abspath(__file__))
    dirs.append(here)
    dirs.append(os.path.dirname(here))
    local_app = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
    dirs.append(os.path.join(local_app, 'G6KF_RGB'))
    out = []
    seen = set()
    for d in dirs:
        norm = os.path.normcase(os.path.abspath(d))
        if norm not in seen:
            seen.add(norm)
            out.append(d)
    return out


def locate_engine_assets(engine_dir_hint=None):
    """Locate CLEVO_KeyboardColour.exe and InsydeDCHU.dll automatically across bundle & OEM paths."""
    search_dirs = []
    if engine_dir_hint:
        search_dirs.append(engine_dir_hint)
    for b in _base_dirs():
        search_dirs.append(os.path.join(b, 'engine'))
        search_dirs.append(b)

    exe_path = None
    dll_path = None
    dll_source = 'Missing'

    for d in search_dirs:
        cand = os.path.join(d, 'CLEVO_KeyboardColour.exe')
        if os.path.isfile(cand):
            exe_path = cand
            break

    # 1. Bundled or local InsydeDCHU.dll beside engine EXE
    for d in search_dirs:
        cand = os.path.join(d, 'InsydeDCHU.dll')
        if os.path.isfile(cand):
            dll_path = cand
            dll_source = 'Bundled (Self-Contained)'
            break

    # 2. Automatic fallback to system-installed OEM Control Center / Windows DriverStore
    if not dll_path and os.name == 'nt':
        oem_candidates = [
            (r'C:\Program Files (x86)\ControlCenter\InsydeDCHU.dll', 'OEM Control Center'),
            (r'C:\Program Files (x86)\ControlCenter\DCHU\InsydeDCHU.dll', 'OEM Control Center'),
            (r'C:\Program Files\ControlCenter\InsydeDCHU.dll', 'OEM Control Center'),
        ]
        for path, label in oem_candidates:
            if os.path.isfile(path):
                dll_path = path
                dll_source = label
                break
        if not dll_path:
            ds_pattern = r'C:\Windows\System32\DriverStore\FileRepository\acpibridge*.inf*\InsydeDCHU.dll'
            matches = sorted(glob.glob(ds_pattern))
            if matches:
                dll_path = matches[-1]
                dll_source = 'Windows DriverStore'

    # Ensure child process can resolve InsydeDCHU.dll when located in OEM path
    if dll_path:
        dll_dir = os.path.dirname(dll_path)
        cur_path = os.environ.get('PATH', '')
        if dll_dir.lower() not in cur_path.lower():
            os.environ['PATH'] = dll_dir + os.pathsep + cur_path

    exe_dir = os.path.dirname(exe_path) if exe_path else (engine_dir_hint or os.path.join(_base_dirs()[0], 'engine'))
    return {
        'exe_path': exe_path,
        'exe_dir': exe_dir,
        'dll_path': dll_path,
        'dll_source': dll_source,
        'bundled': bool(exe_path and dll_path and dll_source == 'Bundled (Self-Contained)'),
    }


def _read_smbios():
    """Read real manufacturer / model from Windows SMBIOS Registry in microseconds."""
    info = {'manufacturer': '', 'product': '', 'family': ''}
    if os.name != 'nt' or winreg is None:
        return info
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\BIOS') as k:
            for field, reg_name in (('manufacturer', 'SystemManufacturer'), ('product', 'SystemProductName'), ('family', 'SystemFamily')):
                try:
                    val, _ = winreg.QueryValueEx(k, reg_name)
                    info[field] = str(val).strip()
                except OSError:
                    pass
    except OSError:
        pass
    return info


def _scan_keyboard_registry():
    """Scan active Windows keyboard class entries cleanly via Registry (non-blocking, no subprocess)."""
    internal = []
    external = []
    if os.name != 'nt' or winreg is None:
        return internal, external
    cls_key = r'SYSTEM\CurrentControlSet\Control\Class\{4D36E96B-E325-11CE-BFC1-08002BE10318}'
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, cls_key) as root:
            idx = 0
            while True:
                try:
                    sub = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not sub.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, sub) as k:
                        desc = ''
                        inst = ''
                        try:
                            desc = str(winreg.QueryValueEx(k, 'DriverDesc')[0]).strip()
                        except OSError:
                            pass
                        try:
                            inst = str(winreg.QueryValueEx(k, 'MatchingDeviceId')[0]).strip().upper()
                        except OSError:
                            pass
                        entry = {'name': desc or 'Keyboard Device', 'instance_id': inst}
                        if 'ACPI' in inst or 'PNP' in inst or 'PS2' in inst:
                            internal.append(entry)
                        elif inst and not any(e['name'] == entry['name'] and e['instance_id'] == inst for e in external):
                            external.append(entry)
                except OSError:
                    pass
    except OSError:
        pass
    return internal, external


def is_clevo_compatible_host(smbios, assets):
    mfr = (smbios.get('manufacturer') or '').upper()
    prod = (smbios.get('product') or '').upper()
    if any(tag in mfr or tag in prod for tag in ('GIGABYTE', 'CLEVO', 'SAGER', 'XMG', 'SCHENKER', 'SYSTEM76', 'TUXEDO', 'THUNDEROBOT', 'MECHREVO', 'COLORFUL')):
        return True
    return bool(assets.get('dll_path'))


def make_device(
    device_id,
    name,
    short_name=None,
    transport='CLEVO ACPI / DCHU',
    zones='Single Zone RGB',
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
    """Discovers compatible RGB keyboard devices and maintains per-device lighting state."""

    def __init__(self, engine_dir_hint=None, is_admin_fn=None, extra_probe=None):
        self.engine_dir_hint = engine_dir_hint
        self.is_admin_fn = is_admin_fn or (lambda: True)
        self.extra_probe = extra_probe
        self._lock = threading.Lock()
        self.assets = locate_engine_assets(engine_dir_hint)
        self.devices = []              # Controllable devices shown in selector
        self.unsupported_devices = []  # Detected non-CLEVO HID keyboards (read-only info)
        self.selected_device_id = None
        self.device_states = {}        # device_id -> dict
        self._runtime_disconnected = set()
        self._probe_thread = None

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
        """Synchronously inspect host SMBIOS, PnP registry, and engine assets."""
        assets = locate_engine_assets(self.engine_dir_hint)
        smbios = _read_smbios()
        internal_kbs, external_kbs = _scan_keyboard_registry()
        admin = bool(self.is_admin_fn())
        has_engine = bool(assets['exe_path'] and assets['dll_path'])

        controllable = []
        unsupported = []

        if is_clevo_compatible_host(smbios, assets) or os.name != 'nt':
            mfr = smbios.get('manufacturer') or 'GIGABYTE'
            prod = smbios.get('product') or 'G6 KF'
            full_name = f"{mfr} {prod} Keyboard".strip()
            short_name = f"{prod} Keyboard".strip() if prod else 'G6 KF Keyboard'
            inst = internal_kbs[0]['instance_id'] if internal_kbs else 'ACPI\\MSFT0001'
            disconnected = 'clevo_internal_kb' in self._runtime_disconnected
            if disconnected:
                conn, st = False, 'Disconnected'
            elif not assets['exe_path']:
                conn, st = False, 'Engine missing'
            elif not assets['dll_path']:
                conn, st = False, 'DCHU driver missing'
            elif not admin:
                conn, st = True, 'Needs admin'
            else:
                conn, st = True, 'Connected'
            controllable.append(make_device(
                device_id='clevo_internal_kb',
                name=full_name,
                short_name=short_name,
                transport=f"CLEVO ACPI · {assets['dll_source']}",
                zones='Single-Zone RGB',
                connected=conn,
                controllable=True,
                status=st,
                instance_id=inst,
                engine_target='keyboard',
            ))

        for ext in external_kbs:
            unsupported.append({
                'name': ext['name'],
                'instance_id': ext['instance_id'],
                'reason': 'Standard USB HID keyboard (no CLEVO RGB interface)',
            })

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
            self.assets = assets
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

        t = threading.Thread(target=worker, daemon=True, name='g6kf-device-probe')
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
            self.device_states[str(device_id)] = {
                'color': str(state.get('color', '815CFF')).lstrip('#').upper()[:6],
                'brightness': max(0, min(100, int(state.get('brightness', 100)))),
                'selected_effect_id': str(state.get('selected_effect_id') or 'breathe'),
                'active_effect_id': state.get('active_effect_id'),
                'light_on': bool(state.get('light_on', True)),
                'last_preset': state.get('last_preset'),
                'last_mode': state.get('last_mode', 'static'),
            }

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
        with self._lock:
            self.device_states.clear()
            for did, st in raw.items():
                if isinstance(st, dict):
                    self.device_states[str(did)] = {
                        'color': str(st.get('color', '815CFF')).lstrip('#').upper()[:6],
                        'brightness': max(0, min(100, int(st.get('brightness', 100)))),
                        'selected_effect_id': str(st.get('selected_effect_id') or 'breathe'),
                        'active_effect_id': st.get('active_effect_id'),
                        'light_on': bool(st.get('light_on', True)),
                        'last_preset': st.get('last_preset'),
                        'last_mode': st.get('last_mode', 'static'),
                    }
