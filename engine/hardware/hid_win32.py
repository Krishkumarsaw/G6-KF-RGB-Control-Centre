"""Pure Win32 USB HID enumeration and report transport (setupapi.dll + hid.dll).

Requires no external C extensions (no hidapi dependency). Read-only metadata
enumeration opens HID device interfaces with dwDesiredAccess=0 so standard
keyboards/mice protected by Windows raw-input exclusivity can still be inspected
safely by VID, PID, UsagePage, Usage, manufacturer, and product strings.
"""

from __future__ import annotations

import ctypes
from ctypes import wintypes
from dataclasses import dataclass
import os
import threading
from typing import Dict, List, Optional

from engine.core.errors import HardwareNotFoundError, PrivilegeError, TransportError

# Win32 constants
DIGCF_PRESENT = 0x00000002
DIGCF_DEVICEINTERFACE = 0x00000010

GENERIC_READ = 0x80000000
GENERIC_WRITE = 0x40000000
FILE_SHARE_READ = 0x00000001
FILE_SHARE_WRITE = 0x00000002
OPEN_EXISTING = 3
INVALID_HANDLE_VALUE = ctypes.c_void_p(-1).value
ERROR_NO_MORE_ITEMS = 259
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_ACCESS_DENIED = 5


class _GUID(ctypes.Structure):
    _fields_ = [
        ('Data1', wintypes.DWORD),
        ('Data2', wintypes.WORD),
        ('Data3', wintypes.WORD),
        ('Data4', ctypes.c_ubyte * 8),
    ]


class _SP_DEVICE_INTERFACE_DATA(ctypes.Structure):
    _fields_ = [
        ('cbSize', wintypes.DWORD),
        ('InterfaceClassGuid', _GUID),
        ('Flags', wintypes.DWORD),
        ('Reserved', ctypes.c_size_t),
    ]


class _HIDD_ATTRIBUTES(ctypes.Structure):
    _fields_ = [
        ('Size', wintypes.ULONG),
        ('VendorID', wintypes.USHORT),
        ('ProductID', wintypes.USHORT),
        ('VersionNumber', wintypes.USHORT),
    ]


class _HIDP_CAPS(ctypes.Structure):
    _fields_ = [
        ('Usage', wintypes.USHORT),
        ('UsagePage', wintypes.USHORT),
        ('InputReportByteLength', wintypes.USHORT),
        ('OutputReportByteLength', wintypes.USHORT),
        ('FeatureReportByteLength', wintypes.USHORT),
        ('Reserved', wintypes.USHORT * 17),
        ('NumberLinkCollectionNodes', wintypes.USHORT),
        ('NumberInputButtonCaps', wintypes.USHORT),
        ('NumberInputValueCaps', wintypes.USHORT),
        ('NumberInputDataIndices', wintypes.USHORT),
        ('NumberOutputButtonCaps', wintypes.USHORT),
        ('NumberOutputValueCaps', wintypes.USHORT),
        ('NumberOutputDataIndices', wintypes.USHORT),
        ('NumberFeatureButtonCaps', wintypes.USHORT),
        ('NumberFeatureValueCaps', wintypes.USHORT),
        ('NumberFeatureDataIndices', wintypes.USHORT),
    ]


@dataclass(frozen=True)
class HidDeviceDescriptor:
    """Normalized metadata for an enumerated Windows HID interface."""

    path: str
    vid: int
    pid: int
    version: int
    usage_page: int
    usage: int
    input_len: int
    output_len: int
    feature_len: int
    manufacturer: str = ''
    product: str = ''
    serial: str = ''

    def to_dict(self) -> Dict[str, object]:
        return {
            'path': self.path,
            'vid': self.vid,
            'pid': self.pid,
            'version': self.version,
            'usage_page': self.usage_page,
            'usage': self.usage,
            'input_len': self.input_len,
            'output_len': self.output_len,
            'feature_len': self.feature_len,
            'manufacturer': self.manufacturer,
            'product': self.product,
            'serial': self.serial,
        }


