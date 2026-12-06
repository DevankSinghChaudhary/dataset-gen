"""Integration tests for dataset_gen.browser.

Run with::

    cd <project root>
    PYTHONPATH=. python tests/test_loop.py

These tests drive a real headless Chromium against a local fixture site. They
use the public building blocks (BrowserSession + Collector) directly so the
test can act as the "human", plus one end-to-end test of the blocking
``browser_loop`` against a self-driving fixture page.
"""

from __future__ import annotations

import http.server
import shutil
import socketserver
import tempfile
import threading
import time
from pathlib import Path

from playwright.sync_api import sync_playwright

from dataset_gen.browser import (
    BrowserConfig,
    BrowserSession,
    Collector,
    InMemoryRecorder,
    browser_loop,
)

FIXTURES = (
    Path(__file__).resolve().parent.parent / "dataset_gen" / "browser" / "fixtures"
)


# ---- local HTTP server -----------------------------------------------------


class _Handler(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **kw):
        super().__init__(*a, directory=str(FIXTURES), **kw)

    def log_message(self, *a):  # silence
        pass


class _Server:
    def __init__(self):
        self.httpd = socketserver.TCPServer(("127.0.0.1", 0), _Handler)
        self.port = self.httpd.server_address[1]
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    def start(self):
        self.thread.start()
        return self

    @property
    def base(self):
        return f"http://127.0.0.1:{self.port}/"

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


# ---- harness: BrowserSession + Collector driven by the test ("human") -----


class Harness:
    def __init__(
        self,
        base,
        *,
        screenshot=True,
        viewport=None,
        profile=None,
        reset=False,
        persistent=True,
    ):
        self.base = base
        self._pw = sync_playwright().start()
        # Default to a hermetic temp persistent profile so every existing test
        # exercises the persistent code path without writing into the working
        # directory. Callers that need a stable profile across Harness instances
        # (e.g. the persistence tests) pass ``profile`` explicitly.
        self._own_profile = False
        if profile is None:
            profile = Path(tempfile.mkdtemp(prefix="dg_test_")) / "profile"
            self._own_profile = True
        self._profile = Path(profile)
        config = BrowserConfig(
            persistent=persistent,
            profile_dir=self._profile,
            reset_profile=reset,
        )
        self.session = BrowserSession(
            self._pw,
            headless=True,
            viewport=viewport or {"width": 1120, "height": 780},
            on_raw=None,
            config=config,
        )
        self.recorder = InMemoryRecorder()
        self.collector = Collector(
            "test-session", self.session, self.recorder.record, screenshot=screenshot
        )
        self.session.on_raw = self.collector.enqueue_raw
        self.page = self.session.page
        self._started = False

    def goto(self, path):
        if not self._started:
            self.collector.emit_session_start(self.base + path)
            self._started = True
        self.session.goto(self.base + path)
        self.settle(150)

    def settle(self, ms=300):
        # Pump, then drain + capture. An action's "after" observation is
        # scheduled ~200ms after the action is processed, so we loop a little
        # until pending observations have been captured.
        self._wait(ms)
        for _ in range(4):
            self.collector.process()
            self.collector.capture_due_observations()
            if not self.collector.pending_after and not self.collector._raw:
                break
            self._wait(220)

    def _wait(self, ms):
        live = None
        for pg in self.session.pages:
            if not pg.is_closed():
                live = pg
                break
        if live is not None:
            try:
                live.wait_for_timeout(ms)
            except Exception:
                pass
        else:
            time.sleep(ms / 1000.0)

    def click(self, sel):
        self.page.click(sel)
        self.settle(300)  # > _SETTLE_S so the after-observation is captured

    def fill(self, sel, text):
        self.page.fill(sel, text)
        self.settle(450)  # input debounce is 350ms

    def press(self, key):
        self.page.keyboard.press(key)
        self.settle(150)

    def scroll(self, y):
        self.page.evaluate(f"window.scrollTo(0, {y})")
        self.settle(300)  # > 220ms scroll debounce

    def panel(self, group, value):
        self.page.evaluate(
            """([g, v]) => {
              const host = document.querySelector('#browser-panel-host');
              const btn = host.shadowRoot.querySelector(`.opt[data-group="${g}"][data-value="${v}"]`);
              if (!btn) throw new Error('panel button not found: ' + g + '/' + v);
              btn.click();
            }""",
            [group, value],
        )
        self.settle(150)

    def back(self):
        self.page.go_back()
        self.settle(250)

    def forward(self):
        self.page.go_forward()
        self.settle(250)

    def close(self):
        self.session.close()
        self._pw.stop()
        if self._own_profile:
            shutil.rmtree(self._profile.parent, ignore_errors=True)

    # event helpers
    def events(self, kind=None):
        return [
            e for e in self.recorder.events if kind is None or e.get("kind") == kind
        ]


