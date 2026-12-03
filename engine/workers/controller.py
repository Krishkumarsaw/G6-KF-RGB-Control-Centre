"""Unified preview (~30 FPS) + capability-aware hardware animation controller."""

from __future__ import annotations

import threading
import time
from typing import Any, Callable, Dict, Optional

from engine.core.types import DeviceCapabilities, RgbColor
from engine.effects import (
    RenderedFrame,
    UniversalEffectRenderer,
    load_cycle_color,
    load_reactive_input,
)

from .multi_device import MultiDeviceCoordinator


class AnimationController:
    """Drives software + native-equivalent effects smoothly without spawning child EXEs.

    - Supports single-zone, multi-zone, and per-key spatial adaptation.
    - Supports phase-preserving pause/resume (for light-OFF / Sleep without losing phase).
    - Keeps CPU utilization tiny using Event.wait() sleep pacing and deduplication.
    """

    def __init__(
        self,
        coordinator: MultiDeviceCoordinator,
        *,
        renderer: Optional[UniversalEffectRenderer] = None,
        preview_fps: float = 30.0,
        hardware_interval_s: float = 0.25,
        on_preview_color: Optional[Callable[[str, RgbColor], None]] = None,
        enable_reactive_hook: bool = True,
    ) -> None:
        self.coordinator = coordinator
        self.renderer = renderer or UniversalEffectRenderer()
        self.preview_interval_s = 1.0 / max(5.0, float(preview_fps))
        self.hardware_interval_s = max(0.05, float(hardware_interval_s))
        self._on_preview_color = on_preview_color

        cc = load_cycle_color()
        self._cycle_tracker = cc.RandomCycleTracker()
        self._reactive_tracker = None
        if enable_reactive_hook:
            try:
                ri = load_reactive_input()
                self._reactive_tracker = ri.ReactiveInputTracker()
                self._reactive_tracker.start()
            except Exception:
                self._reactive_tracker = None

        self._lock = threading.RLock()
        self._wakeup = threading.Event()
        self._stop_flag = False
        self._thread: Optional[threading.Thread] = None

        # Active per-session configuration
        self._active = False
        self._paused = False
        self._target_device_id: str = ''
        self._effect_id: str = 'static_solid'
        self._base_color_hex: str = '#815CFF'
        self._params: Dict[str, Any] = {}
        self._speed_ui: int = 100
        self._brightness_pct: int = 100
        self._seed: int = 1
        self._elapsed_base: float = 0.0
        self._last_tick_mono: float = time.monotonic()
        self._last_hw_push_mono: float = 0.0
        self._last_preview_hex: Optional[str] = None
        # Declared here (not only in start()) so stop()/_run_loop() never depend on
        # start() having run first.
        self._respect_groups: bool = True
        self._native_active: bool = False

    def _ensure_thread_locked(self) -> None:
        if self._thread is None or not self._thread.is_alive():
            self._stop_flag = False
            self._thread = threading.Thread(
                target=self._run_loop,
                name='RGB-Universal-Animator',
                daemon=True,
            )
            self._thread.start()

    def start(
        self,
        device_id: str,
        effect_id: str,
        *,
        color_hex: str = '#815CFF',
        speed_ui: int = 100,
        brightness_pct: int = 100,
        params: Optional[Dict[str, Any]] = None,
        paused: bool = False,
        respect_groups: bool = True,
    ) -> bool:
        """Start (or live-update) an effect on target device (and synced group if enabled).

        Returns True if the primary driver handles the effect natively in firmware;
        False if the software animation loop drives hardware frames cleanly.
        """
        resolved_id, clean_params = self.renderer.resolve_effect(effect_id, params)
        targets = self.coordinator.resolve_targets(device_id, respect_groups=respect_groups)

        # Ask drivers first if any implement this effect natively in hardware
        native_handled_primary = False
        for tid in targets:
            w = self.coordinator.get_worker(tid)
            if w is None:
                continue
            self.coordinator.profiles.update(
                tid,
                effect_id=resolved_id,
                color_hex=color_hex,
                speed_ui=speed_ui,
                brightness_pct=brightness_pct,
                effect_params=dict(clean_params),
            )
            caps = w.driver.get_capabilities()
            if caps.hardware_native_effects:
                try:
                    handled = bool(w.submit_control('apply_effect', resolved_id, clean_params, wait=True))
                    if tid == device_id and handled:
                        native_handled_primary = True
                except Exception:
                    pass

        with self._lock:
            self._ensure_thread_locked()
            effect_changed = (resolved_id != self._effect_id) or (device_id != self._target_device_id)
            if effect_changed:
                self._cycle_tracker.reset()
                self._elapsed_base = 0.0
            else:
                # Accumulate phase seamlessly on live parameter tweaks (slider drag)
                now = time.monotonic()
                if self._active and not self._paused:
                    self._elapsed_base += max(0.0, now - self._last_tick_mono)

            self._last_tick_mono = time.monotonic()
            self._target_device_id = device_id
            self._effect_id = resolved_id
            self._base_color_hex = color_hex
            self._params = dict(clean_params)
            self._params['speed'] = speed_ui
            self._speed_ui = max(1, min(100, int(speed_ui)))
            self._brightness_pct = max(0, min(100, int(brightness_pct)))
            self._paused = bool(paused)
            self._active = not native_handled_primary
            self._last_hw_push_mono = 0.0
            self._last_preview_hex = None
            self._respect_groups = respect_groups
            self._native_active = native_handled_primary
            self._wakeup.set()

        return native_handled_primary

    @property
    def native_active(self) -> bool:
        """True while the driver runs the current effect in firmware instead of software frames."""
        with self._lock:
            return self._native_active

    def set_paused(self, paused: bool) -> None:
        with self._lock:
            now = time.monotonic()
            if not self._paused and paused and self._active:
                self._elapsed_base += max(0.0, now - self._last_tick_mono)
            self._paused = bool(paused)
            self._last_tick_mono = now
            self._last_hw_push_mono = 0.0
            self._wakeup.set()

    def stop(self) -> None:
        with self._lock:
            self._active = False
            self._native_active = False
            self._paused = False
            tid = self._target_device_id
            targets = self.coordinator.resolve_targets(tid, respect_groups=self._respect_groups)
            self._wakeup.set()
        for t in targets:
            w = self.coordinator.get_worker(t)
            if w is not None:
                w.clear_pending_frames()

    def note_synthetic_input(self, kind: str = 'key') -> None:
        if self._reactive_tracker is not None:
            try:
                self._reactive_tracker.note_synthetic_input(kind)
            except Exception:
                pass

    def close(self) -> None:
        with self._lock:
            self._active = False
            self._stop_flag = True
            self._wakeup.set()
            thread = self._thread
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=2.0)
        if self._reactive_tracker is not None:
            try:
                self._reactive_tracker.stop()
            except Exception:
                pass
        with self._lock:
            self._thread = None

    def _read_reactive_state(self) -> Optional[Dict[str, Any]]:
        if self._reactive_tracker is None:
            return None
        try:
            return self._reactive_tracker.read_state()
        except Exception:
            return None

    def _run_loop(self) -> None:
        while True:
            self._wakeup.clear()
            with self._lock:
                if self._stop_flag:
                    return
                active = self._active
                paused = self._paused
                dev_id = self._target_device_id
                effect_id = self._effect_id
                color_hex = self._base_color_hex
                params = dict(self._params)
                seed = self._seed
                respect_groups = self._respect_groups

                now = time.monotonic()
                if active and not paused:
                    self._elapsed_base += max(0.0, now - self._last_tick_mono)
                self._last_tick_mono = now
                elapsed = self._elapsed_base

            if not active or paused or not dev_id:
                self._wakeup.wait(timeout=0.4)
                continue

            reactive_state = self._read_reactive_state()
            targets = self.coordinator.resolve_targets(dev_id, respect_groups=respect_groups)
            primary_caps = self.coordinator.get_capabilities(dev_id)

            # Render preview + check if hardware tick due
            hw_due = (now - self._last_hw_push_mono) >= self.hardware_interval_s

            # Render once per target geometry so multi-zone & single-zone get properly adapted frames
            preview_emitted = False
            for tid in targets:
                w = self.coordinator.get_worker(tid)
                if w is None:
                    continue
                caps = w.driver.get_capabilities()
                frame: RenderedFrame = self.renderer.render_frame(
                    effect_id,
                    elapsed,
                    caps,
                    base_color_hex=color_hex,
                    params=params,
                    seed=seed,
                    reactive_state=reactive_state,
                    cycle_tracker=self._cycle_tracker,
                )
                if not preview_emitted and (tid == dev_id or tid == targets[0]):
                    preview_emitted = True
                    p_hex = frame.global_color.hex_hash
                    if self._on_preview_color is not None and p_hex != self._last_preview_hex:
                        self._last_preview_hex = p_hex
                        try:
                            self._on_preview_color(dev_id, frame.global_color)
                        except Exception:
                            pass
                if hw_due and caps.rgb_support and caps.software_effects:
                    w.submit_frame(frame, immediate=False)

            if not preview_emitted and self._on_preview_color is not None:
                fallback_frame = self.renderer.render_frame(
                    effect_id, elapsed, primary_caps, base_color_hex=color_hex, params=params, seed=seed, reactive_state=reactive_state
                )
                try:
                    self._on_preview_color(dev_id, fallback_frame.global_color)
                except Exception:
                    pass

            if hw_due:
                self._last_hw_push_mono = now

            self._wakeup.wait(timeout=self.preview_interval_s)