def _load_win32_hid_libs():
    if os.name != 'nt':
        return None, None, None
    k32 = ctypes.WinDLL('kernel32', use_last_error=True)
    hid = ctypes.WinDLL('hid', use_last_error=True)
    setupapi = ctypes.WinDLL('setupapi', use_last_error=True)

    k32.CreateFileW.argtypes = [
        wintypes.LPCWSTR,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.LPVOID,
        wintypes.DWORD,
        wintypes.DWORD,
        wintypes.HANDLE,
    ]
    k32.CreateFileW.restype = wintypes.HANDLE
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.WriteFile.argtypes = [
        wintypes.HANDLE,
        wintypes.LPCVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    k32.WriteFile.restype = wintypes.BOOL

    hid.HidD_GetHidGuid.argtypes = [ctypes.POINTER(_GUID)]
    hid.HidD_GetHidGuid.restype = None
    hid.HidD_GetAttributes.argtypes = [wintypes.HANDLE, ctypes.POINTER(_HIDD_ATTRIBUTES)]
    hid.HidD_GetAttributes.restype = wintypes.BOOLEAN
    hid.HidD_GetPreparsedData.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.LPVOID)]
    hid.HidD_GetPreparsedData.restype = wintypes.BOOLEAN
    hid.HidD_FreePreparsedData.argtypes = [wintypes.LPVOID]
    hid.HidD_FreePreparsedData.restype = wintypes.BOOLEAN
    hid.HidP_GetCaps.argtypes = [wintypes.LPVOID, ctypes.POINTER(_HIDP_CAPS)]
    hid.HidP_GetCaps.restype = wintypes.LONG
    hid.HidD_GetManufacturerString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetManufacturerString.restype = wintypes.BOOLEAN
    hid.HidD_GetProductString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetProductString.restype = wintypes.BOOLEAN
    hid.HidD_GetSerialNumberString.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetSerialNumberString.restype = wintypes.BOOLEAN
    hid.HidD_SetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_SetFeature.restype = wintypes.BOOLEAN
    hid.HidD_GetFeature.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_GetFeature.restype = wintypes.BOOLEAN
    hid.HidD_SetOutputReport.argtypes = [wintypes.HANDLE, ctypes.c_void_p, wintypes.ULONG]
    hid.HidD_SetOutputReport.restype = wintypes.BOOLEAN

    setupapi.SetupDiGetClassDevsW.argtypes = [
        ctypes.POINTER(_GUID),
        wintypes.LPCWSTR,
        wintypes.HWND,
        wintypes.DWORD,
    ]
    setupapi.SetupDiGetClassDevsW.restype = wintypes.HANDLE
    setupapi.SetupDiEnumDeviceInterfaces.argtypes = [
        wintypes.HANDLE,
        wintypes.LPVOID,
        ctypes.POINTER(_GUID),
        wintypes.DWORD,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
    ]
    setupapi.SetupDiEnumDeviceInterfaces.restype = wintypes.BOOL
    setupapi.SetupDiGetDeviceInterfaceDetailW.argtypes = [
        wintypes.HANDLE,
        ctypes.POINTER(_SP_DEVICE_INTERFACE_DATA),
        wintypes.LPVOID,
        wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.LPVOID,
    ]
    setupapi.SetupDiGetDeviceInterfaceDetailW.restype = wintypes.BOOL
    setupapi.SetupDiDestroyDeviceInfoList.argtypes = [wintypes.HANDLE]
    setupapi.SetupDiDestroyDeviceInfoList.restype = wintypes.BOOL

    return k32, hid, setupapi


def _read_hid_string(fn, handle: int) -> str:
    buf = ctypes.create_unicode_buffer(128)
    try:
        if fn(handle, ctypes.byref(buf), ctypes.sizeof(buf)):
            return str(buf.value).strip()
    except Exception:
        pass
    return ''


