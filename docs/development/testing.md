# Testing

The repository ships one real test program: `src/test/test_loop.py`, an
integration suite that drives **actual headless Chromium** against a local
fixture site. There is no pytest configuration, no CI, and no unit suite for
the generation half (it requires live Codex/TinyFish credentials).

## Running the suite

```bash
cd <repository root>
PYTHONPATH=src python src/test/test_loop.py
```

What happens:

- A local HTTP server is started on an ephemeral port serving
  `src/DataSet Generation/browser/fixtures/`.
- Each test launches its own headless Chromium through a `Harness` wrapper
  (a `BrowserSession` + `Collector` + `InMemoryRecorder` wired exactly like
  the production loop).
- Results print as `PASS <name>` / `FAIL <name> <detail>` lines and a final
  summary: `==== N passed, M failed ====`; the process exit code is 0 only
  when nothing failed.

Requirements: `playwright` installed *and* its Chromium present
(`playwright install chromium`), plus, because importing the package
executes the Codex model lookup, a working Codex setup (see
[Requirements](../getting-started/requirements.md#authentication-and-credentials)).

## What the suite covers

23 tests, each named after the behavior it pins:

**Session & instrumentation basics**

- `test_open_initial_url_and_inject_panel`, session_start, initial
  observation, panel mounted, `window.BrowserPanel` defined
- `test_click_button`, one click action; target is `#btn`; `before_seq`
  set; exactly one after-observation linked via `after_of`
- `test_click_link_navigation`, following a link yields an observation of
  the destination
- `test_enter_text`, debounced input records value and target
- `test_password_redacted`, password input becomes `[redacted]` with
  `redacted: true`, and the secret never appears in any observation action
- `test_scroll`, scroll events emitted, ≤ 2 per gesture
- `test_back_forward`, history navigation emits `navigation` events
- `test_keydown_meaningful`, `Tab` / `Enter` captured

**Human judgments and panel isolation**

- `test_panel_annotations_and_decisions`, annotation/decision events
  recorded; `continue` and `save` do not terminate
- `test_panel_skip_done_blocked`, the three terminal selections map to
  `skipped` / `done` / `blocked` and emit `session_end`
- `test_panel_clicks_not_recorded_as_web`, panel clicks produce **no** web
  `click` actions and do not leak into the page's own document-click counter

**Tabs, ordering, failure**

- `test_new_tab_and_closure`, popup gets an observation; its closure is
  non-terminal; closing the main tab ends the session `browser_closed`
- `test_event_ordering_and_seq`, `seq` strictly increasing from 1; every
  `before_seq` points to an earlier observation
- `test_navigation_failure`, refused start URL → status `navigation_failed`,
  one `session_end`
- `test_close_cleanup`, `is_connected` false after close

**Sanitization and freshness**

- `test_url_param_sanitization`, `?password=supersecret&keep=ok` navigations
  record the password parameter as redacted while `keep=ok` survives; the
  secret appears in **no** serialized event
- `test_form_submit`, submit action recorded; GET form navigates with query
  carried
- `test_freshness_check`, `fresh()` / `fingerprint_changed()` behave
  across a DOM mutation

**End-to-end loop**

- `test_browser_loop_end_to_end`, the full blocking `browser_loop` against
  the self-driving `app_robot.html` fixture with a real persistent profile:
  status `done`, ≥ 8 events, presence of every event kind family, redaction
  intact

**Persistent profiles**

- `test_persistent_profile_dir_created`, profile directory materializes
- `test_persistent_state_survives_restart`, localStorage and a persistent
  cookie survive a browser restart through the same profile; panel
  re-injects
- `test_reset_profile_wipes_state`, `reset_profile=True` clears state
- `test_reset_refuses_unsafe_paths`, home, cwd, and `/` raise `ValueError`

## Test design notes

- The **Harness acts as the human** where a real human is impossible in
  automation: it clicks, fills, presses, scrolls via Playwright, and
  presses panel buttons through the panel's own Shadow DOM (`host.shadowRoot.querySelector(...)`).
- The `settle(ms)` helper pumps and drains until pending after-observations
  resolve, the same pump-then-drain contract the production loop uses.
- `app_robot.html` contains a scripted robot performing real DOM actions on
  a schedule and ending through the panel's Done button, it is the stand-in
  human for the end-to-end test and the unattended demo.
- Tests default to hermetic temp persistent profiles (`dg_test_*`
  directories under the system temp) and clean them up; only the persistence
  tests deliberately share a profile across harness instances.

## What is not covered

- No tests for `Generator`, `AuthCodex`, `search_urls`, all need live
  credentials. The only adjacent artifact is the sample payload in
  `src/test/url.py` (see [Repository layout](repository.md#srctesturlpy)).
- `Diagnostics` has no test.
- There is no CI workflow running the suite; it is a manual gate.
