"""Event correlation and structured-record construction.

The collector turns raw browser-bridge events into ordered, self-describing
records and decides *when* to capture a full DOM observation. It owns:

  * a monotonic sequence counter (so event order and gaps are recoverable),
  * per-tab "last observation" tracking,
  * the before/after observation pairing for each human action,
  * sanitisation of emitted observations (no passwords, tokens, or sensitive
    form values; Jev's ``snapshot.js`` already excludes password/file/hidden
    fields; we additionally redact values whose label looks sensitive and mask
    long digit runs in visible text).

Observation strategy (avoids per-tick snapshots):

  * On ``page_ready`` (every new document) -> one initial observation. If a
    pending action caused this navigation, that observation is its "after".
  * On a human action / SPA navigation -> record the transition immediately
    with ``before_seq`` = last observation, then capture an "after" observation
    ~200ms later (let the page react) linked back via ``after_of``.
  * On a panel event -> attach the current ``observation_seq``; no snapshot.
  * If the page is navigating when we try to observe, the pending after is left
    for the new document's ``page_ready`` to consume, or dropped after a grace
    period.

Records are plain dicts so any ``on_event`` callable (recorder) can persist
them without depending on browser internals.
"""

from __future__ import annotations

import re
import sys
import time
from collections import deque
from collections.abc import Callable
from dataclasses import asdict, dataclass
from typing import Any

from .session import BrowserSession, StalePage

# Heuristic: labels that indicate a sensitive field even when type != password.
_SENSITIVE_LABEL = re.compile(
    r"password|passwd|pwd|passcode|card number|cardnumber|card-number|cvv|cvc|csc|"
    r"ssn|social security|secret|token|otp|one.?time.?code|pin",
    re.IGNORECASE,
)
# Long digit runs that look like card / account numbers.
_DIGIT_RUN = re.compile(r"\b\d{13,19}\b")
# URL query parameters that may carry secrets (GET-form submissions, OAuth, etc.).
_SENSITIVE_PARAM = re.compile(
    r"(password|passwd|pwd|token|secret|api[_-]?key|access[_-]?token|refresh[_-]?token|"
    r"cvv|cvc|csc|ssn|auth|session|credential)",
    re.IGNORECASE,
)


def _sanitize_url(url: str | None) -> str | None:
    """Redact URL query parameters whose names look sensitive."""
    if not url:
        return url
    try:
        from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

        parts = urlsplit(url)
        if not parts.query:
            return url
        qs = [
            (k, ("[redacted]" if _SENSITIVE_PARAM.search(k) else v))
            for k, v in parse_qsl(parts.query, keep_blank_values=True)
        ]
        return urlunsplit(
            (parts.scheme, parts.netloc, parts.path, urlencode(qs), parts.fragment)
        )
    except Exception:
        return url


# How long after an action to wait before capturing the "after" observation.
_SETTLE_S = 0.20
# Give up on a pending after-observation if the page never settles.
_PENDING_TIMEOUT_S = 2.0


@dataclass
class Event:
    seq: int
    session_id: str
    kind: str
    ts: int
    tab_id: str | None = None
    view_id: str | None = None
    url: str | None = None
    subtype: str | None = None
    before_seq: int | None = None
    after_of: int | None = None
    observation_seq: int | None = None
    target: dict[str, Any] | None = None
    value: Any = None
    redacted: bool | None = None
    scroll: dict[str, Any] | None = None
    modifiers: dict[str, Any] | None = None
    key: str | None = None
    code: str | None = None
    from_url: str | None = None
    to_url: str | None = None
    status: str | None = None
    reason: str | None = None
    fingerprint: str | None = None
    observation: dict[str, Any] | None = None
    screenshot: bytes | None = None
    panel_type: str | None = None
    panel_value: str | None = None

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        out: dict[str, Any] = {}
        for k, v in d.items():
            if v is None:
                continue
            if k in ("url", "from_url", "to_url") and isinstance(v, str):
                v = _sanitize_url(v)
            out[k] = v
        return out


