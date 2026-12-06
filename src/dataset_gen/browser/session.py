"""Reusable browser session for human-controlled data collection.

This wraps Playwright for browser *lifecycle* (a real, visible browser the
human can drive) and uses a CDP session per page for *observation*, faithfully
reusing Jev's infrastructure:

  * ``snapshot.js`` (Jev's DOM observation) is evaluated via CDP
    ``Runtime.evaluate`` exactly as in Jev's ``browser_operation``.
  * ``fingerprint()`` is Jev's content hash, reused verbatim.
  * ``observe()`` mirrors Jev's observe path: evaluate snapshot -> hash ->
    ``Page.captureScreenshot`` (jpeg q72), with the same stale-retry loop.
  * Page-readiness waiting mirrors Jev's ``document.readyState == 'complete'``
    polling.

What is NOT carried over from Jev:
  * ``browser_harness`` (unavailable; Playwright provides the CDP transport).
  * ``act()`` / model-driven action execution. A human drives the browser; we
    only observe.
  * the background-tab + focus-emulation setup (agent-oriented); we launch a
    normal visible window.

The bridge: every browser-side event (panel + interaction) is sent through one
``expose_binding`` (``__dgRecord``). Each callback carries the originating
``Page``, so we can label events with a stable ``tab_id`` and support popups.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import time
from typing import TYPE_CHECKING, Any, Callable, Dict, Optional

from playwright.sync_api import (
    BrowserContext,
    CDPSession,
    Error as PlaywrightError,
    Page,
    Playwright,
)

from .config import BrowserConfig, reset_profile_dir
from .instrumentation import build_init_script, parse_raw

if TYPE_CHECKING:
    from .diagnostics import Diagnostics


class StalePage(RuntimeError):
    """The page navigated or its document changed during an operation."""


def fingerprint(state: Dict[str, Any]) -> str:
    """Jev's content hash: url + text + actions + scroll."""
    content = {k: state[k] for k in ("url", "text", "actions", "scroll")}
    return hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()