def enumerate_hid_devices() -> List[HidDeviceDescriptor]:
    """Enumerate all currently attached HID top-level collections cleanly."""
    if os.name != 'nt':
        return []
    k32, hid, setupapi = _load_win32_hid_libs()
    if k32 is None:
        return []

    hid_guid = _GUID()
    hid.HidD_GetHidGuid(ctypes.byref(hid_guid))

    dev_info = setupapi.SetupDiGetClassDevsW(
        ctypes.byref(hid_guid),
        None,
        None,
        DIGCF_PRESENT | DIGCF_DEVICEINTERFACE,
    )
    if dev_info == INVALID_HANDLE_VALUE or not dev_info:
        return []

    devices: List[HidDeviceDescriptor] = []
    cb_detail_hdr = 8 if ctypes.sizeof(ctypes.c_void_p) == 8 else 6
    try:
        idx = 0
        while True:
            if_data = _SP_DEVICE_INTERFACE_DATA()
            if_data.cbSize = ctypes.sizeof(_SP_DEVICE_INTERFACE_DATA)
            ok = setupapi.SetupDiEnumDeviceInterfaces(
                dev_info, None, ctypes.byref(hid_guid), idx, ctypes.byref(if_data)
            )
            idx += 1
            if not ok:
                break

            req_size = wintypes.DWORD(0)
            setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info, ctypes.byref(if_data), None, 0, ctypes.byref(req_size), None
            )
            if req_size.value <= cb_detail_hdr:
                continue

            raw_buf = ctypes.create_string_buffer(req_size.value)
            ctypes.memmove(raw_buf, ctypes.byref(wintypes.DWORD(cb_detail_hdr)), 4)
            ok_det = setupapi.SetupDiGetDeviceInterfaceDetailW(
                dev_info,
                ctypes.byref(if_data),
                raw_buf,
                req_size.value,
                None,
                None,
            )
            if not ok_det:
                continue

            path_ptr = ctypes.cast(
                ctypes.addressof(raw_buf) + 4, ctypes.c_wchar_p
            )
            path = str(path_ptr.value or '').strip()
            if not path:
                continue

            # Open with dwDesiredAccess=0 for safe non-exclusive attribute querying
            handle = k32.CreateFileW(
                path,
                0,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle == INVALID_HANDLE_VALUE or not handle:
                continue

            try:
                attrs = _HIDD_ATTRIBUTES()
                attrs.Size = ctypes.sizeof(_HIDD_ATTRIBUTES)
                if not hid.HidD_GetAttributes(handle, ctypes.byref(attrs)):
                    continue

                caps = _HIDP_CAPS()
                ppd = wintypes.LPVOID()
                if hid.HidD_GetPreparsedData(handle, ctypes.byref(ppd)) and ppd:
                    try:
                        hid.HidP_GetCaps(ppd, ctypes.byref(caps))
                    finally:
                        hid.HidD_FreePreparsedData(ppd)

                devices.append(
                    HidDeviceDescriptor(
                        path=path,
                        vid=int(attrs.VendorID),
                        pid=int(attrs.ProductID),
                        version=int(attrs.VersionNumber),
                        usage_page=int(caps.UsagePage),
                        usage=int(caps.Usage),
                        input_len=int(caps.InputReportByteLength),
                        output_len=int(caps.OutputReportByteLength),
                        feature_len=int(caps.FeatureReportByteLength),
                        manufacturer=_read_hid_string(hid.HidD_GetManufacturerString, handle),
                        product=_read_hid_string(hid.HidD_GetProductString, handle),
                        serial=_read_hid_string(hid.HidD_GetSerialNumberString, handle),
                    )
                )
            finally:
                k32.CloseHandle(handle)
    finally:
        setupapi.SetupDiDestroyDeviceInfoList(dev_info)

    return devices


class Win32HidTransport:
    """Thread-safe Windows HID output/feature report transport without hidapi."""

    def __init__(self, device_path: str) -> None:
        self.device_path = device_path
        self._lock = threading.RLock()
        self._handle: Optional[int] = None
        self._libs = _load_win32_hid_libs()

    def is_open(self) -> bool:
        with self._lock:
            return self._handle is not None

    def open(self, *, read_write: bool = True) -> None:
        if os.name != 'nt' or self._libs[0] is None:
            raise HardwareNotFoundError('Win32 HID transport is only supported on Windows.')
        k32, _hid, _setupapi = self._libs
        with self._lock:
            if self._handle is not None:
                return
            access = (GENERIC_READ | GENERIC_WRITE) if read_write else GENERIC_WRITE
            handle = k32.CreateFileW(
                self.device_path,
                access,
                FILE_SHARE_READ | FILE_SHARE_WRITE,
                None,
                OPEN_EXISTING,
                0,
                None,
            )
            if handle == INVALID_HANDLE_VALUE or not handle:
                err = ctypes.get_last_error()
                if err == ERROR_ACCESS_DENIED:
                    raise PrivilegeError(f'Access denied opening HID device {self.device_path} (Win32 error 5).')
                raise HardwareNotFoundError(f'Unable to open HID device {self.device_path} (Win32 error {err}).')
            self._handle = handle

    def close(self) -> None:
        if self._libs[0] is None:
            return
        k32 = self._libs[0]
        with self._lock:
            if self._handle is not None:
                try:
                    k32.CloseHandle(self._handle)
                finally:
                    self._handle = None

    def send_feature_report(self, report: bytes) -> None:
        if not report:
            raise ValueError('HID feature report cannot be empty.')
        _k32, hid, _setupapi = self._libs
        with self._lock:
            if self._handle is None:
                raise TransportError('HID transport is not open.')
            buf = ctypes.create_string_buffer(report, len(report))
            ok = hid.HidD_SetFeature(self._handle, buf, len(report))
            if not ok:
                err = ctypes.get_last_error()
                raise TransportError(f'HidD_SetFeature failed with Win32 error {err}.')

    def get_feature_report(self, report_id: int, length: int) -> bytes:
        if length <= 0:
            raise ValueError('HID feature report length must be positive.')
        _k32, hid, _setupapi = self._libs
        with self._lock:
            if self._handle is None:
                raise TransportError('HID transport is not open.')
            buf = ctypes.create_string_buffer(length)
            buf[0] = bytes([report_id & 0xFF])
            ok = hid.HidD_GetFeature(self._handle, buf, length)
            if not ok:
                err = ctypes.get_last_error()
                raise TransportError(f'HidD_GetFeature failed with Win32 error {err}.')
            return bytes(buf.raw)

    def send_output_report(self, report: bytes, *, prefer_write_file: bool = True) -> int:
        if not report:
            raise ValueError('HID output report cannot be empty.')
        k32, hid, _setupapi = self._libs
        with self._lock:
            if self._handle is None:
                raise TransportError('HID transport is not open.')
            buf = ctypes.create_string_buffer(report, len(report))
            if prefer_write_file:
                written = wintypes.DWORD(0)
                ok = k32.WriteFile(self._handle, buf, len(report), ctypes.byref(written), None)
                if ok:
                    return int(written.value)
                # Fall back once to control-pipe HidD_SetOutputReport if interrupt OUT endpoint is absent
            ok_ctrl = hid.HidD_SetOutputReport(self._handle, buf, len(report))
            if not ok_ctrl:
                err = ctypes.get_last_error()
                raise TransportError(f'HID output report failed with Win32 error {err}.')
            return len(report)


class MockHidTransport:
    """In-memory mock HID transport for deterministic cross-vendor unit tests."""

    def __init__(self, device_path: str = r'\\?\hid#mock_dev') -> None:
        self.device_path = device_path
        self.opened = False
        self.feature_reports: List[bytes] = []
        self.output_reports: List[bytes] = []
        self.canned_feature_replies: Dict[int, bytes] = {}

    def is_open(self) -> bool:
        return self.opened

    def open(self, *, read_write: bool = True) -> None:
        self.opened = True

    def close(self) -> None:
        self.opened = False

    def send_feature_report(self, report: bytes) -> None:
        if not self.opened:
            raise TransportError('MockHidTransport is not open.')
        self.feature_reports.append(bytes(report))

    def get_feature_report(self, report_id: int, length: int) -> bytes:
        if not self.opened:
            raise TransportError('MockHidTransport is not open.')
        reply = self.canned_feature_replies.get(report_id & 0xFF)
        if reply is not None:
            return reply[:length].ljust(length, b'\x00')
        return bytes([report_id & 0xFF]).ljust(length, b'\x00')

    def send_output_report(self, report: bytes, *, prefer_write_file: bool = True) -> int:
        if not self.opened:
            raise TransportError('MockHidTransport is not open.')
        self.output_reports.append(bytes(report))
        return len(report)