class Collector:
    def __init__(
        self,
        session_id: str,
        session: BrowserSession,
        on_event: Callable[[dict[str, Any]], None],
        *,
        screenshot: bool = True,
    ) -> None:
        self.session_id = session_id
        self.session = session
        self.on_event = on_event
        self.screenshot = screenshot

        self._seq = 0
        self._raw: deque[tuple] = deque()
        self.last_obs: dict[str, int] = {}  # tab_id -> observation seq
        self.last_url: dict[str, str | None] = {}  # tab_id -> last seen url
        self.pending_after: dict[
            str, int
        ] = {}  # tab_id -> action/nav seq awaiting after-obs
        self.due_obs: dict[str, float] = {}  # tab_id -> monotonic deadline
        self.tab_pages: dict[str, Any] = {}  # tab_id -> Page
        self.pending_since: dict[str, float] = {}  # tab_id -> when pending started

        self.terminated = False
        self.end_status: str | None = None
        self.end_reason: str | None = None

    # ---- raw intake (called from the Playwright binding thread) ------------

    def enqueue_raw(self, record: dict[str, Any], page: Any) -> None:
        """Fast, non-blocking intake. The pump drains this on its own thread."""
        self._raw.append((record, page))

    # ---- emission ----------------------------------------------------------

    def _seq_next(self) -> int:
        self._seq += 1
        return self._seq

    def _emit(self, **fields) -> dict[str, Any]:
        fields.setdefault("ts", int(time.time() * 1000))
        event = Event(seq=self._seq_next(), session_id=self.session_id, **fields)
        d = event.to_dict()
        self.on_event(d)
        return d

    def emit_session_start(self, url: str) -> None:
        self._emit(kind="session_start", url=url)

    def emit_session_end(self, status: str, reason: str) -> None:
        if self.terminated:
            return
        self.terminated = True
        self.end_status = status
        self.end_reason = reason
        self._emit(kind="session_end", status=status, reason=reason)

    # ---- main processing (called by the loop pump) -------------------------

    def process(self) -> None:
        """Drain all queued raw events; build records; detect termination."""
        while self._raw:
            record, page = self._raw.popleft()
            try:
                self._handle(record, page)
            except Exception as exc:  # pragma: no cover - defensive
                # A single bad event must not kill the loop, but it should not
                # vanish silently either.
                print(f"[dataset_gen] dropped event: {exc!r}", file=sys.stderr)
                continue
            if self.terminated:
                return

    def _handle(self, record: dict[str, Any], page: Any) -> None:
        source = record.get("source")
        kind = record.get("kind")
        tab_id = record.get("tab_id")
        if tab_id:
            self.tab_pages[tab_id] = page

        if source == "browser" and kind == "tab_closed":
            self._on_tab_closed(page)
            return

        if source == "panel":
            self._on_panel(record, tab_id)
            return

        if source == "web":
            if kind == "page_ready":
                self._on_page_ready(record, page, tab_id)
            elif kind == "navigation":
                self._on_navigation(record, tab_id)
            elif kind in ("click", "input", "scroll", "keydown", "submit"):
                self._on_action(record, tab_id)
            return

    # ---- web events --------------------------------------------------------

    def _on_page_ready(
        self, record: dict[str, Any], page: Any, tab_id: str | None
    ) -> None:
        # New document loaded. A full-page navigation (initial load, link click,
        # back/forward, popup) shows up here, not as a SPA navigation event, so
        # we emit a navigation record for it. If a pending action caused this
        # navigation, the observation we capture is that action's "after".
        url = record.get("url")
        prev = self.last_url.get(tab_id) if tab_id else None
        after_of = None
        if tab_id and tab_id in self.pending_after:
            after_of = self.pending_after.pop(tab_id)
            self.due_obs.pop(tab_id, None)
            self.pending_since.pop(tab_id, None)
        if tab_id and url and url != prev:
            self._emit(
                kind="navigation",
                subtype="load",
                tab_id=tab_id,
                view_id=record.get("view_id"),
                url=url,
                ts=int(record.get("ts", time.time() * 1000)),
                before_seq=self.last_obs.get(tab_id),
                from_url=prev,
                to_url=url,
            )
        if tab_id:
            self.last_url[tab_id] = url
        self._capture_observation(page, tab_id, after_of=after_of, url=url)

    def _on_navigation(self, record: dict[str, Any], tab_id: str | None) -> None:
        before = self.last_obs.get(tab_id) if tab_id else None
        ev = self._emit(
            kind="navigation",
            subtype=record.get("nav_kind"),
            tab_id=tab_id,
            view_id=record.get("view_id"),
            url=record.get("to") or record.get("url"),
            ts=int(record.get("ts", time.time() * 1000)),
            before_seq=before,
            from_url=record.get("from"),
            to_url=record.get("to"),
        )
        if tab_id:
            self.last_url[tab_id] = record.get("to") or record.get("url")
            self.pending_after[tab_id] = ev["seq"]
            self.due_obs[tab_id] = time.monotonic() + _SETTLE_S
            self.pending_since.setdefault(tab_id, time.monotonic())

    def _on_action(self, record: dict[str, Any], tab_id: str | None) -> None:
        before = self.last_obs.get(tab_id) if tab_id else None
        self._emit(
            kind="action",
            subtype=record.get("kind"),
            tab_id=tab_id,
            view_id=record.get("view_id"),
            url=record.get("url"),
            ts=int(record.get("ts", time.time() * 1000)),
            before_seq=before,
            target=record.get("target"),
            value=record.get("value"),
            redacted=record.get("redacted"),
            scroll=record.get("scroll"),
            modifiers=record.get("modifiers"),
            key=record.get("key"),
            code=record.get("code"),
        )
        if tab_id:
            self.pending_after[tab_id] = self._seq
            self.due_obs[tab_id] = time.monotonic() + _SETTLE_S
            self.pending_since.setdefault(tab_id, time.monotonic())

    # ---- panel events ------------------------------------------------------

    def _on_panel(self, record: dict[str, Any], tab_id: str | None) -> None:
        ptype = record.get("panel_type")
        value = record.get("value")
        self._emit(
            kind="panel",
            subtype=ptype,
            tab_id=tab_id,
            url=record.get("url"),
            ts=int(record.get("ts", time.time() * 1000)),
            panel_type=ptype,
            panel_value=value,
            observation_seq=self.last_obs.get(tab_id) if tab_id else None,
        )
        # Termination semantics: the human ends the run.
        if ptype == "navigation" and value in ("done", "blocked"):
            self.emit_session_end(
                status=str(value),
                reason="human marked task " + str(value),
            )
        elif ptype == "decision" and value == "skip":
            self.emit_session_end(status="skipped", reason="human skipped the task")
        # "continue" and "save" are non-terminal: save is a checkpoint the
        # recorder can act on by inspecting the emitted panel event.

    # ---- tab closure -------------------------------------------------------

    def _on_tab_closed(self, page: Any) -> None:
        tab_id = None
        for tid, p in list(self.tab_pages.items()):
            if p is page:
                tab_id = tid
                break
        self._emit(kind="tab_closed", tab_id=tab_id)
        if page is self.session.page or not self.session.pages:
            self.emit_session_end(
                status="browser_closed",
                reason="main tab closed"
                if page is self.session.page
                else "all tabs closed",
            )

    # ---- observation capture ----------------------------------------------

    def capture_due_observations(self) -> None:
        """Capture after-observations whose settle time has elapsed."""
        now = time.monotonic()
        for tab_id, deadline in list(self.due_obs.items()):
            if deadline > now:
                continue
            seq = self.pending_after.get(tab_id)
            if seq is None:
                self.due_obs.pop(tab_id, None)
                continue
            page = self.tab_pages.get(tab_id)
            # Drop if the page is gone.
            if page is None or page.is_closed():
                self.pending_after.pop(tab_id, None)
                self.due_obs.pop(tab_id, None)
                self.pending_since.pop(tab_id, None)
                continue
            # Give up if it's been pending too long (e.g. cross-origin nav).
            since = self.pending_since.get(tab_id, now)
            try:
                self._capture_observation(page, tab_id, after_of=seq)
                self.pending_after.pop(tab_id, None)
                self.due_obs.pop(tab_id, None)
                self.pending_since.pop(tab_id, None)
            except StalePage:
                if now - since > _PENDING_TIMEOUT_S:
                    self.pending_after.pop(tab_id, None)
                    self.due_obs.pop(tab_id, None)
                    self.pending_since.pop(tab_id, None)
                # else leave pending; page_ready of the new doc will consume it,
                # or we retry next pump.

    def ensure_initial_observation(self, page: Any) -> None:
        """If a page has no observation yet (e.g. page_ready missed), capture one."""
        tab_id = self._tab_id_of(page)
        if tab_id and tab_id in self.last_obs:
            return
        try:
            self._capture_observation(page, tab_id)
        except StalePage:
            pass

    def _capture_observation(
        self,
        page: Any,
        tab_id: str | None,
        *,
        after_of: int | None = None,
        url: str | None = None,
    ) -> None:
        info = self.session.observe(page, screenshot=self.screenshot)
        screenshot = info.get("screenshot")
        ev = self._emit(
            kind="observation",
            tab_id=tab_id,
            url=info.get("url") or url,
            after_of=after_of,
            fingerprint=info.get("fingerprint"),
            observation=_sanitize_observation(info),
            screenshot=screenshot,
        )
        if tab_id:
            self.last_obs[tab_id] = ev["seq"]

    def _tab_id_of(self, page: Any) -> str | None:
        for tid, p in self.tab_pages.items():
            if p is page:
                return tid
        # Fall back to the session's mapping.
        return getattr(page, "_dg_tab_id", None)


# ---- sanitisation ----------------------------------------------------------

# Jev's snapshot.js keeps these internal fields for freshness; they are not
# dataset content and may carry large/sensitive context, so we never emit them.
_INTERNAL_OBS_FIELDS = ("marker", "page_key", "guards", "screenshot")


def _sanitize_observation(info: dict[str, Any]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in info.items():
        if k in _INTERNAL_OBS_FIELDS:
            continue
        if k == "actions":
            out["actions"] = [_sanitize_action(a) for a in v]
        elif k == "text":
            out["text"] = _DIGIT_RUN.sub("[redacted-digits]", v or "")
        elif k == "url" and isinstance(v, str):
            out["url"] = _sanitize_url(v)
        else:
            out[k] = v
    return out


def _sanitize_action(action: dict[str, Any]) -> dict[str, Any]:
    if action.get("kind") == "fill":
        label = action.get("label") or ""
        if _SENSITIVE_LABEL.search(label):
            action = dict(action)
            action["value"] = "[redacted]"
    return action


__all__ = ["Collector", "Event"]
