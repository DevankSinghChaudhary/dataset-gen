# Collector

`DataSet Generation.browser.collector`, the correlation engine of the collection
subsystem. It turns raw bridge events into ordered, self-describing records
and decides **when** to capture a full DOM observation.

## Module surface

```python
from DataSet Generation.browser import Collector, Event
```

| Name | Kind | Purpose |
| --- | --- | --- |
| `Collector` | class | Queue intake, event correlation, observation scheduling, termination |
| `Event` | dataclass | The structured record every sink receives (dict-serialized) |

## Collector

```python
Collector(
    session_id,      # str; stamps every event
    session,         # BrowserSession; used for observe()
    on_event,        # Callable[[dict], None]; the sink
    *,               # keyword-only:
    screenshot=True, # pass through to session.observe()
)
```

### Intake and processing

- `enqueue_raw(record, page)`, called from the Playwright binding thread;
  appends to a `deque`. Deliberately non-blocking so the browser never waits
  on Python.
- `process()`, drains the queue on the loop thread. A malformed event must
  not kill the loop: failures print `[DataSet Generation] dropped event: ...` to
  stderr and are skipped. Processing stops early if a terminal event is
  handled.

### Routing table

| Incoming raw event | Emitted record(s) |
| --- | --- |
| `source=web, kind=page_ready` | `navigation` (`subtype="load"`, with `from_url`/`to_url` when the URL changed) **plus** an `observation` (the document's first; also serves as the pending *after* if one is due) |
| `source=web, kind=navigation` | `navigation` (`subtype` = `nav_kind`: `spa_push` / `spa_replace` / `history` / `hashchange`) and schedule an after-observation |
| `source=web, kind=click\|input\|scroll\|keydown\|submit` | `action` with `subtype` and, per kind, `target`/`value`/`redacted`, `scroll`, `key`/`code`, form info; schedule an after-observation |
| `source=panel` | `panel` with `panel_type`, `panel_value`, `observation_seq`; may terminate (below) |
| `source=browser, kind=tab_closed` | `tab_closed`; may terminate (below) |

### Scheduling constants

| Constant | Value | Meaning |
| --- | --- | --- |
| `_SETTLE_S` | 0.20 s | Delay after an action/SPA navigation before capturing the *after* observation |
| `_PENDING_TIMEOUT_S` | 2.0 s | Grace period; a pending *after* that keeps failing is dropped |

`capture_due_observations()` runs each loop tick: for each tab whose
after-observation is due, it observes and emits `observation` with
`after_of` = the originating event's `seq`. If the page is closed the pending
slot is dropped; if `StalePage` persists past the grace period it is dropped
(the new document's `page_ready` would otherwise consume it).

### Termination semantics

```python
emit_session_end(status, reason)   # idempotent; first call wins
```

| Trigger | Status | Reason string |
| --- | --- | --- |
| Panel `navigation` = `done` / `blocked` | that value | `human marked task done/blocked` |
| Panel `decision` = `skip` | `skipped` | `human skipped the task` |
| Main tab closed | `browser_closed` | `main tab closed` |
| Last remaining tab closed | `browser_closed` | `all tabs closed` |
| Loop-level disconnect | `browser_closed` | `browser disconnected` |
| `max_duration_s` reached | `timeout` | `max_duration_s reached` |
| Start-URL failure (loop) | `navigation_failed` | the exception text |
| Defensive (loop exited clean) | `stopped` | `loop exited` |

Panel `decision=continue` and `decision=save` are **non-terminal**; `save`
exists so a downstream recorder can flush a checkpoint when it sees the
panel event.

## Event

The `Event` dataclass is the schema of every record any sink receives. Its
`to_dict()`:

- drops fields whose value is `None` (so records stay small and kind-specific),
- sanitizes `url`, `from_url`, `to_url` (sensitive query parameters →
  `[redacted]`),
- keeps everything else verbatim.

Every field, with types, is documented in the
[Event schema](../data/event-schema.md). Two fields never survive to disk:
`screenshot` bytes are split out by the recorders (JSONL stores
`screenshot_file`), and the observation payload is sanitized before it is
attached (see below).

## Sanitization

The collector owns the data-level privacy layer (the browser owns the
capture-level one):

| Guard | Applied to | Effect |
| --- | --- | --- |
| `_SENSITIVE_LABEL` | `fill`-kind actions inside observations | label mentions password/card/token/OTP/SSN… → `value` = `[redacted]` |
| `_DIGIT_RUN` (13–19 digits) | observation `text` | replaced with `[redacted-digits]` |
| `_SENSITIVE_PARAM` | `url`, `from_url`, `to_url`, observation `url` | matching query parameters replaced with `[redacted]` |
| `_INTERNAL_OBS_FIELDS` | observations | `marker`, `page_key`, `guards`, `screenshot` never emitted |

The sensitive-parameter list in the collector is kept identical to the one
in diagnostics, so records and diagnostics agree on redaction.

## Edge cases worth knowing

- **Duplicate initial observation**: `page_ready` for the start document may
  race the loop's explicit initial capture. The loop handles this by letting
  the first `page_ready` observation win and calling
  `ensure_initial_observation` only if no observation exists for the tab.
- **Full-page navigations look like `page_ready`**: a link click to another
  document produces `page_ready`, not an SPA navigation event, the
  collector synthesizes the `navigation` record with `subtype="load"` from
  it, using the tab's `last_url` as `from_url`.
- **Hash/anchor changes** produce real `navigation` events
  (`hashchange`), and the panel resets its selections when it notices the
  URL changed (see [Panel](panel.md)).
- **A single bad raw event** is dropped with a stderr note; the session
  continues.
