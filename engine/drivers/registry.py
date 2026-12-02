"""Plug-in driver registry with fault isolation and priority-based device matching."""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple, Type

from engine.core.types import DriverMatch

from .base import RgbDriver
from .validation import validate_driver_class


class DriverRegistry:
    """Maintains available RgbDriver classes and builds isolated driver instances on match."""

    def __init__(self) -> None:
        self._drivers: Dict[str, Type[RgbDriver]] = {}
        self._factories: Dict[str, Callable[[DriverMatch], RgbDriver]] = {}

    def register(
        self,
        driver_cls: Type[RgbDriver],
        factory: Optional[Callable[[DriverMatch], RgbDriver]] = None,
    ) -> None:
        errors = validate_driver_class(driver_cls)
        if errors:
            raise ValueError(f'Invalid RGB driver {driver_cls!r}: ' + '; '.join(errors))
        did = driver_cls.driver_id
        self._drivers[did] = driver_cls
        if factory is not None:
            self._factories[did] = factory

    def list_drivers(self) -> List[Type[RgbDriver]]:
        return sorted(self._drivers.values(), key=lambda d: (d.priority, d.driver_id))

    def get_driver_class(self, driver_id: str) -> Optional[Type[RgbDriver]]:
        return self._drivers.get(driver_id)

    def discover_all(
        self,
        context: Dict[str, Any],
        *,
        on_error: Optional[Callable[[str, Exception], None]] = None,
    ) -> Tuple[List[DriverMatch], List[Tuple[str, str]]]:
        """Run every registered driver's detect() in isolation so one buggy driver never crashes discovery."""
        matches: List[DriverMatch] = []
        driver_errors: List[Tuple[str, str]] = []
        seen_device_ids = set()

        for driver_cls in self.list_drivers():
            try:
                found = driver_cls.detect(context) or []
            except Exception as exc:
                driver_errors.append((driver_cls.driver_id, f'{type(exc).__name__}: {exc}'))
                if callable(on_error):
                    on_error(driver_cls.driver_id, exc)
                continue
            for m in found:
                if not isinstance(m, DriverMatch):
                    continue
                if m.device_id in seen_device_ids:
                    continue
                seen_device_ids.add(m.device_id)
                matches.append(m)
        return matches, driver_errors

    def instantiate(self, match: DriverMatch, **kwargs: Any) -> RgbDriver:
        """Create an isolated driver instance for a discovered DriverMatch."""
        factory = self._factories.get(match.driver_id)
        if factory is not None:
            return factory(match)
        cls = self._drivers.get(match.driver_id)
        if cls is None:
            raise KeyError(f'No driver registered for id {match.driver_id!r}')
        return cls(match=match, **kwargs)  # type: ignore[call-arg]
