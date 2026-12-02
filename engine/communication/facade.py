"""Unified communication facade driving the Universal Independent RGB Engine."""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional

from engine.compatibility import build_compatibility_matrix
from engine.core.color import hex_to_rgb, normalize_hex
from engine.core.config import DEFAULT_COLOR_HEX, EngineConfig, EngineMode
from engine.core.types import (
    DeviceCapabilities,
    DeviceInfo,
    EngineStateSnapshot,
    HardwareDiagnostics,
    RgbColor,
)
from engine.diagnostics.probe import build_diagnostics_report
from engine.discovery import DiscoveryPipeline
from engine.drivers import DriverRegistry, create_default_registry
from engine.effects import UniversalEffectRenderer
from engine.workers import AnimationController, MultiDeviceCoordinator


class UniversalRgbFacade:
    """Thread-safe facade coordinating discovery, multi-device drivers, effects, and diagnostics.

    Routes all hardware commands exclusively through the Universal Independent Engine
    (`DiscoveryPipeline` -> `MultiDeviceCoordinator` -> `HardwareWorker` -> `RgbDriver`).
    """

    def __init__(
        self,
        *,
        config: Optional[EngineConfig] = None,
        registry: Optional[DriverRegistry] = None,
        on_preview_color: Optional[Callable[[str, RgbColor], None]] = None,
        on_error: Optional[Callable[[str, Exception], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
        enable_reactive_hook: bool = True,
        g6kf_physically_verified: bool = True,
    ) -> None:
        self.config = config or EngineConfig()
        self.registry = registry or create_default_registry()
        self.pipeline = DiscoveryPipeline(self.registry)
        self.renderer = UniversalEffectRenderer()
        self.coordinator = MultiDeviceCoordinator(
            registry=self.registry,
            min_frame_interval_s=self.config.hardware_frame_interval,
            on_error=on_error,
            on_log=on_log,
        )
        preview_fps = 1.0 / max(0.01, self.config.preview_frame_interval)
        self.animator = AnimationController(
            self.coordinator,
            renderer=self.renderer,
            preview_fps=preview_fps,
            hardware_interval_s=self.config.hardware_frame_interval,
            on_preview_color=on_preview_color,
            enable_reactive_hook=enable_reactive_hook,
        )
        self._on_log = on_log
        self._on_error = on_error
        self._g6kf_verified = bool(g6kf_physically_verified)

        self._lock = threading.RLock()
        self._selected_device_id: str = ''
        self._devices: List[DeviceInfo] = []
        self._unsupported: List[Dict[str, str]] = []
        self._last_discovery: Optional[Dict[str, Any]] = None
        self._last_error: str = ''
        self._state = EngineStateSnapshot(
            engine_mode=EngineMode.INDEPENDENT.value,
            color_hex=DEFAULT_COLOR_HEX,
        )

    def get_engine_mode(self) -> EngineMode:
        return EngineMode.INDEPENDENT

    def discover(self, *, context_overrides: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run full multi-bus discovery and sync active MultiDeviceCoordinator workers."""
        overrides = dict(context_overrides or {})
        if self._g6kf_verified and 'g6kf_physically_verified' not in overrides:
            overrides['g6kf_physically_verified'] = True
        res = self.pipeline.discover(context_overrides=overrides)
        self.coordinator.sync_matches(res['matches'])
        with self._lock:
            self._last_discovery = res
            self._devices = list(res['devices'])
            self._unsupported = list(res['unsupported'])
            if not self._selected_device_id or self._selected_device_id not in {d.device_id for d in self._devices}:
                self._selected_device_id = self._devices[0].device_id if self._devices else ''
        return res

    def get_devices(self) -> List[DeviceInfo]:
        with self._lock:
            return list(self._devices)

    def get_unsupported_devices(self) -> List[Dict[str, str]]:
        with self._lock:
            return list(self._unsupported)

    def get_selected_device_id(self) -> str:
        with self._lock:
            return self._selected_device_id

    def select_device(self, device_id: str) -> Optional[DeviceInfo]:
        with self._lock:
            for d in self._devices:
                if d.device_id == device_id:
                    self._selected_device_id = device_id
                    return d
            return None

    def get_capabilities(self, device_id: Optional[str] = None) -> DeviceCapabilities:
        did = device_id or self.get_selected_device_id()
        if not did:
            return DeviceCapabilities()
        return self.coordinator.get_capabilities(did)

    def set_static_color(
        self,
        color_hex: str,
        *,
        device_id: Optional[str] = None,
        brightness_pct: Optional[int] = None,
        zone: Optional[str] = None,
        wait: bool = False,
    ) -> None:
        rgb = hex_to_rgb(color_hex)
        hex_norm = rgb.hex_hash
        did = device_id or self.get_selected_device_id()
        with self._lock:
            self._state.color_hex = hex_norm
            self._state.active_effect_id = 'static_solid'
            self._state.paused = False
            self._state.light_on = True
            if brightness_pct is not None:
                self._state.brightness = max(0, min(100, int(round(brightness_pct))))
            bright = self._state.brightness

        self.animator.stop()
        if did:
            if brightness_pct is not None:
                self.coordinator.set_brightness(did, bright, wait=False)
            self.coordinator.set_color(did, rgb, zone=zone, wait=wait)

    def start_effect(
        self,
        effect_id: str,
        *,
        device_id: Optional[str] = None,
        color_hex: str = '#815CFF',
        speed_ui: int = 100,
        brightness_pct: Optional[int] = None,
        params: Optional[Dict[str, Any]] = None,
        paused: bool = False,
    ) -> bool:
        hex_norm = normalize_hex(color_hex)
        did = device_id or self.get_selected_device_id()
        with self._lock:
            self._state.color_hex = hex_norm
            self._state.active_effect_id = effect_id
            self._state.paused = bool(paused)
            if brightness_pct is not None:
                self._state.brightness = max(0, min(100, int(round(brightness_pct))))
            bright = self._state.brightness

        if not did:
            return False
        if brightness_pct is not None:
            self.coordinator.set_brightness(did, bright, wait=False)
        return self.animator.start(
            did,
            effect_id,
            color_hex=hex_norm,
            speed_ui=speed_ui,
            brightness_pct=bright,
            params=params,
            paused=paused,
        )

    def set_brightness(self, percent: int, *, device_id: Optional[str] = None, wait: bool = False) -> None:
        pct = max(0, min(100, int(round(percent))))
        did = device_id or self.get_selected_device_id()
        with self._lock:
            self._state.brightness = pct
        if did:
            self.coordinator.set_brightness(did, pct, wait=wait)

    def set_lighting_state(self, on: bool, *, device_id: Optional[str] = None, wait: bool = False) -> None:
        want = bool(on)
        did = device_id or self.get_selected_device_id()
        with self._lock:
            self._state.light_on = want
        self.animator.set_paused(not want)
        if did:
            self.coordinator.set_lighting_state(did, want, wait=wait)

    def stop_all(self) -> None:
        self.animator.stop()

    def shutdown(self) -> None:
        self.animator.close()
        self.coordinator.shutdown_all()

    def note_synthetic_input(self, kind: str = 'key') -> None:
        self.animator.note_synthetic_input(kind)

    def get_snapshot(self) -> EngineStateSnapshot:
        with self._lock:
            did = self._selected_device_id
            w = self.coordinator.get_worker(did) if did else None
            match = self.coordinator.get_match(did) if did else None
            drv_state = w.driver.get_device_state() if w else None
            return EngineStateSnapshot(
                engine_mode=EngineMode.INDEPENDENT.value,
                transport_name=match.connection_type if match else 'none',
                initialized=bool(drv_state.initialized) if drv_state else False,
                light_on=self._state.light_on,
                color_hex=self._state.color_hex,
                brightness=self._state.brightness,
                active_effect_id=self._state.active_effect_id,
                paused=self._state.paused,
            )

    def get_diagnostics(self) -> HardwareDiagnostics:
        with self._lock:
            did = self._selected_device_id
            w = self.coordinator.get_worker(did) if did else None
            match = self.coordinator.get_match(did) if did else None
            drv_diag = w.driver.get_diagnostics() if w else {}
            w_metrics = w.get_metrics() if w else {}
            disc = self._last_discovery
            ctx = disc['context'] if disc else {}
            detector_tuple = (
                self._devices,
                self._unsupported,
                {
                    'smbios': ctx.get('smbios', {}),
                    'pci_subsystems': ctx.get('pci_subsystems', []),
                    'acpi': ctx.get('acpi', {}),
                    'wmi_block_available': ctx.get('wmi_block_available', False),
                    'is_admin': ctx.get('is_admin', False),
                },
            )
            specs = drv_diag.get('specs') or {}
            return build_diagnostics_report(
                engine_mode=EngineMode.INDEPENDENT.value,
                active_interface=match.connection_type if match else 'None',
                initialized=bool(drv_diag.get('initialized', False)),
                last_command=str(drv_diag.get('last_command') or 'None'),
                last_command_time=drv_diag.get('last_command_time'),
                last_error=str(drv_diag.get('last_error') or self._last_error or 'None'),
                communication_status=(
                    'Ready' if drv_diag.get('initialized') else ('Idle' if self._devices else 'No supported device')
                ),
                commands_sent=int(drv_diag.get('commands_sent', 0)),
                commands_failed=int(drv_diag.get('commands_failed', 0)),
                coalesced_frames=int(w_metrics.get('coalesced_frames', 0)),
                bios_features_1=drv_diag.get('bios_features_1'),
                keyboard_type_code=specs.get('keyboard_type_code'),
                detector_result=detector_tuple if disc else None,
            )

    def get_compatibility_matrix(self) -> Dict[str, Any]:
        with self._lock:
            return build_compatibility_matrix(
                detected_devices=self._devices,
                unsupported_devices=self._unsupported,
                g6kf_physically_verified=self._g6kf_verified,
            )
