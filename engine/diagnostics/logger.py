"""Thread-safe ring-buffer diagnostic logger for the independent RGB engine."""

from collections import deque
from datetime import datetime
import threading
from typing import Callable, Deque, List, Optional


class DiagnosticLogger:
    """Records timestamped engine events without unbounded memory growth."""

    def __init__(self, max_entries: int = 250, sink: Optional[Callable[[str], None]] = None) -> None:
        self._lock = threading.Lock()
        self._entries: Deque[str] = deque(maxlen=max(20, int(max_entries)))
        self._sink = sink

    def set_sink(self, sink: Optional[Callable[[str], None]]) -> None:
        with self._lock:
            self._sink = sink

    def log(self, message: str, *, level: str = 'INFO') -> None:
        text = str(message).strip()
        if not text:
            return
        stamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        line = f'[{stamp}] [{level}] {text}'
        with self._lock:
            self._entries.append(line)
            sink = self._sink
        if callable(sink):
            try:
                sink(text)
            except Exception:
                pass

    def recent(self, limit: int = 50) -> List[str]:
        with self._lock:
            items = list(self._entries)
        return items[-max(1, int(limit)):]

    def clear(self) -> None:
        with self._lock:
            self._entries.clear()
