"""Independent Windows ACPI-WMI transport via Win32 advapi32 WmiOpenBlock / WmiExecuteMethodW.

Communicates directly with Microsoft's inbox wmiacpi.sys driver (ACPI\\PNP0C14\\0,
WMI GUID ABBC0F6D-8EA1-11D1-00A0-C90629100000 -> method WMBB) without relying on
CLEVO_KeyboardColour.exe, InsydeDCHU.dll, or clevomof.dll.
"""

import ctypes
from ctypes import wintypes
import os
import struct
import threading
import uuid
from typing import List, Optional

from engine.core.errors import HardwareNotFoundError, PrivilegeError, TransportError
from engine.protocols.acpi_wmi import CLEVO_WMI_DEFAULT_INSTANCE, CLEVO_WMI_METHOD_GUID
from engine.protocols.clevo_ec import ALLOWED_QUERY_METHODS, CMD_KB_LED, validate_safe_led_payload

from .transport import HardwareTransport

# <wmistr.h> / <evntrace.h> access masks for WmiOpenBlock
WMIGUID_QUERY = 0x0001
WMIGUID_EXECUTE = 0x0010

# Common Win32 error codes returned by WmiOpenBlock / WmiExecuteMethodW
ERROR_SUCCESS = 0
ERROR_ACCESS_DENIED = 5
ERROR_INVALID_HANDLE = 6
ERROR_INSUFFICIENT_BUFFER = 122
ERROR_WMI_GUID_NOT_FOUND = 4200
ERROR_WMI_INSTANCE_NOT_FOUND = 4201
ERROR_WMI_DP_NOT_FOUND = 4204

# Output buffer size >= 512 bytes prevents wmiacpi.sys double-evaluation on sizing retry
DEFAULT_METHOD_OUT_BUFFER_SIZE = 512


class _GUID(ctypes.Structure):
    _fields_ = [
        ('Data1', wintypes.DWORD),
        ('Data2', wintypes.WORD),
        ('Data3', wintypes.WORD),
        ('Data4', ctypes.c_ubyte * 8),
    ]


def _guid_from_str(guid_str: str) -> _GUID:
    u = uuid.UUID(guid_str)
    d1, d2, d3, d4_hi, d4_lo, node = u.fields
    tail = bytes([(d4_hi & 0xFF), (d4_lo & 0xFF)]) + node.to_bytes(6, 'big')
    return _GUID(d1, d2, d3, (ctypes.c_ubyte * 8)(*tail))


def _parse_wnode_all_data_instances(raw: bytes) -> List[str]:
    """Extract WMI instance names from a WNODE_ALL_DATA structure (64-bit layout)."""
    if len(raw) < 60:
        return []
    # WNODE_HEADER is 48 bytes (0x30): BufferSize(4), ProviderId(4), Hist(8), Time(8), Guid(16), Client(4), Flags(4)
    _data_block_off, instance_count, name_offsets_off = struct.unpack_from('<III', raw, 0x30)
    if instance_count == 0 or instance_count > 64 or name_offsets_off == 0 or name_offsets_off >= len(raw):
        return []
    names: List[str] = []
    for idx in range(instance_count):
        ptr_pos = name_offsets_off + (idx * 4)
        if ptr_pos + 4 > len(raw):
            break
        str_off = struct.unpack_from('<I', raw, ptr_pos)[0]
        if str_off == 0 or str_off + 2 > len(raw):
            continue
        byte_len = struct.unpack_from('<H', raw, str_off)[0]
        start = str_off + 2
        end = min(len(raw), start + byte_len)
        if end > start:
            text = raw[start:end].decode('utf-16-le', errors='ignore').rstrip('\x00')
            if text:
                names.append(text)
    return names


