"""Multi-device coordinator orchestrating isolated HardwareWorkers and DeviceGroups."""

from __future__ import annotations

import threading
from typing import Any, Callable, Dict, List, Optional

from engine.core.types import DeviceCapabilities, DriverMatch, RgbColor
from engine.drivers import DriverRegistry, create_default_registry
from engine.profiles import DeviceLightingProfile, ProfileStore

from .hardware_worker import HardwareWorker


class MultiDeviceCoordinator:
    """Manages independent device lifecycles, isolated workers, and optional sync groups."""

    def __init__(
        self,
        *,
        registry: Optional[DriverRegistry] = None,
        profile_store: Optional[ProfileStore] = None,
        min_frame_interval_s: float = 0.25,
        on_error: Optional[Callable[[str, Exception], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.registry = registry or create_default_registry()
        self.profiles = profile_store or ProfileStore()
        self.min_frame_interval_s = float(min_frame_interval_s)
        self._on_error = on_error
        self._on_log = on_log

        self._lock = threading.RLock()
        self._matches: Dict[str, DriverMatch] = {}
        self._workers: Dict[str, HardwareWorker] = {}

    def sync_matches(
        self,
        matches: List[DriverMatch],
        *,
        driver_kwargs_fn: Optional[Callable[[DriverMatch], Dict[str, Any]]] = None,
    ) -> List[str]:
        """Register workers for newly discovered matches and retire unplugged devices cleanly."""
        with self._lock:
            new_ids = {m.device_id for m in matches}
            old_ids = set(self._workers.keys())

            # Retire disconnected devices safely
            for removed_id in old_ids - new_ids:
                worker = self._workers.pop(removed_id, None)
                self._matches.pop(removed_id, None)
                if worker is not None:
                    worker.stop(shutdown_driver=True)

            # Register new devices without tearing down active intact workers
            for m in matches:
                self._matches[m.device_id] = m
                self.profiles.get_or_create(m.device_id)
                if m.device_id not in self._workers:
                    extra = driver_kwargs_fn(m) if driver_kwargs_fn else {}
                    driver = self.registry.instantiate(m, **extra)
                    self._workers[m.device_id] = HardwareWorker(
                        m.device_id,
                        driver,
                        min_frame_interval_s=self.min_frame_interval_s,
                        on_error=self._on_error,
                        on_log=self._on_log,
                    )
            return list(self._matches.keys())

    def get_worker(self, device_id: str) -> Optional[HardwareWorker]:
        with self._lock:
            return self._workers.get(device_id)

    def get_match(self, device_id: str) -> Optional[DriverMatch]:
        with self._lock:
            return self._matches.get(device_id)

    def get_capabilities(self, device_id: str) -> DeviceCapabilities:
        w = self.get_worker(device_id)
        if w is not None:
            return w.driver.get_capabilities()
        return DeviceCapabilities()

    def resolve_targets(self, device_id: str, *, respect_groups: bool = True) -> List[str]:
        with self._lock:
            if device_id not in self._workers:
                return []
            if not respect_groups:
                return [device_id]
            return [did for did in self.profiles.get_synced_targets(device_id) if did in self._workers]

    def set_color(
        self,
        device_id: str,
        rgb: RgbColor,
        *,
        zone: Optional[str] = None,
        per_key: Optional[Dict[str, RgbColor]] = None,
        wait: bool = False,
        respect_groups: bool = True,
    ) -> None:
        for tid in self.resolve_targets(device_id, respect_groups=respect_groups):
            w = self.get_worker(tid)
            if w is None:
                continue
            caps = w.driver.get_capabilities()
            if not caps.rgb_support:
                continue
            self.profiles.update(tid, color_hex=rgb.hex_hash, power_on=True)
            # Only pass zone/per_key if supported by that specific device
            z = zone if (zone and caps.multi_zone_rgb and zone in caps.zone_names) else None
            pk = per_key if (per_key and caps.per_key_rgb) else None
            w.submit_control('set_color', rgb, zone=z, per_key=pk, wait=wait)

    def set_brightness(
        self,
        device_id: str,
        percent: int,
        *,
        wait: bool = False,
        respect_groups: bool = True,
    ) -> None:
        pct = max(0, min(100, int(round(percent))))
        for tid in self.resolve_targets(device_id, respect_groups=respect_groups):
            w = self.get_worker(tid)
            if w is None:
                continue
            caps = w.driver.get_capabilities()
            if not caps.brightness_adjustment:
                continue
            self.profiles.update(tid, brightness_pct=pct)
            w.submit_control('set_brightness', pct, wait=wait)

    def set_lighting_state(
        self,
        device_id: str,
        on: bool,
        *,
        wait: bool = False,
        respect_groups: bool = True,
    ) -> None:
        want = bool(on)
        for tid in self.resolve_targets(device_id, respect_groups=respect_groups):
            w = self.get_worker(tid)
            if w is None:
                continue
            self.profiles.update(tid, power_on=want)
            caps = w.driver.get_capabilities()
            if caps.hardware_power_toggle:
                w.submit_control('set_lighting_state', want, wait=wait)
            elif not want and caps.rgb_support:
                w.submit_control('set_color', RgbColor(0, 0, 0), wait=wait)

    def initialize_device(self, device_id: str, *, wait: bool = True) -> None:
        w = self.get_worker(device_id)
        if w is None:
            raise KeyError(f'Unknown device_id {device_id!r}')
        w.submit_control('initialize', wait=wait)

    def list_device_ids(self) -> List[str]:
        with self._lock:
            return list(self._workers.keys())

    def get_metrics(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {did: w.get_metrics() for did, w in self._workers.items()}

    def shutdown_all(self) -> None:
        with self._lock:
            workers = list(self._workers.values())
            self._workers.clear()
            self._matches.clear()
        for w in workers:
            w.stop(shutdown_driver=True)
