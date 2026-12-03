"""Lightweight Win32 input-activity monitor for zone-wide Reactive RGB lighting effects."""

import ctypes
from ctypes import wintypes
import os
import threading
import time


_IS_WINDOWS = os.name == 'nt'

# ctypes.WINFUNCTYPE only exists on Windows, but this module is imported by the
# effect renderer and the UI on every platform. Build the struct field type
# conditionally so importing the module never depends on Win32 being present;
# only the listener thread itself (start()/_run()) is Windows-only.
_WNDPROC_TYPE = (
    ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
    if _IS_WINDOWS
    else ctypes.c_void_p
)


class _WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ('cbSize', wintypes.UINT),
        ('style', wintypes.UINT),
        ('lpfnWndProc', _WNDPROC_TYPE),
        ('cbClsExtra', ctypes.c_int),
        ('cbWndExtra', ctypes.c_int),
        ('hInstance', wintypes.HINSTANCE),
        ('hIcon', wintypes.HANDLE),
        ('hCursor', wintypes.HANDLE),
        ('hbrBackground', wintypes.HANDLE),
        ('lpszMenuName', wintypes.LPCWSTR),
        ('lpszClassName', wintypes.LPCWSTR),
        ('hIconSm', wintypes.HANDLE),
    ]


class _RAWINPUTDEVICE(ctypes.Structure):
    _fields_ = [
        ('usUsagePage', wintypes.USHORT),
        ('usUsage', wintypes.USHORT),
        ('dwFlags', wintypes.DWORD),
        ('hwndTarget', wintypes.HWND),
    ]


class _RAWINPUTHEADER(ctypes.Structure):
    _fields_ = [
        ('dwType', wintypes.DWORD),
        ('dwSize', wintypes.DWORD),
        ('hDevice', wintypes.HANDLE),
        ('wParam', wintypes.WPARAM),
    ]


class _LASTINPUTINFO(ctypes.Structure):
    _fields_ = [('cbSize', wintypes.UINT), ('dwTime', wintypes.DWORD)]


