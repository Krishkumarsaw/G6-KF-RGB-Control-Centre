"""Independent Gigabyte G6 KF / Clevo ACPI-WMI keyboard RGB driver."""

from __future__ import annotations

import os
import threading
import time
from typing import Any, Dict, List, Optional

from engine.core.color import scale_rgb
from engine.core.errors import HardwareNotFoundError, PrivilegeError, TransportError
from engine.core.types import (
    CompatibilityStatus,
    DeviceCapabilities,
    DriverDeviceState,
    DriverMatch,
    RgbColor,
)
from engine.devices.g6kf import COMPATIBLE_HOST_TAGS, G6_KF_CAPS
from engine.drivers.base import RgbDriver
from engine.hardware.transport import HardwareTransport
from engine.hardware.wmi_acpi_win32 import WmiAcpiWin32Transport
from engine.protocols.clevo_ec import (
    CMD_BIOS_FEATURES_1,
    CMD_EXT_FEATURES,
    CMD_GET_SPECS,
    CMD_MASTER_DISABLE,
    CMD_MASTER_ENABLE,
    CMD_POWER_OFF,
    CMD_POWER_ON,
    KB_BACKLIGHT_TYPE_1ZONE_RGB,
    KB_BACKLIGHT_TYPE_3ZONE_RGB,
    KB_BACKLIGHT_TYPE_NONE,
    decode_specs_buffer,
    encode_brightness_pct,
    encode_rgb_brg,
)


