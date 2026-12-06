# Execution lifecycle

A collection run involves three connected lifecycles: the browser process, the human session, and the Python loop that coordinates them. The sequence below follows a call to `browser_loop(...)`.

## Session lifecycle overview

```mermaid
sequenceDiagram
    participant L as browser_loop (Python)
    participant P as Playwright
    participant S as BrowserSession
    participant B as Chromium context
    participant C as Collector
    L->>P: sync_playwright() start
    L->>S: BrowserSession(config, on_raw=None)
    S->>B: launch_persistent_context(profile) or launch()+new_context()
    S->>B: expose_binding("__dgRecord") + add_init_script
    S->>S: new_page() → tab-1
    L->>S: on_raw = Collector.enqueue_raw
    L->>C: emit_session_start(url)
    L->>S: goto(url) → domcontentloaded + wait_ready
    alt navigation fails
        L->>C: emit_session_end("navigation_failed")
    else ok
        L->>L: pump(poll_ms) → first page_ready arrives
        L->>C: process() → initial observation (exactly once)
        loop until terminated
            L->>C: process() drain raw events
            L->>C: capture_due_observations()
            L->>L: check terminated / is_connected / deadline
            L->>S: page.wait_for_timeout(poll_ms), the pump
        end
        L->>C: final drain
        L->>C: emit_session_end(status, reason)
    end
    L->>S: close(), detach CDP, close context (+browser)
    L->>L: return LoopResult
```

## Browser lifecycle

`BrowserSession.__init__` wires everything in a deliberate order, because
several pieces must exist before the first document loads:

1. Resolve `BrowserConfig`, persistent profile (default) or ephemeral
   context (legacy).
2. Optionally reset the profile directory (`reset_profile_dir` refuses
   unsafe paths such as `/`, `~`, and the current directory).
3. Launch: `launch_persistent_context(profile_dir, ...)` for persistent
   mode (no standalone `Browser` handle exists; closing the context closes
   the browser and flushes profile state to disk), otherwise
   `launch()` + `new_context()`.
4. `context.expose_binding("__dgRecord", ...)`, the bridge must exist
   before the init script runs anywhere.
5. `context.add_init_script(build_init_script())`, panel + bootstrap +
   interaction capture run in every subsequent document, including popups.
6. `context.on("page", ...)`, new tabs get ids and close handlers.
7. `context.new_page()`, the primary page (tab-1).
8. If diagnostics are enabled, attach them last so the initial page already
   exists.

Chromium launches with `--disable-blink-features=AutomationControlled` by
default (no other hardening). If no `viewport` is given, the context is
created with `no_viewport=True`, so the window honors the human's sizing.

Shutdown (`close()`) detaches every CDP session, closes the context, and for
ephemeral contexts also closes the `Browser`. The profile directory is
preserved.

### Navigation and readiness

- `goto(url)` navigates with `wait_until="domcontentloaded"` and a 30-second
  timeout, then waits for `document.readyState` to reach `complete` or
  `interactive` (15&nbsp;s deadline, 20&nbsp;ms poll).
- A `PlaywrightError` here propagates to the loop, which terminates the
  session with `navigation_failed`.

### Staleness

Any page can navigate mid-operation. The observation path handles this with
a bounded retry loop (10 attempts, 20&nbsp;ms apart): `Runtime.evaluate`
reporting `exceptionDetails`, or a snapshot returning `null` (no `<body>`),
raises `StalePage`, and the next attempt runs against the (possibly new)
document. `Collector.capture_due_observations` additionally tolerates a
stale page for up to 2 seconds before dropping the pending after-observation.

## Event lifecycle

```mermaid
stateDiagram-v2
    [*] --> session_start
    session_start --> collecting
    collecting --> collecting: page_ready → observation (+ navigation load)
    collecting --> collecting: action / spa navigation → schedule after-obs
    collecting --> collecting: panel → record (observation_seq)
    collecting --> collecting: tab_closed → record (non-terminal if other tabs live)
    collecting --> done: panel navigation=done
    collecting --> blocked: panel navigation=blocked
    collecting --> skipped: panel decision=skip
    collecting --> browser_closed: main tab closed / all tabs / disconnect
    collecting --> timeout: max_duration_s reached
    done --> session_end
    blocked --> session_end
    skipped --> session_end
    browser_closed --> session_end
    timeout --> session_end
    session_end --> [*]
```

Notes on the terminal transition:

- `Collector.emit_session_end` is idempotent, the first call wins, later
  calls are ignored.
- `navigation` panel events with values `done`/`blocked` and `decision`
  `skip` are the human's three explicit ends. `continue` and `save` keep
  the session running; `save` exists so a downstream recorder can flush a
  checkpoint when it sees the panel event.
- Closing a **popup** tab only emits `tab_closed` and does not end the
  session; closing the primary page, or the last live page, ends it with
  `browser_closed`.

## The pump, precisely

The loop's `while not collector.terminated:` body does four things per
iteration, in order:

1. `collector.process()`, drain everything the binding queued.
2. `collector.capture_due_observations()`, after-observations whose settle
   time passed.
3. Liveness checks, `terminated` (a terminal event may have been processed
   in step 1), `session.is_connected`, and the optional deadline.
4. `_wait(session, poll_ms)`, pump Playwright for `poll_ms` via
   `page.wait_for_timeout(...)` on any live page.

Step 4 is subtle and load-bearing: Playwright delivers browser-to-Python
binding callbacks **only while a Playwright method is executing**. Sleeping
in plain Python would starve the event delivery; the pump guarantees
throughput while still pacing the loop at `poll_ms` (default 120&nbsp;ms).

After the loop, one final drain + due-capture runs so trailing events and
observations are not lost, and, if nothing terminal happened, a defensive
`session_end("stopped", reason="loop exited")` is emitted.