class BrowserSession:
    """Owns one Chromium browser/context and instruments every page in it."""

    def __init__(
        self,
        playwright: Playwright,
        *,
        headless: bool = False,
        viewport: Optional[Dict[str, int]] = None,
        on_raw: Optional[Callable[[Dict[str, Any], Page], None]] = None,
        launch_args: Optional[list] = None,
        config: Optional[BrowserConfig] = None,
        diagnostics: Optional["Diagnostics"] = None,
    ) -> None:
        self.pw = playwright
        self.headless = headless
        self.on_raw = on_raw
        self.config = config or BrowserConfig()
        # Opt-in diagnostics: explicit object, or auto-enable via DG_DIAGNOSTICS.
        if diagnostics is not None:
            self.diagnostics = diagnostics
        elif os.environ.get("DG_DIAGNOSTICS"):
            from .diagnostics import Diagnostics, sink_from_env

            self.diagnostics = Diagnostics(sink_from_env())
        else:
            self.diagnostics = None
        self._tab_ids: Dict[Page, str] = {}
        self._next_tab = 0
        self._cdp: Dict[Page, CDPSession] = {}
        self._closed = False

        args = launch_args or ["--disable-blink-features=AutomationControlled"]
        ctx_opts: Dict[str, Any] = {}
        if viewport is not None:
            ctx_opts["viewport"] = viewport
        else:
            ctx_opts["no_viewport"] = True

        if self.config.persistent:
            # Persistent profile: launch_persistent_context returns a
            # BrowserContext directly (no separate Browser object). Closing
            # that context closes the browser; the profile directory is
            # preserved on disk and reused on the next launch.
            profile = self.config.profile_dir
            if self.config.reset_profile:
                reset_profile_dir(profile)
            profile.mkdir(parents=True, exist_ok=True)
            self.context: BrowserContext = playwright.chromium.launch_persistent_context(
                str(profile),
                headless=headless,
                args=args,
                **ctx_opts,
            )
            # No standalone Browser handle for persistent contexts.
            self.browser = None
        else:
            # Legacy ephemeral path: launch a Browser, then a fresh context.
            self.browser = playwright.chromium.launch(headless=headless, args=args)
            self.context = self.browser.new_context(**ctx_opts)

        # The bridge must exist before the init script runs in any page.
        self.context.expose_binding("__dgRecord", self._on_binding)
        self.context.add_init_script(build_init_script())
        self.context.on("page", self._on_new_page)

        # Track tab closure so the loop can react when the human closes a tab.
        self.page: Page = self.context.new_page()
        self.page.on("close", lambda: self._on_page_closed(self.page))

        # Wire diagnostics last so the initial page already exists for the
        # explicit attach, and future popups are caught via the context event.
        if self.diagnostics is not None:
            self.diagnostics.attach_context(self.context)

    # ---- bridge -------------------------------------------------------------

    def _tab_id(self, page: Page) -> str:
        tid = self._tab_ids.get(page)
        if tid is None:
            self._next_tab += 1
            tid = f"tab-{self._next_tab}"
            self._tab_ids[page] = tid
        return tid

    def _on_new_page(self, page: Page) -> None:
        self._tab_id(page)
        page.on("close", lambda: self._on_page_closed(page))

    def _on_page_closed(self, page: Page) -> None:
        # Notify the collector via a synthetic raw event so it can react.
        if self.on_raw and not self._closed:
            try:
                self.on_raw(
                    {
                        "source": "browser",
                        "kind": "tab_closed",
                        "ts": int(time.time() * 1000),
                        "url": None,
                        "tab_id": self._tab_ids.get(page),
                    },
                    page,
                )
            except Exception:
                pass
        self._cdp.pop(page, None)

    def _on_binding(self, source: Dict[str, Any], payload: str) -> None:
        page = source.get("page")
        if page is None or self.on_raw is None:
            return
        try:
            record = parse_raw(payload)
        except Exception:
            return
        record["tab_id"] = self._tab_id(page)
        try:
            self.on_raw(record, page)
        except Exception:
            # Never let a collector error kill the binding path.
            pass

    # ---- navigation & readiness --------------------------------------------

    def goto(self, url: str, *, timeout_ms: int = 30000) -> None:
        """Navigate the primary page to *url* and wait for it to settle."""
        try:
            self.page.goto(url, wait_until="domcontentloaded", timeout=timeout_ms)
        except PlaywrightError:
            # A navigation error is surfaced to the caller (loop) as StalePage-ish.
            raise
        self.wait_ready(self.page)

    @staticmethod
    def wait_ready(page: Page, *, timeout_s: float = 15.0) -> None:
        deadline = time.monotonic() + timeout_s
        while time.monotonic() < deadline:
            try:
                if page.evaluate("document.readyState") in ("complete", "interactive"):
                    break
            except PlaywrightError:
                pass
            time.sleep(0.02)

    # ---- CDP observation (reuses Jev's snapshot.js) -------------------------

    def _cdp_session(self, page: Page) -> CDPSession:
        sess = self._cdp.get(page)
        if sess is None:
            sess = page.context.new_cdp_session(page)
            self._cdp[page] = sess
        return sess

    def evaluate(self, page: Page, expression: str):
        """CDP Runtime.evaluate with staleness detection (Jev's pattern)."""
        sess = self._cdp_session(page)
        response = sess.send(
            "Runtime.evaluate",
            {"expression": expression, "returnByValue": True},
        )
        if response.get("exceptionDetails"):
            raise StalePage("Document changed during evaluation")
        return response.get("result", {}).get("value")

    def observe(self, page: Optional[Page] = None, *, screenshot: bool = True) -> Dict[str, Any]:
        """Capture a full DOM observation (Jev's snapshot.js) + optional screenshot."""
        from .instrumentation import snapshot_js

        page = page or self.page
        for attempt in range(10):
            try:
                info = self.evaluate(page, snapshot_js())
                if info is None:
                    raise StalePage("Document is navigating (no body)")
                info["fingerprint"] = fingerprint(info)
                if screenshot:
                    sess = self._cdp_session(page)
                    shot = sess.send("Page.captureScreenshot", {"format": "jpeg", "quality": 72})
                    info["screenshot"] = base64.b64decode(shot["data"])
                return info
            except StalePage:
                if attempt == 9:
                    raise
                time.sleep(0.02)
        raise StalePage("Page did not settle")

    def fresh(self, page: Optional[Page], observation: Dict[str, Any]) -> bool:
        """Lightweight freshness check: re-read snapshot marker and compare.

        Mirrors Jev's ``fresh()`` semantics (identity + semantics, no geometry).
        Runs a full snapshot read, so use sparingly.
        """
        from .instrumentation import snapshot_js

        page = page or self.page
        try:
            current = self.evaluate(page, f"(() => {{ const s=({snapshot_js()}); return s ? s.marker : null; }})()")
        except StalePage:
            return False
        return current == observation.get("marker")

    def fingerprint_changed(self, page: Optional[Page], observation: Dict[str, Any]) -> bool:
        """True if the page's current fingerprint differs from *observation*'s."""
        try:
            info = self.evaluate(page, "(" + _snapshot_expr() + ")")
        except StalePage:
            return True
        if info is None:
            return True
        return fingerprint(info) != observation.get("fingerprint")

    @property
    def pages(self):
        return list(self.context.pages)

    @property
    def is_connected(self) -> bool:
        if self._closed:
            return False
        try:
            # Persistent context has no standalone Browser handle; the
            # presence of live pages is the reliable signal. For the legacy
            # ephemeral path we also require the Browser to be connected.
            if self.browser is not None and not self.browser.is_connected():
                return False
            return bool(self.context.pages)
        except Exception:
            return False

    # ---- lifecycle ----------------------------------------------------------

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        for sess in list(self._cdp.values()):
            try:
                sess.detach()
            except Exception:
                pass
        self._cdp.clear()
        # Closing a persistent context closes the browser it owns and flushes
        # profile state (cookies, local storage) to disk. For the legacy path
        # we close both context and browser explicitly. Either way the profile
        # directory on disk is preserved.
        try:
            self.context.close()
        except Exception:
            pass
        if self.browser is not None:
            try:
                if self.browser.is_connected():
                    self.browser.close()
            except Exception:
                pass


def _snapshot_expr() -> str:
    from .instrumentation import snapshot_js

    return snapshot_js()


__all__ = ["BrowserSession", "StalePage", "fingerprint"]
