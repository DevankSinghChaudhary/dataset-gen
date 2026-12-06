"""Optional structured diagnostics for browser sessions.

This module exists to support *evidence-based diagnosis* of issues like
verification-loop symptoms. It is strictly opt-in: nothing happens unless a
:class:`Diagnostics` instance is passed to :class:`BrowserSession` or the
``DG_DIAGNOSTICS`` environment variable is set.

What it captures
----------------
  - page / context lifecycle (new page, close)
  - main-frame navigations (sanitized URLs, with a ``reload`` flag when the
    URL is unchanged) -- reveals a site reloading itself in a loop
  - uncaught JavaScript exceptions (``pageerror``)
  - console warnings and errors
  - failed network requests (URL + failure text, no bodies)
  - HTTP responses with status >= 400 (URL + status, no bodies)
  - cookie *names* present and localStorage key *counts* (NEVER values)

Privacy
-------
Cookie values, auth tokens, CAPTCHA answers, challenge tokens, and personal
data are never recorded. URLs are sanitized of sensitive query parameters
(password, token, secret, api_key, ...). Only names and counts are logged
for storage state.

The diagnostics stream is plain JSON lines so it can be grepped, piped, or
diffed against a reference run.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
from pathlib import Path
from typing import Any, Callable, Dict, Optional, Set
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

# Reused heuristic: parameter names that may carry secrets. Kept in sync with
# collector._SENSITIVE_PARAM so diagnostics and records agree on redaction.
_SENSITIVE_PARAM = re.compile(
    r"(password|passwd|pwd|token|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"cvv|cvc|csc|ssn|auth|session|credential)",
    re.IGNORECASE,
)


def sanitize_url(url: Optional[str]) -> Optional[str]:
    """Redact sensitive query parameters from *url*."""
    if not url:
        return url
    try:
        parts = urlsplit(url)
        if not parts.query:
            return url
        qs = [
            (k, "[redacted]" if _SENSITIVE_PARAM.search(k) else v)
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
        ]
        return urlunsplit((parts.scheme, parts.netloc, parts.path, urlencode(qs), parts.fragment))
    except Exception:
        return url


def sink_from_env() -> Optional[Callable[[str], None]]:
    """Build a sink from the ``DG_DIAGNOSTICS`` env var.

    Values:
      - unset / empty  -> ``None`` (diagnostics disabled)
      - ``"1"`` or ``"stderr"`` -> write to stderr
      - ``"stdout"`` -> write to stdout
      - any other string -> treated as a file path (appended)
    """
    val = (os.environ.get("DG_DIAGNOSTICS") or "").strip()
    if not val:
        return None
    if val in ("1", "stderr"):
        return lambda line: (sys.stderr.write(line + "\n"), sys.stderr.flush())
    if val == "stdout":
        return lambda line: (sys.stdout.write(line + "\n"), sys.stdout.flush())
    fh = open(val, "a", encoding="utf-8")

    def _file_sink(line: str, _fh=fh) -> None:
        _fh.write(line + "\n")
        _fh.flush()

    return _file_sink


class Diagnostics:
    """Structured, opt-in browser-session diagnostics.

    Attach to a :class:`playwright.sync_api.BrowserContext` via
    :meth:`attach_context`; page-level hooks are wired automatically for the
    initial page and every popup.
    """

    def __init__(self, sink: Optional[Callable[[str], None]] = None) -> None:
        self._sink: Callable[[str], None] = sink or (
            lambda line: (sys.stderr.write(line + "\n"), sys.stderr.flush())
        )
        self._seq = 0
        self._attached: Set[int] = set()
        self._last_main_url: Dict[int, Optional[str]] = {}

    # ---- emission ----------------------------------------------------------

    def _emit(self, **fields: Any) -> None:
        self._seq += 1
        rec: Dict[str, Any] = {"diag_seq": self._seq, "ts": int(time.time() * 1000), **fields}
        try:
            self._sink(json.dumps(rec, ensure_ascii=False))
        except Exception:
            pass

    # ---- attachment --------------------------------------------------------

    def attach_context(self, context: Any) -> None:
        """Subscribe to the context's page stream and wire every existing page."""
        context.on("page", lambda page: self._attach_page(page))
        for page in list(context.pages):
            self._attach_page(page)

    def _attach_page(self, page: Any) -> None:
        pid = id(page)
        if pid in self._attached:
            return
        self._attached.add(pid)
        try:
            self._emit(kind="page_open", url=sanitize_url(page.url) or None)
        except Exception:
            pass

        def _on_close(_p=page) -> None:
            try:
                self._emit(kind="page_close", url=sanitize_url(_p.url) or None)
            except Exception:
                pass

        def _on_pageerror(err: Any) -> None:
            try:
                self._emit(kind="js_error", message=str(err)[:500])
            except Exception:
                pass

        def _on_console(msg: Any) -> None:
            try:
                if msg.type in ("error", "warning"):
                    self._emit(kind="console", level=msg.type, text=str(msg.text)[:300])
            except Exception:
                pass

        def _on_requestfailed(req: Any) -> None:
            try:
                self._emit(
                    kind="request_failed",
                    url=sanitize_url(req.url),
                    method=req.method,
                    failure=str(req.failure or "")[:200],
                )
            except Exception:
                pass

        def _on_response(resp: Any) -> None:
            try:
                if resp.status >= 400:
                    self._emit(
                        kind="response",
                        url=sanitize_url(resp.url),
                        status=resp.status,
                        method=resp.request.method,
                    )
            except Exception:
                pass

        def _on_framenavigated(frame: Any, _p=page) -> None:
            try:
                if frame != _p.main_frame:
                    return
                url = sanitize_url(frame.url) or ""
                pid2 = id(_p)
                prev = self._last_main_url.get(pid2)
                self._last_main_url[pid2] = url
                self._emit(
                    kind="navigation",
                    frame="main",
                    url=url,
                    prev_url=prev,
                    reload=bool(prev and prev == url),
                )
                # Light storage probe: cookie NAMES only, never values.
                self._log_cookie_names(_p)
            except Exception:
                pass

        page.on("close", _on_close)
        page.on("pageerror", _on_pageerror)
        page.on("console", _on_console)
        page.on("requestfailed", _on_requestfailed)
        page.on("response", _on_response)
        page.on("framenavigated", _on_framenavigated)

    # ---- manual probes -----------------------------------------------------

    def _log_cookie_names(self, page: Any) -> None:
        """Log cookie *names* present for the page's origin. Never values."""
        try:
            cookies = page.context.cookies()
            names = sorted({c.get("name", "") for c in cookies if c.get("name")})
            self._emit(kind="cookies", names=names, count=len(names))
        except Exception:
            pass

    def snapshot_storage(self, page: Any) -> None:
        """Manual probe: cookie names + localStorage key count (never values).

        Safe to call on a settled page. Skips localStorage if the page is
        cross-origin or navigating.
        """
        self._log_cookie_names(page)
        try:
            ls_count = page.evaluate(
                "() => { try { return window.localStorage ? window.localStorage.length : -1; } catch (e) { return -1; } }"
            )
            self._emit(kind="local_storage", key_count=ls_count)
        except Exception:
            pass


__all__ = ["Diagnostics", "sanitize_url", "sink_from_env"]
