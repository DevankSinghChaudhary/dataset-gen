# System design

The collection subsystem follows a few deliberate design decisions. This document describes those choices and what falls outside the current scope, based on version 0.1.1.

## The system observes; the human decides

The single most consequential decision is in `loop.py`'s module docstring:

> No model decides anything. The human drives the browser; we only observe
> and record.

Nothing in the collection subsystem executes a page action. `BrowserSession`
has no `act()` equivalent; `snapshot.js` merely *lists* the actions a page
offers. The only code that ever clicks on the human's behalf is the
self-driving **test fixture** (`app_robot.html`), which stands in for the
human in automated runs. The design consequence is that collected labels are
by construction human labels, there is no risk of quietly mixing
model-generated actions into a "human demonstration" dataset.

## Reuse of Jev's observation infrastructure

The browser subsystem reuses, close to verbatim, the observation machinery of
an internal project the code calls *Jev*:

| Reused from Jev | Where | Notes |
| --- | --- | --- |
| `snapshot.js` | `assets/snapshot.js` | DOM observation (text, controls, geometry), reused verbatim |
| Content fingerprint | `session.fingerprint()` | SHA-256 over `{url, text, actions, scroll}` |
| Observe path | `BrowserSession.observe()` | snapshot → hash → `Page.captureScreenshot` (JPEG quality 72) with stale-retry |
| Readiness waiting | `wait_ready()` | poll `document.readyState` until `complete`/`interactive` |
| `__jevFast` node cache | `snapshot.js` + `instrumentation.js` | shared per-document element identity |

What is **not** reused: Jev's `browser_harness` (Playwright provides the CDP
transport), Jev's action execution, and its background-tab + focus-emulation
setup (this project launches a normal visible window).

The shared `__jevFast` cache matters for data quality: interaction events
label their target with a `node` id assigned by that cache, and snapshots
label their action affordances with ids from the **same cache**. A click's
`target.node` therefore matches the `node` of the corresponding element in
the surrounding observations, element identity survives across events.

## One binding, every event

Every browser-side signal reaches Python through exactly one channel:

```text
panel.js            → source=panel
instrumentation.js  → source=web
BrowserSession      → source=browser   (synthetic, e.g. tab_closed)
                    ↓
        window.__dgRecord(JSON string)
                    ↓
        context.expose_binding("__dgRecord", ...)
                    ↓
        Collector.enqueue_raw(record, page)      # never blocks
```

The binding carries the originating `Page`, which yields two features:
per-page stable `tab_id`s, and popup support, a new tab opened by the site
is instrumented identically (the init script runs in every new document of
the context) and its events flow into the same collector.

## Observation strategy: no per-tick snapshots

A naive collector snapshots the page on a timer. This system does not. The
strategy in `collector.py` is event-driven with bounded latency:

- Every **new document** (`page_ready`) produces one observation. If the
  navigation was caused by a pending action, that observation is the action's
  *after* observation, linked via `after_of`.
- Every **human action** or SPA navigation records the transition
  immediately (`before_seq` → last observation) and schedules an *after*
  observation ≈200&nbsp;ms later (`_SETTLE_S`), giving the page a moment to
  react.
- **Panel events** attach the current `observation_seq` and trigger no
  snapshot, a judgment is anchored to the observation the human saw.
- If the page is navigating when the *after* is due, the pending slot is left
  for the new document's `page_ready` to consume, and dropped after a 2&nbsp;s
  grace period (`_PENDING_TIMEOUT_S`) so cross-origin dead-ends cannot wedge
  the loop.

The result is a compact trace: each observation exists *because* something
happened, and every action is bracketed by the state before and after.

## Termination is a human decision, mostly

A session ends through exactly one of these paths (the first wins):

| Status | Triggered by |
| --- | --- |
| `done` / `blocked` | human presses the panel's **Done** / **Blocked** button |
| `skipped` | human presses the panel's **Skip** decision |
| `browser_closed` | main tab closed, all tabs closed, or the browser disconnected |
| `timeout` | the optional `max_duration_s` cap was reached |
| `navigation_failed` | the start URL could not be loaded |
| `stopped` | the loop exited without any of the above (defensive fallback) |

`continue` and `save` are deliberately **non-terminal**: `save` is a
checkpoint that downstream recorders can act on by inspecting the emitted
panel event.

## Privacy is enforced at capture time, not by policy alone

Sanitization is layered so that sensitive data is either never recorded or
removed before any sink sees it:

1. **In the browser**, `instrumentation.js` never records values for
   password/file/hidden inputs or autocomplete hints that look sensitive
   (`current-password`, `cc-number`, `otp`, ...); printable keys pressed
   into such fields are dropped entirely.
2. **In the collector**, sensitive-looking `fill` values are replaced with
   `[redacted]`, 13–19-digit runs in observed text become
   `[redacted-digits]`, and URLs are scrubbed of sensitive query parameters
   (`password`, `token`, `api_key`, `auth`, ...).
3. **In the observation payload**, internal snapshot fields that carry large
   or sensitive context (`marker`, `page_key`, `guards`, raw `screenshot`
   bytes) are stripped before emission.
4. **In diagnostics**, cookie *names* and storage *counts* only, never
   values.

The test suite asserts the strongest property of all: a known secret typed
into a password field appears **nowhere in the serialized event stream**.

## What the design deliberately avoids

- **No anti-detection / stealth layer.** The default Chromium args only
  disable the `AutomationControlled` blink feature. `config.py` states this
  plainly: no proxy rotation, no stealth patches, no automatic verification
  solving; a site challenge is handled by the human.
- **No model in the loop.** Generation (topics/queries) uses Codex before any
  browsing starts; during collection the model has no role.
- **No destructive post-processing.** Recorders store events close to raw so
  later transforms never need re-collection.
- **No coupling of storage to the loop.** Anything with a
  `record(event: dict)` callable can be a sink; three recorders ship.
