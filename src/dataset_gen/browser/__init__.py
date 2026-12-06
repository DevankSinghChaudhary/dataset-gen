"""dataset_gen.browser - human-controlled browser data collection.

Public API::

    from dataset_gen.browser import browser_loop, JsonlRecorder, InMemoryRecorder

    with JsonlRecorder("./out") as rec:
        result = browser_loop("https://example.com", recorder=rec)

See :mod:`dataset_gen.browser.loop` for the full signature and behaviour.
"""

from .collector import Collector, Event
from .config import DEFAULT_PROFILE_DIR, BrowserConfig, reset_profile_dir
from .diagnostics import Diagnostics
from .loop import LoopResult, browser_loop
from .recorder import InMemoryRecorder, JsonlRecorder, PrintingRecorder, Recorder
from .session import BrowserSession, StalePage, fingerprint

__all__ = [
    "DEFAULT_PROFILE_DIR",
    "BrowserConfig",
    "BrowserSession",
    "Collector",
    "Diagnostics",
    "Event",
    "InMemoryRecorder",
    "JsonlRecorder",
    "LoopResult",
    "PrintingRecorder",
    "Recorder",
    "StalePage",
    "browser_loop",
    "fingerprint",
    "reset_profile_dir",
]
