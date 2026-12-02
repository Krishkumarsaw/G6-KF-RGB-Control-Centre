"""Capability-adaptive universal effects renderer supporting all 60 effects across 11 categories."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional, Sequence, Tuple

from engine.core.color import normalize_hex
from engine.core.types import DeviceCapabilities, RgbColor

from ._bridge import load_cycle_color, load_effect_library, load_reactive_input


@dataclass(frozen=True)
class RenderedFrame:
    """Computed colour output adapted for global, multi-zone, and per-key targets."""

    global_color: RgbColor
    zone_colors: Dict[str, RgbColor] = field(default_factory=dict)
    per_key_colors: Dict[str, RgbColor] = field(default_factory=dict)
    effect_id: str = 'static_solid'
    elapsed: float = 0.0


def _to_rgb_color(tup: Tuple[int, int, int]) -> RgbColor:
    return RgbColor(
        max(0, min(255, int(tup[0]))),
        max(0, min(255, int(tup[1]))),
        max(0, min(255, int(tup[2]))),
    )


class UniversalEffectRenderer:
    """Evaluates any of the 60 effects across Single-Zone, Multi-Zone, and Per-Key devices."""

    def __init__(self) -> None:
        self._el = load_effect_library()
        self._cc = load_cycle_color()
        self._ri = load_reactive_input()
        self._auto_color_targets = {
            e['id']: e['auto_color_target'] for e in self._el.EFFECTS if e.get('auto_color_target')
        }

    def list_categories(self) -> Tuple[str, ...]:
        return tuple(self._el.CATEGORY_ORDER)

    def list_effects(self) -> List[Dict[str, Any]]:
        return list(self._el.EFFECTS)

    def effect_count(self) -> int:
        return len(self._el.EFFECTS)

    def category_counts(self) -> Dict[str, int]:
        return dict(self._el.category_counts())

    def get_effect_meta(self, effect_id: str) -> Dict[str, Any]:
        resolved_id, _extra = self._el.resolve_legacy_effect(effect_id)
        return dict(self._el.get_effect(resolved_id))

    def resolve_effect(self, effect_id: str, params: Optional[Dict[str, Any]] = None) -> Tuple[str, Dict[str, Any]]:
        resolved_id, alias_params = self._el.resolve_legacy_effect(effect_id)
        merged = dict(alias_params)
        if params:
            merged.update(params)
        validated = self._el.validate_parameters(resolved_id, merged)
        return resolved_id, validated

    def compute_cycle_seconds(self, effect_id: str, params: Optional[Dict[str, Any]] = None) -> float:
        resolved_id, clean_params = self.resolve_effect(effect_id, params)
        return float(self._el.effect_cycle_seconds(resolved_id, clean_params))

    def ui_speed_to_engine(self, ui_speed: int) -> int:
        return int(self._el.ui_speed_to_engine(ui_speed))

    def _resolve_cycle_color(
        self,
        resolved_id: str,
        elapsed: float,
        base_color_hex: str,
        params: Dict[str, Any],
        *,
        seed: int = 1,
        auto_color_cycle_base: int = 0,
        cycle_tracker=None,
    ) -> Tuple[str, Dict[str, Any]]:
        target = self._auto_color_targets.get(resolved_id)
        use_random_cycle = bool(params.get('random_after_cycle') or params.get('auto_color')) and bool(target)
        if not use_random_cycle or not target:
            return base_color_hex, params

        cycle = max(0.05, float(self._el.effect_cycle_seconds(resolved_id, params)))
        source = base_color_hex if target == 'base' else str(params.get(target, '#FFFFFF'))
        if cycle_tracker is not None and params.get('random_after_cycle'):
            color, _cycle_idx = cycle_tracker.resolve(source, elapsed, cycle, params, run_seed=seed)
        else:
            completed = max(0, int(max(0.0, elapsed) / cycle) - int(auto_color_cycle_base))
            color = self._el.auto_cycle_color(source, completed)

        if target == 'base':
            return color, params
        return base_color_hex, {**params, target: color}

    def render_frame(
        self,
        effect_id: str,
        elapsed: float,
        capabilities: Optional[DeviceCapabilities] = None,
        *,
        base_color_hex: str = '#815CFF',
        params: Optional[Dict[str, Any]] = None,
        seed: int = 1,
        auto_color_cycle_base: int = 0,
        reactive_state: Optional[Dict[str, Any]] = None,
        cycle_tracker=None,
    ) -> RenderedFrame:
        """Render an animation frame adapted to single-zone, multi-zone, or per-key geometry."""
        caps = capabilities or DeviceCapabilities()
        resolved_id, clean_params = self.resolve_effect(effect_id, params)
        base_color_hex = normalize_hex(base_color_hex)

        eff_color_hex, eff_params = self._resolve_cycle_color(
            resolved_id,
            max(0.0, float(elapsed)),
            base_color_hex,
            clean_params,
            seed=seed,
            auto_color_cycle_base=auto_color_cycle_base,
            cycle_tracker=cycle_tracker,
        )

        global_tup = self._el.render_global(
            resolved_id,
            max(0.0, float(elapsed)),
            eff_color_hex,
            eff_params,
            seed=seed,
            reactive_state=reactive_state,
        )
        global_rgb = _to_rgb_color(global_tup)

        zone_colors: Dict[str, RgbColor] = {}
        zone_names: Sequence[str] = caps.zone_names or ('All',)
        if caps.multi_zone_rgb and caps.zone_count > 1 and len(zone_names) > 1:
            cycle_sec = max(0.35, float(self._el.effect_cycle_seconds(resolved_id, eff_params)))
            spatial_spread = 0.0 if resolved_id.startswith('static') else (0.35 * cycle_sec)
            direction = str(eff_params.get('direction', 'forward')).lower()
            total_z = len(zone_names)
            for idx, zname in enumerate(zone_names):
                frac = idx / max(1, total_z - 1)
                if direction == 'reverse':
                    frac = 1.0 - frac
                z_elapsed = max(0.0, float(elapsed) - frac * spatial_spread)
                ztup = self._el.render_global(
                    resolved_id,
                    z_elapsed,
                    eff_color_hex,
                    eff_params,
                    seed=seed + idx,
                    reactive_state=reactive_state,
                )
                zone_colors[zname] = _to_rgb_color(ztup)
        else:
            zone_colors[zone_names[0]] = global_rgb

        per_key_colors: Dict[str, RgbColor] = {}
        if caps.per_key_rgb and caps.key_count > 0:
            cycle_sec = max(0.35, float(self._el.effect_cycle_seconds(resolved_id, eff_params)))
            col_count = 12
            cols: list[RgbColor] = []
            spread = 0.0 if resolved_id.startswith('static') else (0.5 * cycle_sec)
            for c_idx in range(col_count):
                k_elapsed = max(0.0, float(elapsed) - (c_idx / (col_count - 1)) * spread)
                ktup = self._el.render_global(
                    resolved_id,
                    k_elapsed,
                    eff_color_hex,
                    eff_params,
                    seed=seed,
                    reactive_state=reactive_state,
                )
                cols.append(_to_rgb_color(ktup))
            for k_idx in range(caps.key_count):
                per_key_colors[str(k_idx)] = cols[k_idx % col_count]

        return RenderedFrame(
            global_color=global_rgb,
            zone_colors=zone_colors,
            per_key_colors=per_key_colors,
            effect_id=resolved_id,
            elapsed=float(elapsed),
        )
