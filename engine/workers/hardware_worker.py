"""Dedicated single-owner worker thread per RGB hardware driver.

Uses an ordered discrete control queue for critical commands (initialize, brightness,
power ON/OFF, shutdown) plus a bounded 1-slot coalescing buffer for continuous
animation frames so slow ACPI-WMI / HID buses never accumulate backlog or UI lag.
"""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass
import threading
import time
from typing import Any, Callable, Deque, Dict, Optional

from engine.core.types import DeviceCapabilities, DriverDeviceState, RgbColor
from engine.drivers.base import RgbDriver
from engine.effects.renderer import RenderedFrame


@dataclass
class _ControlTask:
    op: str
    args: tuple[Any, ...]
    kwargs: Dict[str, Any]
    done: Optional[threading.Event] = None
    error: Optional[Exception] = None
    result: Any = None


class HardwareWorker:
    """Thread-safe asynchronous + synchronous command dispatcher for one RgbDriver."""

    def __init__(
        self,
        device_id: str,
        driver: RgbDriver,
        *,
        min_frame_interval_s: float = 0.25,
        on_error: Optional[Callable[[str, Exception], None]] = None,
        on_log: Optional[Callable[[str], None]] = None,
    ) -> None:
        self.device_id = device_id
        self.driver = driver
        self.min_frame_interval_s = max(0.01, float(min_frame_interval_s))
        self._on_error = on_error
        self._on_log = on_log

        self._cond = threading.Condition()
        self._control_queue: Deque[_ControlTask] = deque()
        self._pending_frame: Optional[RenderedFrame] = None
        self._pending_immediate = False
        self._stop_flag = False
        self._started = False

        self._last_frame_sent_t = 0.0
        self._last_sent_sig: Optional[tuple] = None
        self._coalesced_frames = 0
        self._frames_dispatched = 0
        self._thread: Optional[threading.Thread] = None

    def start(self) -> None:
        with self._cond:
            if self._started and self._thread and self._thread.is_alive():
                return
            self._stop_flag = False
            self._started = True
            self._thread = threading.Thread(
                target=self._run_loop,
                name=f'RGB-HW-{self.device_id[:16]}',
                daemon=True,
            )
            self._thread.start()

    def is_running(self) -> bool:
        with self._cond:
            return self._started and not self._stop_flag and self._thread is not None and self._thread.is_alive()

    def submit_control(
        self,
        op: str,
        *args: Any,
        wait: bool = False,
        timeout: float = 5.0,
        **kwargs: Any,
    ) -> Any:
        """Queue an ordered discrete driver operation (initialize, set_color, set_brightness, etc.)."""
        self.start()
        done_evt = threading.Event() if wait else None
        task = _ControlTask(op=op, args=args, kwargs=kwargs, done=done_evt)
        with self._cond:
            if op in ('shutdown', 'set_color', 'set_lighting_state'):
                # Drop any stale queued animation frame so discrete user actions never get overwritten
                self._pending_frame = None
            self._control_queue.append(task)
            self._cond.notify_all()
        if wait and done_evt is not None:
            if not done_evt.wait(timeout):
                raise TimeoutError(f'Timed out waiting for hardware command {op!r} on {self.device_id}')
            if task.error is not None:
                raise task.error
            return task.result
        return None

    def submit_frame(self, frame: RenderedFrame, *, immediate: bool = False) -> None:
        """Push a rendered animation/color frame into the bounded 1-slot coalescer."""
        self.start()
        with self._cond:
            if self._stop_flag:
                return
            if self._pending_frame is not None:
                self._coalesced_frames += 1
            self._pending_frame = frame
            if immediate:
                self._pending_immediate = True
            self._cond.notify_all()

    def clear_pending_frames(self) -> None:
        with self._cond:
            self._pending_frame = None
            self._pending_immediate = False

    def stop(self, *, shutdown_driver: bool = True, timeout: float = 2.5) -> None:
        thread: Optional[threading.Thread]
        with self._cond:
            if not self._started:
                return
            self._pending_frame = None
            self._stop_flag = True
            self._cond.notify_all()
            thread = self._thread
        if thread is not None and thread.is_alive() and threading.current_thread() is not thread:
            thread.join(timeout=timeout)
        with self._cond:
            self._started = False
            self._thread = None
        if shutdown_driver:
            try:
                self.driver.shutdown()
            except Exception:
                pass

    def _run_loop(self) -> None:
        while True:
            task: Optional[_ControlTask] = None
            frame: Optional[RenderedFrame] = None
            immediate = False
            wait_s: Optional[float] = None

            with self._cond:
                while True:
                    if self._stop_flag and not self._control_queue:
                        return
                    if self._control_queue:
                        task = self._control_queue.popleft()
                        break
                    if self._pending_frame is not None:
                        now = time.monotonic()
                        elapsed = now - self._last_frame_sent_t
                        if self._pending_immediate or elapsed >= self.min_frame_interval_s:
                            frame = self._pending_frame
                            immediate = self._pending_immediate
                            self._pending_frame = None
                            self._pending_immediate = False
                            break
                        wait_s = max(0.005, self.min_frame_interval_s - elapsed)
                        self._cond.wait(timeout=wait_s)
                        continue
                    self._cond.wait(timeout=0.5)

            if task is not None:
                self._execute_control_task(task)
            elif frame is not None:
                self._execute_frame(frame, immediate=immediate)

    def _execute_control_task(self, task: _ControlTask) -> None:
        try:
            op = task.op
            if op == 'initialize':
                task.result = self.driver.initialize()
            elif op == 'set_color':
                task.result = self.driver.set_color(*task.args, **task.kwargs)
                self._last_sent_sig = None  # Force next animation frame to emit cleanly
            elif op == 'set_zone_colors':
                task.result = self.driver.set_zone_colors(*task.args, **task.kwargs)
                self._last_sent_sig = None
            elif op == 'set_brightness':
                task.result = self.driver.set_brightness(*task.args, **task.kwargs)
            elif op == 'set_lighting_state':
                task.result = self.driver.set_lighting_state(*task.args, **task.kwargs)
                self._last_sent_sig = None
            elif op == 'apply_effect':
                task.result = self.driver.apply_effect(*task.args, **task.kwargs)
            elif op == 'stop_effect':
                task.result = self.driver.stop_effect()
            elif op == 'shutdown':
                task.result = self.driver.shutdown()
            else:
                raise ValueError(f'Unknown HardwareWorker control op: {op!r}')
        except Exception as exc:
            task.error = exc
            if self._on_error:
                try:
                    self._on_error(self.device_id, exc)
                except Exception:
                    pass
            if self._on_log:
                self._on_log(f'[{self.device_id}] {task.op} error: {exc}')
        finally:
            if task.done is not None:
                task.done.set()

    def _execute_frame(self, frame: RenderedFrame, *, immediate: bool) -> None:
        caps: DeviceCapabilities = self.driver.get_capabilities()
        if not (caps.rgb_support or caps.brightness_adjustment):
            return

        # Build deduplication signature based on device geometry
        if caps.per_key_rgb and frame.per_key_colors:
            sig = ('per_key', tuple(sorted((k, c.as_tuple) for k, c in frame.per_key_colors.items())))
        elif caps.multi_zone_rgb and caps.zone_count > 1 and frame.zone_colors:
            sig = ('zones', tuple((z, frame.zone_colors[z].as_tuple) for z in caps.zone_names if z in frame.zone_colors))
        else:
            sig = ('global', frame.global_color.as_tuple)

        if not immediate and sig == self._last_sent_sig:
            return

        try:
            if caps.per_key_rgb and frame.per_key_colors:
                self.driver.set_color(frame.global_color, per_key=frame.per_key_colors)
            elif caps.multi_zone_rgb and caps.zone_count > 1 and frame.zone_colors:
                ordered = {z: frame.zone_colors.get(z, frame.global_color) for z in caps.zone_names}
                self.driver.set_zone_colors(ordered)
            else:
                self.driver.set_color(frame.global_color)

            self._last_sent_sig = sig
            self._last_frame_sent_t = time.monotonic()
            self._frames_dispatched += 1
        except Exception as exc:
            if self._on_error:
                try:
                    self._on_error(self.device_id, exc)
                except Exception:
                    pass
            if self._on_log:
                self._on_log(f'[{self.device_id}] frame error: {exc}')

    def reset_dedup(self) -> None:
        with self._cond:
            self._last_sent_sig = None

    def get_metrics(self) -> Dict[str, Any]:
        with self._cond:
            return {
                'device_id': self.device_id,
                'running': self.is_running(),
                'coalesced_frames': self._coalesced_frames,
                'frames_dispatched': self._frames_dispatched,
                'pending_control_ops': len(self._control_queue),
                'has_pending_frame': self._pending_frame is not None,
            }

    def get_state(self) -> DriverDeviceState:
        return self.driver.get_device_state()
