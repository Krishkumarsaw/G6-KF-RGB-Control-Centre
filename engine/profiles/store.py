"""Per-device lighting profile and multi-device sync group state store."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
import threading
from typing import Any, Dict, List, Optional


@dataclass
class DeviceLightingProfile:
    """Independent configuration and live lighting profile for one detected RGB device."""

    device_id: str
    group_id: str = 'default'
    synced_to_group: bool = False
    power_on: bool = True
    effect_id: str = 'breathe'
    color_hex: str = '#815CFF'
    brightness_pct: int = 100
    speed_ui: int = 100
    effect_params: Dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, raw: Dict[str, Any]) -> 'DeviceLightingProfile':
        return cls(
            device_id=str(raw.get('device_id', '')),
            group_id=str(raw.get('group_id', 'default')),
            synced_to_group=bool(raw.get('synced_to_group', False)),
            power_on=bool(raw.get('power_on', True)),
            effect_id=str(raw.get('effect_id', 'breathe')),
            color_hex=str(raw.get('color_hex', '#815CFF')),
            brightness_pct=max(0, min(100, int(raw.get('brightness_pct', 100)))),
            speed_ui=max(1, min(100, int(raw.get('speed_ui', 100)))),
            effect_params=dict(raw.get('effect_params') or {}),
        )


class ProfileStore:
    """Thread-safe manager isolating per-device lighting profiles and optional sync groups."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self._profiles: Dict[str, DeviceLightingProfile] = {}

    def get_or_create(self, device_id: str) -> DeviceLightingProfile:
        with self._lock:
            prof = self._profiles.get(device_id)
            if prof is None:
                prof = DeviceLightingProfile(device_id=device_id)
                self._profiles[device_id] = prof
            return DeviceLightingProfile.from_dict(prof.to_dict())

    def update(self, device_id: str, **changes: Any) -> DeviceLightingProfile:
        with self._lock:
            prof = self._profiles.get(device_id)
            if prof is None:
                prof = DeviceLightingProfile(device_id=device_id)
                self._profiles[device_id] = prof
            for key, val in changes.items():
                if hasattr(prof, key):
                    setattr(prof, key, val)
            return DeviceLightingProfile.from_dict(prof.to_dict())

    def set_group_membership(self, device_id: str, group_id: str, synced: bool = True) -> None:
        self.update(device_id, group_id=group_id or 'default', synced_to_group=bool(synced))

    def get_synced_targets(self, source_device_id: str) -> List[str]:
        """Return device IDs belonging to the same active sync group (always including source)."""
        with self._lock:
            src = self._profiles.get(source_device_id)
            if src is None or not src.synced_to_group:
                return [source_device_id]
            targets = [
                did for did, prof in self._profiles.items()
                if prof.synced_to_group and prof.group_id == src.group_id
            ]
            if source_device_id not in targets:
                targets.insert(0, source_device_id)
            return targets

    def export_all(self) -> Dict[str, Dict[str, Any]]:
        with self._lock:
            return {did: prof.to_dict() for did, prof in self._profiles.items()}

    def import_all(self, data: Dict[str, Dict[str, Any]]) -> None:
        with self._lock:
            for did, raw in (data or {}).items():
                if isinstance(raw, dict):
                    item = dict(raw)
                    item.setdefault('device_id', did)
                    self._profiles[did] = DeviceLightingProfile.from_dict(item)