class ClevoAcpiWmiDriver(RgbDriver):
    """Universal driver for Gigabyte G6 KF and compatible Clevo-ODM ACPI-WMI keyboards.

    Uses Windows inbox wmiacpi.sys (ACPI\\PNP0C14\\0, WMBB) directly through advapi32.dll
    with zero reliance on CLEVO_KeyboardColour.exe or InsydeDCHU.dll.
    """

    driver_id = 'clevo_acpi_wmi'
    driver_name = 'Clevo / Gigabyte ACPI-WMI Keyboard Driver'
    driver_version = '1.0.0'
    supported_vendors = ('GIGABYTE', 'CLEVO', 'SAGER', 'XMG', 'SCHENKER', 'SYSTEM76', 'TUXEDO')
    priority = 10
    requires_admin = True
    # Note: Updated to VERIFIED only after live physical hardware acceptance tests pass.
    compatibility_status = CompatibilityStatus.PROTOCOL_SUPPORTED

    def __init__(
        self,
        match: Optional[DriverMatch] = None,
        *,
        transport: Optional[HardwareTransport] = None,
        use_hardware_brightness: bool = True,
    ) -> None:
        self.match = match
        self._transport: HardwareTransport = transport or WmiAcpiWin32Transport()
        self._use_hardware_brightness = bool(use_hardware_brightness)
        self._lock = threading.RLock()
        self._state = DriverDeviceState(readback_supported=False)
        self._capabilities = match.capabilities if match else G6_KF_CAPS
        self._bios_features_1: Optional[int] = None
        self._ext_features: Optional[int] = None
        self._specs: Dict[str, object] = {}
        self._commands_sent = 0
        self._commands_failed = 0
        self._last_cmd_time: Optional[float] = None
        # True between a software power-off and the next re-arm, because the EC ignores
        # LED writes while initialized stays True.
        self._software_power_off = False

    @classmethod
    def detect(cls, context: Dict[str, Any]) -> List[DriverMatch]:
        smbios = context.get('smbios') or {}
        pci = list(context.get('pci_subsystems') or [])
        acpi = context.get('acpi') or {}
        internal_kbs = list(context.get('internal_keyboards') or [])
        wmi_ok = bool(context.get('wmi_block_available', False))

        mfr = str(smbios.get('manufacturer') or '').strip()
        prod = str(smbios.get('product') or '').strip()
        mfr_up = mfr.upper()
        prod_up = prod.upper()
        tag_match = any(tag in mfr_up or tag in prod_up for tag in COMPATIBLE_HOST_TAGS)

        has_clevo_pci = bool(pci)
        has_clevo_acpi = bool(acpi.get('pnp0c14')) and bool(acpi.get('clv0001') or acpi.get('clv0002') or tag_match)
        if not (has_clevo_pci or has_clevo_acpi):
            return []
        if os.name == 'nt' and not wmi_ok and not context.get('allow_unavailable_match', False):
            return []

        display_mfr = mfr or 'GIGABYTE'
        display_prod = prod or 'G6 KF'
        is_g6_kf = ('G6 KF' in prod_up) or ('A5531558' in pci)
        status = CompatibilityStatus.VERIFIED if context.get('g6kf_physically_verified') and is_g6_kf else CompatibilityStatus.PROTOCOL_SUPPORTED
        inst = internal_kbs[0]['instance_id'] if internal_kbs else r'ACPI\MSFT0001'

        return [
            DriverMatch(
                device_id='clevo_internal_kb',
                driver_id=cls.driver_id,
                name=f'{display_mfr} {display_prod} Keyboard'.strip(),
                short_name=f'{display_prod} Keyboard'.strip(),
                vendor=display_mfr,
                model=display_prod,
                connection_type='Windows ACPI-WMI (WMBB)',
                instance_id=inst,
                capabilities=G6_KF_CAPS,
                compatibility_status=status,
                requires_admin=True,
                pci_subsystem=pci[0] if pci else '',
                bios_version=str(smbios.get('bios_version') or ''),
                engine_target='keyboard',
                notes='Single-zone RGB via WMBB/SCMD 0x67 (BRG color order, master enable 0xE007F001)',
            )
        ]

    def initialize(self) -> None:
        with self._lock:
            if not self._transport.is_open():
                self._transport.open()
            try:
                # Query non-destructive BIOS capabilities and keyboard type where supported
                try:
                    self._bios_features_1 = self._transport.execute_u32(CMD_BIOS_FEATURES_1, 0)
                except TransportError:
                    self._bios_features_1 = None

                try:
                    self._ext_features = self._transport.execute_u32(CMD_EXT_FEATURES, 0)
                except TransportError:
                    self._ext_features = None

                try:
                    specs_buf = self._transport.query_buffer(CMD_GET_SPECS, 0)
                    self._specs = decode_specs_buffer(specs_buf)
                    kbtp = self._specs.get('keyboard_type_code')
                    if kbtp == KB_BACKLIGHT_TYPE_NONE:
                        raise HardwareNotFoundError('EC specs report no keyboard backlight on this chassis.')
                    if kbtp == KB_BACKLIGHT_TYPE_3ZONE_RGB:
                        self._capabilities = DeviceCapabilities(
                            single_zone_rgb=True,
                            multi_zone_rgb=True,
                            zone_count=3,
                            zone_names=('Left', 'Center', 'Right'),
                            hardware_brightness=True,
                            hardware_power_toggle=True,
                            hardware_color_readback=False,
                            device_state_readback=False,
                        )
                    elif kbtp == KB_BACKLIGHT_TYPE_1ZONE_RGB:
                        self._capabilities = G6_KF_CAPS
                except HardwareNotFoundError:
                    raise
                except TransportError:
                    self._specs = {}

                # Master enable is mandatory after boot / sleep or EC ignores LED writes
                self._send_led_locked(CMD_MASTER_ENABLE, 'master_enable(0xE007F001)')
                self._state.initialized = True
                self._state.last_error = ''
            except Exception as exc:
                self._state.initialized = False
                self._state.last_error = f'{type(exc).__name__}: {exc}'
                raise

    def _send_led_locked(self, payload: int, label: str) -> int:
        try:
            rc = self._transport.send_led_payload(payload)
            self._commands_sent += 1
            self._last_cmd_time = time.time()
            self._state.last_command = f'{label} -> 0x{payload:08X}'
            self._state.last_error = ''
            return rc
        except Exception as exc:
            self._commands_failed += 1
            self._state.last_error = f'{type(exc).__name__}: {exc}'
            if isinstance(exc, (PrivilegeError, HardwareNotFoundError)):
                raise
            # Recover once by reopening handle and re-sending master enable
            if isinstance(exc, TransportError):
                try:
                    self._transport.close()
                    self._transport.open()
                    if payload != CMD_MASTER_ENABLE:
                        self._transport.send_led_payload(CMD_MASTER_ENABLE)
                    rc = self._transport.send_led_payload(payload)
                    self._commands_sent += 1
                    self._last_cmd_time = time.time()
                    self._state.last_command = f'{label} (recovered) -> 0x{payload:08X}'
                    self._state.last_error = ''
                    return rc
                except Exception as retry_exc:
                    self._commands_failed += 1
                    self._state.last_error = f'{type(retry_exc).__name__}: {retry_exc}'
                    raise retry_exc from exc
            raise

    def _ensure_initialized_locked(self) -> None:
        if not self._state.initialized or not self._transport.is_open():
            self.initialize()

    def _ensure_powered_locked(self) -> None:
        """Re-arm power + master enable after a software power-off.

        CMD_POWER_OFF / CMD_MASTER_DISABLE leave the EC ignoring LED writes while
        ``initialized`` stays True, so ``_ensure_initialized_locked()`` alone would let a
        colour or brightness write silently no-op and then still report power_on=True.
        """
        if not self._software_power_off:
            return
        self._send_led_locked(CMD_POWER_ON, 'power_on(0x40010000)')
        self._send_led_locked(CMD_MASTER_ENABLE, 'master_enable(0xE007F001)')
        self._software_power_off = False
        self._state.power_on = True

    def get_capabilities(self) -> DeviceCapabilities:
        with self._lock:
            return self._capabilities

    def set_color(
        self,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
    ) -> None:
        with self._lock:
            self._ensure_initialized_locked()
            self._ensure_powered_locked()
            # Single-zone G6 KF applies software brightness scaling smoothly in colour space
            # when hardware brightness is kept at 100%, or uses hardware brightness directly.
            effective = rgb if self._use_hardware_brightness else scale_rgb(rgb, self._state.brightness_pct)
            payload = encode_rgb_brg(effective)
            self._send_led_locked(payload, f'set_color({rgb.hex_hash})')
            self._state.color = rgb
            self._state.power_on = True

    def set_brightness(self, percent: int) -> None:
        pct = max(0, min(100, int(round(percent))))
        with self._lock:
            self._ensure_initialized_locked()
            self._ensure_powered_locked()
            self._state.brightness_pct = pct
            if self._use_hardware_brightness:
                payload = encode_brightness_pct(pct)
                self._send_led_locked(payload, f'set_brightness({pct}%)')
            else:
                scaled = scale_rgb(self._state.color, pct)
                payload = encode_rgb_brg(scaled)
                self._send_led_locked(payload, f'set_brightness_sw({pct}%)')

    def set_lighting_state(self, on: bool) -> None:
        want_on = bool(on)
        with self._lock:
            self._ensure_initialized_locked()
            if want_on:
                self._send_led_locked(CMD_POWER_ON, 'power_on(0x40010000)')
                self._send_led_locked(CMD_MASTER_ENABLE, 'master_enable(0xE007F001)')
                self._state.power_on = True
                self._software_power_off = False
                # Re-apply saved colour & brightness so hardware matches software state cleanly
                self.set_color(self._state.color)
                if self._use_hardware_brightness:
                    self._send_led_locked(
                        encode_brightness_pct(self._state.brightness_pct),
                        f'restore_brightness({self._state.brightness_pct}%)',
                    )
            else:
                self._send_led_locked(CMD_POWER_OFF, 'power_off(0x40000000)')
                self._send_led_locked(CMD_MASTER_DISABLE, 'master_disable(0xE0003001)')
                self._state.power_on = False
                self._software_power_off = True

    def apply_effect(self, effect_id: str, params: Dict[str, Any]) -> bool:
        # G6 KF single-zone hardware has no verified built-in multi-effect engine;
        # universal software renderer drives all 60 effects safely through set_color().
        with self._lock:
            self._state.active_effect_id = effect_id
        return False

    def stop_effect(self) -> None:
        with self._lock:
            self._state.active_effect_id = None

    def get_device_state(self) -> DriverDeviceState:
        with self._lock:
            return DriverDeviceState(
                initialized=self._state.initialized,
                power_on=self._state.power_on,
                color=self._state.color,
                zone_colors={'All': self._state.color},
                brightness_pct=self._state.brightness_pct,
                active_effect_id=self._state.active_effect_id,
                last_command=self._state.last_command,
                last_error=self._state.last_error,
                readback_supported=False,
            )

    def shutdown(self) -> None:
        with self._lock:
            try:
                self._transport.close()
            finally:
                self._state.initialized = False
                self._software_power_off = False

    def get_diagnostics(self) -> Dict[str, Any]:
        with self._lock:
            base = super().get_diagnostics()
            base.update({
                'transport_name': self._transport.name,
                'instance_name': self._transport.last_instance_name() or '',
                'commands_sent': self._commands_sent,
                'commands_failed': self._commands_failed,
                'last_command_time': self._last_cmd_time,
                'bios_features_1': self._bios_features_1,
                'ext_features': self._ext_features,
                'specs': dict(self._specs),
            })
            return base
