"""Replaceable persistence for collected browser-loop events.

The browser loop is intentionally independent of storage. Anything with a
``record(event: dict) -> None`` callable can be used as the ``on_event`` sink
(the ``Recorder`` implementations here, your own dataset writer, or a plain
``print``).

An *event* is a plain dict produced by :mod:`dataset_gen.browser.collector`.
Screenshot bytes (if present) live under the ``screenshot`` key and are handled
by the recorder however it sees fit.
"""

from __future__ import annotations

import json
import os
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

# A recorder is any callable taking one event dict. We expose a tiny ABC for
# convenience and isinstance checks, but duck-typing is fully supported.
Recorder = Callable[[dict[str, Any]], None]


class InMemoryRecorder:
    """Collects every event in a list. Useful for tests and inspection."""

    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []

    def record(self, event: dict[str, Any]) -> None:
        self.events.append(event)

    def by_kind(self, kind: str) -> list[dict[str, Any]]:
        return [e for e in self.events if e.get("kind") == kind]

    def __call__(self, event: dict[str, Any]) -> None:
        self.record(event)


class PrintingRecorder:
    """Prints each event as one JSON line on stdout (after stripping bytes)."""

    def __init__(self, stream=None) -> None:
        import sys

        self.stream = stream or sys.stdout

    def record(self, event: dict[str, Any]) -> None:
        serializable = _jsonable(event)
        self.stream.write(json.dumps(serializable, ensure_ascii=False) + "\n")
        self.stream.flush()

    def __call__(self, event: dict[str, Any]) -> None:
        self.record(event)


class JsonlRecorder:
    """Persists events to ``events.jsonl`` and screenshots to ``<seq>.jpg``.

    Each event is written as one JSON object. Screenshot bytes are stored as
    separate files and referenced by ``screenshot_file`` in the JSON record.
    This keeps the JSONL line-size bounded and lets you grep the trace easily.
    """

    def __init__(self, directory: os.PathLike | str) -> None:
        self.dir = Path(directory)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.path = self.dir / "events.jsonl"
        # Truncate an existing trace so a run maps to one file.
        self._fh = self.path.open("w", encoding="utf-8")

    def record(self, event: dict[str, Any]) -> None:
        seq = event.get("seq")
        shot = event.pop("screenshot", None)
        if shot:
            fname = (
                f"{seq:06d}.jpg"
                if isinstance(seq, int)
                else f"event_{int(time.time() * 1000)}.jpg"
            )
            (self.dir / fname).write_bytes(shot)
            event["screenshot_file"] = fname
        serializable = _jsonable(event)
        self._fh.write(json.dumps(serializable, ensure_ascii=False) + "\n")
        self._fh.flush()

    def close(self) -> None:
        if not self._fh.closed:
            self._fh.close()

    def __call__(self, event: dict[str, Any]) -> None:
        self.record(event)

    def __enter__(self) -> JsonlRecorder:
        return self

    def __exit__(self, *_exc) -> None:
        self.close()


def _jsonable(obj: Any) -> Any:
    """Make an event dict JSON-serializable: drop bytes, recurse into containers."""
    if isinstance(obj, (bytes, bytearray)):
        return f"<{len(obj)} bytes>"
    if isinstance(obj, dict):
        return {k: _jsonable(v) for k, v in obj.items() if v is not None}
    if isinstance(obj, (list, tuple)):
        return [_jsonable(v) for v in obj]
    return obj


__all__ = [
    "InMemoryRecorder",
    "JsonlRecorder",
    "PrintingRecorder",
    "Recorder",
]