PASS = 0
FAIL = 0


def check(name, cond, detail=""):
    global PASS, FAIL
    if cond:
        PASS += 1
        print(f"  PASS  {name}")
    else:
        FAIL += 1
        print(f"  FAIL  {name}  {detail}")


# ---- tests -----------------------------------------------------------------


def test_open_initial_url_and_inject_panel(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        check(
            "session_start emitted",
            any(e["kind"] == "session_start" for e in h.events()),
        )
        obs = h.events("observation")
        check("initial observation captured", len(obs) >= 1, f"got {len(obs)}")
        check(
            "observation url is app.html",
            obs and obs[0]["url"].endswith("app.html"),
            obs[0]["url"] if obs else "",
        )
        check("observation has fingerprint", obs and obs[0].get("fingerprint"))
        check("observation has text", obs and obs[0]["observation"]["text"])
        mounted = h.page.evaluate(
            "() => !!document.querySelector('#browser-panel-host')"
        )
        check("BrowserPanel mounted", mounted)
        has_panel = h.page.evaluate("() => typeof window.BrowserPanel === 'object'")
        check("window.BrowserPanel defined", has_panel)
    finally:
        h.close()


def test_click_button(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        before_actions = len(h.events("action"))
        h.click("#btn")
        actions = [a for a in h.events("action") if a["subtype"] == "click"]
        check("click action emitted", len(actions) == 1, f"got {len(actions)}")
        if actions:
            a = actions[0]
            check(
                "click target is #btn",
                a["target"]["id"] == "btn",
                a["target"].get("id"),
            )
            check("click has before_seq", a.get("before_seq") is not None)
            # an after-observation should follow, linked via after_of
            after_obs = [
                o for o in h.events("observation") if o.get("after_of") == a["seq"]
            ]
            check(
                "after-observation linked to click",
                len(after_obs) == 1,
                f"got {len(after_obs)}",
            )
        count = h.page.evaluate("() => document.getElementById('count').textContent")
        check("host button incremented", count == "1", count)
    finally:
        h.close()


def test_click_link_navigation(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.click("#next")
        check("navigated to app2", h.page.url.endswith("app2.html"), h.page.url)
        # a page_ready for app2 should have produced an observation of app2
        obs = [o for o in h.events("observation") if o["url"].endswith("app2.html")]
        check("observation of app2 captured", len(obs) >= 1, f"got {len(obs)}")
    finally:
        h.close()


def test_enter_text(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.fill("#text", "hello world")
        inputs = [a for a in h.events("action") if a["subtype"] == "input"]
        check("input action emitted", len(inputs) == 1, f"got {len(inputs)}")
        if inputs:
            check(
                "input value recorded",
                inputs[0]["value"] == "hello world",
                inputs[0].get("value"),
            )
            check("input target is #text", inputs[0]["target"]["id"] == "text")
    finally:
        h.close()


def test_password_redacted(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.fill("#pw", "supersecret")
        inputs = [a for a in h.events("action") if a["subtype"] == "input"]
        check("password input captured", len(inputs) == 1, f"got {len(inputs)}")
        if inputs:
            check(
                "password value redacted",
                inputs[0]["value"] == "[redacted]",
                inputs[0].get("value"),
            )
            check("password redacted flag", inputs[0].get("redacted") is True)
        # also: password must not appear in any observation action value
        leak = False
        for o in h.events("observation"):
            for act in o["observation"].get("actions", []):
                if act.get("value") == "supersecret":
                    leak = True
        check("password not leaked into observations", not leak)
    finally:
        h.close()


def test_scroll(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.scroll(600)
        scrolls = [a for a in h.events("action") if a["subtype"] == "scroll"]
        check("scroll action emitted", len(scrolls) >= 1, f"got {len(scrolls)}")
        if scrolls:
            check("scroll y > 0", scrolls[-1]["scroll"]["y"] > 0, scrolls[-1]["scroll"])
        # not an excessive number of scroll events for one gesture
        check("scroll not excessive", len(scrolls) <= 2, f"got {len(scrolls)}")
    finally:
        h.close()


def test_back_forward(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.click("#next")  # -> app2
        h.back()  # -> app1
        check("back to app", h.page.url.endswith("app.html"), h.page.url)
        h.forward()  # -> app2
        check("forward to app2", h.page.url.endswith("app2.html"), h.page.url)
        nav = h.events("navigation")
        check(
            "navigation events emitted for back/forward",
            len(nav) >= 2,
            f"got {len(nav)}",
        )
    finally:
        h.close()


def test_panel_annotations_and_decisions(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.panel("annotation", "useful")
        h.panel("decision", "continue")
        h.panel("decision", "save")
        panels = h.events("panel")
        kinds = [(p["panel_type"], p["panel_value"]) for p in panels]
        check(
            "annotation useful emitted", ("annotation", "useful") in kinds, str(kinds)
        )
        check(
            "decision continue emitted", ("decision", "continue") in kinds, str(kinds)
        )
        check("decision save emitted", ("decision", "save") in kinds, str(kinds))
        check("continue/save are non-terminal", not h.collector.terminated)
    finally:
        h.close()


def test_panel_skip_done_blocked(srv):
    for value, status in [
        ("skip", "skipped"),
        ("done", "done"),
        ("blocked", "blocked"),
    ]:
        group = "decision" if value == "skip" else "navigation"
        h = Harness(srv.base)
        try:
            h.goto("app.html")
            h.panel(group, value)
            check(
                f"panel {value} terminates with {status}",
                h.collector.terminated and h.collector.end_status == status,
                f"terminated={h.collector.terminated} status={h.collector.end_status}",
            )
            check(
                f"session_end emitted for {value}",
                any(
                    e["kind"] == "session_end" and e["status"] == status
                    for e in h.events()
                ),
            )
        finally:
            h.close()


def test_panel_clicks_not_recorded_as_web(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        before = len(h.events("action"))
        h.panel("annotation", "useful")
        h.panel("decision", "save")
        after_actions = [a for a in h.events("action") if a["seq"] > 0]
        # No new web 'click' actions from panel button presses
        new_clicks = [a for a in h.events("action") if a["subtype"] == "click"]
        check(
            "no web click from panel buttons",
            len(new_clicks) == 0,
            f"got {len(new_clicks)}",
        )
        doc_count = h.page.evaluate(
            "() => +document.getElementById('doc-count').textContent"
        )
        check(
            "host document-click counter unchanged by panel",
            doc_count == 0,
            str(doc_count),
        )
        # panel events themselves ARE recorded
        check("panel events recorded", len(h.events("panel")) >= 2)
    finally:
        h.close()


def test_new_tab_and_closure(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        with h.page.context.expect_page() as new_info:
            h.page.click("#blank")
        popup = new_info.value
        popup.wait_for_load_state()
        h.settle(200)
        # a page_ready for the popup should have produced an observation
        popup_obs = [
            o
            for o in h.events("observation")
            if o.get("tab_id") and o["url"].endswith("app2.html")
        ]
        check(
            "popup observation captured", len(popup_obs) >= 1, f"got {len(popup_obs)}"
        )
        popup.close()
        h.settle(200)
        check("tab_closed emitted", any(e["kind"] == "tab_closed" for e in h.events()))
        check("popup closure non-terminal (main tab alive)", not h.collector.terminated)
        # now close the main tab
        h.page.close()
        h.settle(200)
        check(
            "main tab closure terminates",
            h.collector.terminated and h.collector.end_status == "browser_closed",
            f"status={h.collector.end_status}",
        )
    finally:
        h.close()


def test_navigation_failure():
    # A URL that refuses the connection -> navigation_failed.
    # Non-persistent config keeps the test hermetic (no profile written to cwd).
    result = browser_loop(
        "http://127.0.0.1:1/does-not-exist",
        recorder=InMemoryRecorder(),
        headless=True,
        max_duration_s=10,
        config=BrowserConfig(persistent=False),
    )
    check(
        "navigation failure -> status",
        result.status == "navigation_failed",
        str(result.status),
    )
    ends = [e for e in result.recorder.events if e["kind"] == "session_end"]
    check("session_end for navigation failure", len(ends) == 1)


def test_close_cleanup(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
    finally:
        h.close()
    check("browser disconnected after close", not h.session.is_connected)


def test_event_ordering_and_seq(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.click("#btn")
        h.fill("#text", "abc")
        h.panel("annotation", "useful")
        seqs = [e["seq"] for e in h.recorder.events]
        check(
            "seq strictly increasing",
            all(b > a for a, b in zip(seqs, seqs[1:])),
            str(seqs[:8]),
        )
        check("seq starts at 1", seqs[0] == 1, str(seqs[0]))
        # each action's before_seq points to an earlier observation
        for a in h.events("action"):
            if a.get("before_seq") is not None:
                check(f"action {a['seq']} before_seq < seq", a["before_seq"] < a["seq"])
    finally:
        h.close()


def test_keydown_meaningful(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.page.focus("#text")
        h.press("Tab")  # focus moves -> meaningful keydown
        keys = [a for a in h.events("action") if a["subtype"] == "keydown"]
        check(
            "keydown(Tab) captured",
            any(a["key"] == "Tab" for a in keys),
            str([a.get("key") for a in keys]),
        )
        h.page.focus("#text")
        h.press("Enter")
        keys = [
            a
            for a in h.events("action")
            if a["subtype"] == "keydown" and a["key"] == "Enter"
        ]
        check("keydown(Enter) captured", len(keys) >= 1)
    finally:
        h.close()


def test_form_submit(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html")
        h.fill(
            "#text", "hello"
        )  # do NOT fill the password (GET form would put it in URL)
        h.click("button[type=submit]")
        # submit action + navigation to app2.html with ?q=hello
        submits = [a for a in h.events("action") if a["subtype"] == "submit"]
        check("submit action emitted", len(submits) >= 1, f"got {len(submits)}")
        check(
            "navigated via form submit", h.page.url.startswith(srv.base + "app2.html")
        )
        check("query carried through", "q=hello" in h.page.url, h.page.url)
    finally:
        h.close()


def test_url_param_sanitization(srv):
    h = Harness(srv.base)
    try:
        h.goto("app.html?password=supersecret&keep=ok")
        nav = h.events("navigation")
        check(
            "password param redacted in url",
            all("supersecret" not in (e.get("to_url") or "") for e in nav),
        )
        check(
            "password param replaced with redacted token",
            any("redacted" in (e.get("to_url") or "") for e in nav),
            str([e.get("to_url") for e in nav]),
        )
        check(
            "non-sensitive param preserved",
            any("keep=ok" in (e.get("to_url") or "") for e in nav),
        )
        # no event anywhere carries the secret
        import json

        from dataset_gen.browser.recorder import _jsonable

        leak = "supersecret" in json.dumps(_jsonable(h.recorder.events))
        check("secret not in any event", not leak)
    finally:
        h.close()


def test_freshness_check(srv):
    h = Harness(srv.base, screenshot=False)
    try:
        h.goto("app.html")
        obs = h.session.observe(h.session.page, screenshot=False)
        check("fresh() True on same page", h.session.fresh(h.session.page, obs))
        # Mutate visible text near the top of the page (within snapshot's text
        # cap) so both the marker and fingerprint actually change.
        h.page.evaluate("() => document.getElementById('count').textContent = '99'")
        h.settle(150)
        check(
            "fresh() False after DOM change", not h.session.fresh(h.session.page, obs)
        )
        check(
            "fingerprint_changed() True after DOM change",
            h.session.fingerprint_changed(h.session.page, obs),
        )
    finally:
        h.close()


# ---- end-to-end: the blocking browser_loop against a self-driving page -----


def test_browser_loop_end_to_end(srv):
    # Exercise the full loop with a real persistent profile so the
    # loop + persistent-context integration is covered, not just the Harness.
    profile = Path(tempfile.mkdtemp(prefix="dg_e2e_")) / "profile"
    try:
        result = browser_loop(
            srv.base + "app_robot.html",
            recorder=InMemoryRecorder(),
            headless=True,
            max_duration_s=20,
            viewport={"width": 1120, "height": 780},
            config=BrowserConfig(profile_dir=profile),
        )
        evs = result.recorder.events
        check("loop status is done", result.status == "done", str(result.status))
        check("loop produced events", len(evs) >= 8, str(len(evs)))
        check("has session_start", any(e["kind"] == "session_start" for e in evs))
        check("has session_end", any(e["kind"] == "session_end" for e in evs))
        check(
            "has click action",
            any(e["kind"] == "action" and e["subtype"] == "click" for e in evs),
        )
        check(
            "has input action",
            any(e["kind"] == "action" and e["subtype"] == "input" for e in evs),
        )
        check(
            "has scroll action",
            any(e["kind"] == "action" and e["subtype"] == "scroll" for e in evs),
        )
        check("has navigation (hash)", any(e["kind"] == "navigation" for e in evs))
        check(
            "has panel useful",
            any(e["kind"] == "panel" and e.get("panel_value") == "useful" for e in evs),
        )
        check(
            "has panel save",
            any(e["kind"] == "panel" and e.get("panel_value") == "save" for e in evs),
        )
        check(
            "password redacted in loop",
            all(
                e.get("value") != "supersecret"
                for e in evs
                if e.get("subtype") == "input"
            ),
        )
    finally:
        shutil.rmtree(profile.parent, ignore_errors=True)


# ---- persistent profile ----------------------------------------------------


def test_persistent_profile_dir_created(srv):
    profile = Path(tempfile.mkdtemp(prefix="dg_pc_")) / "profile"
    assert not profile.exists()
    try:
        h = Harness(srv.base, profile=profile)
        try:
            h.goto("app.html")
            check("profile dir created on first launch", profile.exists())
            children = [p.name for p in profile.iterdir()]
            check("profile has chromium data", len(children) > 0, str(children))
        finally:
            h.close()
    finally:
        shutil.rmtree(profile.parent, ignore_errors=True)


def test_persistent_state_survives_restart(srv):
    # Same fixture server (same origin) across two Harness instances sharing
    # one profile dir -> cookies and localStorage must survive the restart.
    profile = Path(tempfile.mkdtemp(prefix="dg_ps_")) / "profile"
    try:
        h1 = Harness(srv.base, profile=profile)
        try:
            h1.goto("app.html")
            # max-age makes the cookie a *persistent* cookie (written to the
            # profile's on-disk cookie store); session cookies are in-memory
            # only and do not survive restart by browser design.
            h1.page.evaluate(
                "() => { localStorage.setItem('dg_test_k', 'dg_test_v'); "
                "document.cookie = 'dg_cookie=dg_value; path=/; max-age=3600'; }"
            )
            h1.settle(200)
        finally:
            h1.close()

        h2 = Harness(srv.base, profile=profile)
        try:
            h2.goto("app.html")
            ls = h2.page.evaluate("() => localStorage.getItem('dg_test_k')")
            ck = h2.page.evaluate("() => document.cookie")
            check("localStorage survived restart", ls == "dg_test_v", str(ls))
            check(
                "cookie survived restart", "dg_cookie=dg_value" in (ck or ""), str(ck)
            )
            # instrumentation still works on the reused profile
            mounted = h2.page.evaluate(
                "() => !!document.querySelector('#browser-panel-host')"
            )
            check("panel re-injected on reused profile", mounted)
        finally:
            h2.close()
    finally:
        shutil.rmtree(profile.parent, ignore_errors=True)


def test_reset_profile_wipes_state(srv):
    profile = Path(tempfile.mkdtemp(prefix="dg_rs_")) / "profile"
    try:
        h1 = Harness(srv.base, profile=profile)
        try:
            h1.goto("app.html")
            h1.page.evaluate("() => localStorage.setItem('dg_wipe', 'before')")
            h1.settle(200)
        finally:
            h1.close()

        h2 = Harness(srv.base, profile=profile, reset=True)
        try:
            h2.goto("app.html")
            ls = h2.page.evaluate("() => localStorage.getItem('dg_wipe')")
            check("reset wiped localStorage", ls is None, str(ls))
        finally:
            h2.close()
    finally:
        shutil.rmtree(profile.parent, ignore_errors=True)


def test_reset_refuses_unsafe_paths():
    from dataset_gen.browser.config import reset_profile_dir

    for unsafe in (Path.home(), Path.cwd(), Path("/")):
        raised = False
        try:
            reset_profile_dir(unsafe)
        except ValueError:
            raised = True
        check(f"reset refused unsafe path {unsafe}", raised, str(unsafe))


# ---- runner ----------------------------------------------------------------


def main():
    srv = _Server().start()
    print(f" serving fixtures at {srv.base}")
    tests = [
        test_open_initial_url_and_inject_panel,
        test_click_button,
        test_click_link_navigation,
        test_enter_text,
        test_password_redacted,
        test_scroll,
        test_back_forward,
        test_panel_annotations_and_decisions,
        test_panel_skip_done_blocked,
        test_panel_clicks_not_recorded_as_web,
        test_new_tab_and_closure,
        test_event_ordering_and_seq,
        test_keydown_meaningful,
        test_form_submit,
        test_url_param_sanitization,
        test_freshness_check,
        test_browser_loop_end_to_end,
        test_navigation_failure,
        test_close_cleanup,
        test_persistent_profile_dir_created,
        test_persistent_state_survives_restart,
        test_reset_profile_wipes_state,
        test_reset_refuses_unsafe_paths,
    ]
    try:
        for t in tests:
            print(f"\n[{t.__name__}]")
            if t in (test_navigation_failure, test_reset_refuses_unsafe_paths):
                t()
            else:
                t(srv)
    finally:
        srv.stop()
    print(f"\n==== {PASS} passed, {FAIL} failed ====")
    return 1 if FAIL else 0


if __name__ == "__main__":
    import sys

    sys.exit(main())
