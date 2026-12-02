"""Safe bridge locating pure-Python effect/cycle/reactive helpers from src/ when needed."""

from __future__ import annotations

import importlib
import os
from pathlib import Path
import sys


def _ensure_src_on_path() -> None:
    repo_root = Path(__file__).resolve().parents[2]
    src_dir = repo_root / 'src'
    if src_dir.is_dir():
        s = str(src_dir)
        if s not in sys.path:
            sys.path.append(s)


def load_effect_library():
    _ensure_src_on_path()
    return importlib.import_module('effect_library')


def load_cycle_color():
    _ensure_src_on_path()
    return importlib.import_module('cycle_color')


def load_reactive_input():
    _ensure_src_on_path()
    return importlib.import_module('reactive_input')
