"""The human-controlled browser loop.

``browser_loop(url, ...)`` owns the whole collection cycle:

  1. start Playwright + a visible (or headless) Chromium,
  2. inject BrowserPanel + interaction instrumentation into every page,
  3. wire all browser-side events to a :class:`Collector`,
  4. pump the event loop so Python actually receives those events,
  5. stop when the human marks the task done / blocked / skipped, when the
     browser is closed, or when a navigation fails,
  6. clean everything up.

No model decides anything. The human drives the browser; we only observe and
record. ``on_event`` (or a ``recorder``) receives ordered, structured records.

Example::

    from dataset_gen.browser import browser_loop, JsonlRecorder
    with JsonlRecorder("./out") as rec:
        result = browser_loop("https://example.com", recorder=rec, headless=False)
"""

from __future__ import annotations

import time
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from playwright.sync_api import Error as PlaywrightError
from playwright.sync_api import sync_playwright

from .collector import Collector
from .config import BrowserConfig
from .recorder import InMemoryRecorder, Recorder
from .session import BrowserSession, StalePage


@dataclass
class LoopResult:
    session_id: str
    status: str | None
    reason: str | None
    event_count: int
    duration_ms: int
    recorder: Recorder | None = None


def browser_loop(
    url: str,
    *,
    on_event: Callable[[dict], None] | None = None,
    recorder: Recorder | None = None,
    headless: bool = False,
    viewport: dict | None = None,
    screenshot: bool = True,
    session_id: str | None = None,
    max_duration_s: float | None = None,
    poll_ms: int = 120,
    config: BrowserConfig | None = None,
) -> LoopResult:
    """Run one human-controlled collection session over *url*.

    Parameters
    ----------
    url
        Start URL. The human navigates from here.
    on_event
        Called for every structured event dict. If omitted, ``recorder.record``
        is used; if both are given, both are called (fan-out).
    recorder
        A :class:`~dataset_gen.browser.recorder.Recorder`. If neither
        ``on_event`` nor ``recorder`` is given, an :class:`InMemoryRecorder` is
        used and returned in the result.
    headless
        ``False`` (default) gives the human a visible window. Use ``True`` only
        for automated tests where actions are driven programmatically.
    screenshot
        Capture a JPEG with each observation (as Jev's browser does).
    max_duration_s
        Optional absolute cap. If reached, the session ends with status
        ``timeout``. Useful for tests; leave ``None`` for real sessions.
    poll_ms
        How long the pump waits between drains. Also the window in which
        Playwright delivers browser->Python binding calls.
    config
        :class:`~dataset_gen.browser.config.BrowserConfig` controlling the
        persistent profile. Defaults to a persistent context backed by
        ``data/browser-profile/`` so cookies and local storage survive across
        runs. Pass ``BrowserConfig(persistent=False)`` for the legacy ephemeral
        behaviour, or ``BrowserConfig(reset_profile=True)`` for a clean profile.
    """
    sid = session_id or str(uuid.uuid4())
    cfg = config or BrowserConfig()

    # Build the event sink (fan-out if both on_event and recorder given).
    sinks = []
    if on_event is not None:
        sinks.append(on_event)
    if recorder is not None:
        sinks.append(recorder.record)
    if not sinks:
        recorder = InMemoryRecorder()
        sinks.append(recorder.record)

    def sink(event: dict) -> None:
        for s in sinks:
            try:
                s(event)
            except Exception:
                pass

    started = time.perf_counter()
    status: str | None = None
    reason: str | None = None

    with sync_playwright() as p:
        session = BrowserSession(
            p,
            headless=headless,
            viewport=viewport,
            on_raw=None,  # wired below, before navigation
            config=cfg,
        )
        collector = Collector(sid, session, sink, screenshot=screenshot)
        session.on_raw = collector.enqueue_raw  # safe to set now; goto happens next

        collector.emit_session_start(url)

        # Navigation to the start URL. page_ready will fire during/after this.
        try:
            session.goto(url)
        except (PlaywrightError, StalePage) as exc:
            collector.emit_session_end("navigation_failed", reason=str(exc))
            session.close()
            return _finish(sid, collector, started, recorder)

        # Let the first page_ready arrive, then process the queue so the initial
        # observation is captured exactly once (avoid a duplicate fallback).
        _wait(session, poll_ms)
        collector.process()
        collector.ensure_initial_observation(session.page)

        deadline = (time.monotonic() + max_duration_s) if max_duration_s else None

        while not collector.terminated:
            collector.process()
            collector.capture_due_observations()
            if collector.terminated:
                break
            if not session.is_connected:
                collector.emit_session_end(
                    "browser_closed", reason="browser disconnected"
                )
                break
            if deadline and time.monotonic() > deadline:
                collector.emit_session_end("timeout", reason="max_duration_s reached")
                break
            _wait(session, poll_ms)

        # Final drain so trailing events/observations are not lost.
        collector.process()
        collector.capture_due_observations()
        if not collector.terminated:
            collector.emit_session_end("stopped", reason="loop exited")

        status, reason = collector.end_status, collector.end_reason
        session.close()

    return LoopResult(
        session_id=sid,
        status=status,
        reason=reason,
        event_count=collector._seq,
        duration_ms=int((time.perf_counter() - started) * 1000),
        recorder=recorder,
    )


def _wait(session: BrowserSession, poll_ms: int) -> None:
    """Pump Playwright events for *poll_ms* via any live page.

    Binding callbacks are only delivered while a Playwright method runs, so the
    pump must call into Playwright (not ``time.sleep``). If the main page is
    gone, fall back to any remaining page; if none, return immediately.
    """
    page = _live_page(session)
    if page is None:
        time.sleep(poll_ms / 1000.0)
        return
    try:
        page.wait_for_timeout(poll_ms)
    except PlaywrightError:
        # Page vanished mid-wait; the next iteration picks another page.
        pass


def _live_page(session: BrowserSession):
    for pg in session.pages:
        if not pg.is_closed():
            return pg
    return None


def _finish(
    sid: str, collector: Collector, started: float, recorder: Recorder | None
) -> LoopResult:
    return LoopResult(
        session_id=sid,
        status=collector.end_status,
        reason=collector.end_reason,
        event_count=collector._seq,
        duration_ms=int((time.perf_counter() - started) * 1000),
        recorder=recorder,
    )


__all__ = ["LoopResult", "browser_loop"]