class WmiAcpiWin32Transport(HardwareTransport):
    """Direct Win32 WMI data-block transport for ACPI\\PNP0C14\\0 (WMBB)."""

    name = 'wmiacpi_win32'

    def __init__(
        self,
        guid_str: str = CLEVO_WMI_METHOD_GUID,
        instance_name: Optional[str] = None,
    ) -> None:
        self.guid_str = guid_str
        self._explicit_instance = instance_name
        self._resolved_instance: Optional[str] = instance_name or CLEVO_WMI_DEFAULT_INSTANCE
        self._handle: Optional[int] = None
        self._lock = threading.RLock()
        self._advapi32 = None
        if os.name == 'nt':
            self._bind_win32()

    def _bind_win32(self) -> None:
        adv = ctypes.windll.advapi32
        adv.WmiOpenBlock.argtypes = [ctypes.POINTER(_GUID), wintypes.ULONG, ctypes.POINTER(wintypes.HANDLE)]
        adv.WmiOpenBlock.restype = wintypes.ULONG

        adv.WmiCloseBlock.argtypes = [wintypes.HANDLE]
        adv.WmiCloseBlock.restype = wintypes.ULONG

        adv.WmiQueryAllDataW.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.ULONG), ctypes.c_void_p]
        adv.WmiQueryAllDataW.restype = wintypes.ULONG

        adv.WmiExecuteMethodW.argtypes = [
            wintypes.HANDLE,
            wintypes.LPCWSTR,
            wintypes.ULONG,
            wintypes.ULONG,
            ctypes.c_void_p,
            ctypes.POINTER(wintypes.ULONG),
            ctypes.c_void_p,
        ]
        adv.WmiExecuteMethodW.restype = wintypes.ULONG
        self._advapi32 = adv

    def is_available(self) -> bool:
        """Check non-destructively whether the ACPI-WMI GUID block exists on Windows."""
        if os.name != 'nt' or self._advapi32 is None:
            return False
        guid = _guid_from_str(self.guid_str)
        h = wintypes.HANDLE()
        rc = self._advapi32.WmiOpenBlock(ctypes.byref(guid), WMIGUID_EXECUTE, ctypes.byref(h))
        if rc == ERROR_SUCCESS:
            if h.value:
                self._advapi32.WmiCloseBlock(h)
            return True
        # Access denied (5) proves the WMI GUID exists and is protected by Admin ACL
        return rc == ERROR_ACCESS_DENIED

    def is_open(self) -> bool:
        with self._lock:
            return self._handle is not None

    def last_instance_name(self) -> Optional[str]:
        with self._lock:
            return self._resolved_instance

    def open(self) -> None:
        if os.name != 'nt' or self._advapi32 is None:
            raise HardwareNotFoundError('Windows advapi32 WMI API is unavailable on this OS.')
        with self._lock:
            if self._handle is not None:
                return
            guid = _guid_from_str(self.guid_str)
            h = wintypes.HANDLE()
            rc = self._advapi32.WmiOpenBlock(
                ctypes.byref(guid),
                WMIGUID_QUERY | WMIGUID_EXECUTE,
                ctypes.byref(h),
            )
            if rc != ERROR_SUCCESS:
                # Fallback to execute-only if query permission differs
                rc_exec = self._advapi32.WmiOpenBlock(
                    ctypes.byref(guid),
                    WMIGUID_EXECUTE,
                    ctypes.byref(h),
                )
                rc = rc_exec
            if rc == ERROR_ACCESS_DENIED:
                raise PrivilegeError(
                    'Administrator privileges are required to open ACPI-WMI block '
                    f'{self.guid_str} (Win32 error {rc}).'
                )
            if rc in (ERROR_WMI_GUID_NOT_FOUND, ERROR_WMI_DP_NOT_FOUND):
                raise HardwareNotFoundError(
                    f'ACPI-WMI block {self.guid_str} was not found on this system (Win32 error {rc}).'
                )
            if rc != ERROR_SUCCESS or not h.value:
                raise TransportError(f'WmiOpenBlock failed with Win32 error {rc}.')

            self._handle = int(h.value)
            if not self._explicit_instance:
                instances = self._discover_instances_locked()
                if instances:
                    self._resolved_instance = instances[0]
                else:
                    self._resolved_instance = CLEVO_WMI_DEFAULT_INSTANCE

    def _discover_instances_locked(self) -> List[str]:
        if not self._handle or self._advapi32 is None:
            return []
        buf_size = wintypes.ULONG(4096)
        buf = (ctypes.c_ubyte * buf_size.value)()
        rc = self._advapi32.WmiQueryAllDataW(wintypes.HANDLE(self._handle), ctypes.byref(buf_size), buf)
        if rc == ERROR_INSUFFICIENT_BUFFER and 0 < buf_size.value <= 65536:
            buf = (ctypes.c_ubyte * buf_size.value)()
            rc = self._advapi32.WmiQueryAllDataW(wintypes.HANDLE(self._handle), ctypes.byref(buf_size), buf)
        if rc != ERROR_SUCCESS:
            return []
        return _parse_wnode_all_data_instances(bytes(buf[:buf_size.value]))

    def close(self) -> None:
        with self._lock:
            if self._handle is not None and self._advapi32 is not None:
                try:
                    self._advapi32.WmiCloseBlock(wintypes.HANDLE(self._handle))
                finally:
                    self._handle = None

    def _execute_raw(self, method_id: int, arg_bytes: bytes, out_cap: int = DEFAULT_METHOD_OUT_BUFFER_SIZE) -> bytes:
        if method_id != CMD_KB_LED and method_id not in ALLOWED_QUERY_METHODS:
            raise TransportError(f'Blocked unverified WMBB method ID: 0x{method_id:02X}')
        if method_id == CMD_KB_LED and len(arg_bytes) == 4:
            val = struct.unpack('<I', arg_bytes)[0]
            validate_safe_led_payload(val)

        with self._lock:
            if self._handle is None:
                self.open()
            assert self._handle is not None
            assert self._advapi32 is not None
            inst = self._resolved_instance or CLEVO_WMI_DEFAULT_INSTANCE
            in_sz = len(arg_bytes)
            in_buf = (ctypes.c_ubyte * max(1, in_sz)).from_buffer_copy(arg_bytes if in_sz else b'\x00')
            out_sz = wintypes.ULONG(max(256, out_cap))
            out_buf = (ctypes.c_ubyte * out_sz.value)()

            rc = self._advapi32.WmiExecuteMethodW(
                wintypes.HANDLE(self._handle),
                inst,
                wintypes.ULONG(method_id),
                wintypes.ULONG(in_sz),
                ctypes.cast(in_buf, ctypes.c_void_p) if in_sz else None,
                ctypes.byref(out_sz),
                out_buf,
            )

            # Retry once if the handle was invalidated (e.g. sleep/resume)
            if rc == ERROR_INVALID_HANDLE:
                self.close()
                self.open()
                inst = self._resolved_instance or CLEVO_WMI_DEFAULT_INSTANCE
                out_sz = wintypes.ULONG(max(256, out_cap))
                rc = self._advapi32.WmiExecuteMethodW(
                    wintypes.HANDLE(self._handle),
                    inst,
                    wintypes.ULONG(method_id),
                    wintypes.ULONG(in_sz),
                    ctypes.cast(in_buf, ctypes.c_void_p) if in_sz else None,
                    ctypes.byref(out_sz),
                    out_buf,
                )

            if rc == ERROR_ACCESS_DENIED:
                raise PrivilegeError(f'WmiExecuteMethodW access denied (Win32 error {rc}).')
            if rc == ERROR_WMI_INSTANCE_NOT_FOUND:
                raise HardwareNotFoundError(f'ACPI-WMI instance {inst!r} not found (Win32 error {rc}).')
            if rc != ERROR_SUCCESS:
                raise TransportError(f'WmiExecuteMethodW(0x{method_id:02X}) failed with Win32 error {rc}.')

            return bytes(out_buf[:out_sz.value])

    def execute_u32(self, method_id: int, arg: int) -> int:
        payload = struct.pack('<I', int(arg) & 0xFFFFFFFF)
        raw = self._execute_raw(method_id, payload)
        if len(raw) >= 4:
            return struct.unpack_from('<I', raw, 0)[0]
        if len(raw) > 0:
            return int.from_bytes(raw, 'little')
        return 0

    def query_buffer(self, method_id: int, arg: int = 0) -> bytes:
        if method_id not in ALLOWED_QUERY_METHODS:
            raise TransportError(f'Method 0x{method_id:02X} is not an allowlisted query method.')
        payload = struct.pack('<I', int(arg) & 0xFFFFFFFF)
        return self._execute_raw(method_id, payload, out_cap=512)