class ReactiveInputTracker:
    """Privacy-safe Win32 RawInput listener tracking keyboard/mouse event timing only (never logs keystrokes)."""

    WM_DESTROY = 0x0002
    WM_INPUT = 0x00FF
    RIM_TYPEMOUSE = 0
    RIM_TYPEKEYBOARD = 1

    def __init__(self):
        self._lock = threading.Lock()
        self._thread = None
        self._hwnd = None
        self._stop = False
        self._started = threading.Event()
        self._active = False
        self._last_key_at = 0.0
        self._last_mouse_at = 0.0
        self._events = []  # recent monotonic timestamps within 2.5s window for cadence estimation

    def start(self):
        if not _IS_WINDOWS or (self._thread and self._thread.is_alive()):
            return
        self._stop = False
        self._started.clear()
        self._thread = threading.Thread(target=self._run, daemon=True, name='g6kf-reactive-input')
        self._thread.start()
        self._started.wait(0.8)

    def stop(self):
        self._stop = True
        hwnd = self._hwnd
        if hwnd and _IS_WINDOWS:
            try:
                ctypes.windll.user32.PostMessageW(hwnd, 0x0010, 0, 0)  # WM_CLOSE
            except Exception:
                pass
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)
        self._thread = None
        self._hwnd = None
        self._active = False

    def note_synthetic_input(self, kind='keyboard'):
        """Deterministic test / manual pulse hook without requiring Win32 WM_INPUT."""
        now = time.monotonic()
        with self._lock:
            if kind == 'mouse':
                self._last_mouse_at = now
            else:
                self._last_key_at = now
            self._events.append(now)
            cutoff = now - 2.5
            self._events = [t for t in self._events if t >= cutoff]

    def read_state(self):
        """Return {'since_key': s, 'since_any': s, 'cadence': 0..1} safely."""
        now = time.monotonic()
        with self._lock:
            last_key = self._last_key_at
            last_any = max(self._last_key_at, self._last_mouse_at)
            cutoff = now - 2.0
            recent = [t for t in self._events if t >= cutoff]
            self._events = recent
            count = len(recent)

        # Fallback to GetLastInputInfo if RawInput hasn't seen events yet
        if last_any <= 0.0 and _IS_WINDOWS:
            try:
                info = _LASTINPUTINFO(cbSize=ctypes.sizeof(_LASTINPUTINFO))
                if ctypes.windll.user32.GetLastInputInfo(ctypes.byref(info)):
                    tick = ctypes.windll.kernel32.GetTickCount() & 0xFFFFFFFF
                    idle_s = ((tick - info.dwTime) & 0xFFFFFFFF) / 1000.0
                    since_any = max(0.0, idle_s)
                    return {'since_key': since_any, 'since_any': since_any, 'cadence': 0.0}
            except Exception:
                pass

        since_key = (now - last_key) if last_key > 0 else 999.0
        since_any = (now - last_any) if last_any > 0 else 999.0
        cadence = max(0.0, min(1.0, count / 10.0))
        return {'since_key': since_key, 'since_any': since_any, 'cadence': cadence}

    def _run(self):
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        WNDPROC = ctypes.WINFUNCTYPE(ctypes.c_ssize_t, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)

        def wnd_proc(hwnd, msg, wparam, lparam):
            if msg == self.WM_INPUT:
                hdr = _RAWINPUTHEADER()
                sz = wintypes.UINT(ctypes.sizeof(hdr))
                res = user32.GetRawInputData(ctypes.c_void_p(lparam), 0x10000005, ctypes.byref(hdr), ctypes.byref(sz), ctypes.sizeof(hdr))
                if res != 0xFFFFFFFF:
                    now = time.monotonic()
                    with self._lock:
                        if hdr.dwType == self.RIM_TYPEKEYBOARD:
                            self._last_key_at = now
                            self._events.append(now)
                        elif hdr.dwType == self.RIM_TYPEMOUSE:
                            self._last_mouse_at = now
                        cutoff = now - 2.5
                        if len(self._events) > 48:
                            self._events = [t for t in self._events if t >= cutoff]
                return 0
            if msg == 0x0010:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == self.WM_DESTROY:
                user32.PostQuitMessage(0)
                return 0
            return user32.DefWindowProcW(hwnd, msg, wparam, lparam)

        cb = WNDPROC(wnd_proc)
        cls_name = f'G6KFReactiveWnd_{id(self)}'
        hinst = kernel32.GetModuleHandleW(None)
        wc = _WNDCLASSEXW(
            cbSize=ctypes.sizeof(_WNDCLASSEXW),
            lpfnWndProc=cb,
            hInstance=hinst,
            lpszClassName=cls_name,
        )
        atom = user32.RegisterClassExW(ctypes.byref(wc))
        if not atom:
            self._started.set()
            return
        hwnd = None
        try:
            hwnd = user32.CreateWindowExW(0, cls_name, cls_name, 0, 0, 0, 0, 0, wintypes.HWND(-3), None, hinst, None)
            self._hwnd = hwnd
            if hwnd:
                devs = (_RAWINPUTDEVICE * 2)(
                    _RAWINPUTDEVICE(0x01, 0x06, 0x00000100, hwnd),  # Keyboard RIDEV_INPUTSINK
                    _RAWINPUTDEVICE(0x01, 0x02, 0x00000100, hwnd),  # Mouse RIDEV_INPUTSINK
                )
                user32.RegisterRawInputDevices(devs, 2, ctypes.sizeof(_RAWINPUTDEVICE))
                self._active = True
            self._started.set()
            msg = wintypes.MSG()
            while not self._stop and user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
        except Exception:
            self._started.set()
        finally:
            self._active = False
            self._hwnd = None
            try:
                user32.UnregisterClassW(cls_name, hinst)
            except Exception:
                pass
