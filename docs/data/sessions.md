# Sessions

A session is one `browser_loop(...)` run over one start URL: a visible (or
headless) Chromium, a human (or the test robot), and exactly one event
stream. This section describes what gets written to disk, how a session ends, and how
to reconstruct one from its trace.

## Files on disk

`JsonlRecorder(directory)` produces:

```text
<directory>/
├── events.jsonl      one JSON object per event, seq-ordered
├── 000003.jpg        screenshot for observation @ seq 3
├── 000005.jpg
├── 000007.jpg
└── 000015.jpg
```

Rules that matter when you write tooling against this layout:

- **`events.jsonl` is truncated when the recorder opens.** A directory maps
  to one session; a second run through the same directory replaces the
  trace.
- **JPEG filenames are the observation's `seq`, zero-padded to six**
  digits; the event references the file via `screenshot_file`.
- Screenshot quality is JPEG 72 (fixed), one per observation where
  `screenshot=True`.
- The `LoopResult` returned by `browser_loop` also carries the in-memory
  `recorder` when one was auto-created, so tests can assert without touching
  disk.

!!! warning "Multiple sessions, one directory"
    The default `DataSet` flow opens a new `JsonlRecorder` per URL against
    the *same* `session_dir`, so each new URL's trace **replaces** the
    previous one's `events.jsonl`, and screenshots collide (seq restarts at
    `000001.jpg`). Keep every session in its own directory if you need it.
    See [Limitations](../development/limitations.md).

## How a session ends

The first terminal condition wins; `Collector.emit_session_end` is idempotent.

| `status` | Emitted when | `reason` |
| --- | --- | --- |
| `done` | human pressed the panel's **Done** | `human marked task done` |
| `blocked` | human pressed **Blocked** | `human marked task blocked` |
| `skipped` | human pressed **Skip** (decision group) | `human skipped the task` |
| `browser_closed` | main tab closed | `main tab closed` |
| `browser_closed` | last remaining tab closed | `all tabs closed` |
| `browser_closed` | browser disconnected between polls | `browser disconnected` |
| `timeout` | `max_duration_s` reached | `max_duration_s reached` |
| `navigation_failed` | the start URL could not be loaded | the exception text |
| `stopped` | loop exited without any of the above | `loop exited` |

`LoopResult` mirrors the same information in Python:

```python
@dataclass
class LoopResult:
    session_id: str
    status: str | None
    reason: str | None
    event_count: int
    duration_ms: int
    recorder: Recorder | None = None
```

## Reconstructing a session

A complete reader needs no context beyond the file:

1. **Frame the session.** First line is `session_start` (start URL); the
   last is `session_end` (status/reason). Everything between happened on
   tabs of one browser.
2. **Split by tabs.** Group events by `tab_id` (absent on session
   bookends). Popup tabs have their own page streams; `tab_closed` marks
   their end.
3. **Walk documents.** Each `navigation` subtype `load` (or a `view_id`
   change) starts a new document; the following `observation` (if any) is
   its first state.
4. **Replay interactions.** `action` events are already anchored:
   `before_seq` → the state the human saw; the *next* observation with
   `after_of == action.seq` → the state they caused. If the page never
   settled, that *after* is absent, itself a signal (cross-origin
   navigation, page closed, 2&nbsp;s grace expired).
5. **Read judgments.** For a `panel` event, look up
   `seq == observation_seq` to recover exactly what the human was looking
   at; the screenshot file is one `screenshot_file` reference away.
6. **Verify integrity.** `seq` must be dense 1..N. A gap or a stderr
   `[DataSet Generation] dropped event:` note means an event was malformed, the
   loop survives those by design (see [Collector](../components/collector.md)).

A minimal reconstruction helper:

```python
import json
from pathlib import Path

def load_session(directory: Path) -> dict:
    events = [json.loads(line) for line in (directory / "events.jsonl").read_text().splitlines()]
    events.sort(key=lambda e: e["seq"])                       # be defensive
    assert events[0]["kind"] == "session_start"
    assert events[-1]["kind"] == "session_end"
    observations = {e["seq"]: e for e in events if e["kind"] == "observation"}
    for action in (e for e in events if e["kind"] == "action"):
        before = observations.get(action.get("before_seq"))
        after = next((o for o in observations.values()
                      if o.get("after_of") == action["seq"]), None)
        yield action, before, after
    return {
        "session_id": events[0]["session_id"],
        "start_url": events[0]["url"],
        "status": events[-1]["status"],
        "reason": events[-1]["reason"],
        "events": events,
        "observations": observations,
    }
```

The real 18-event self-driving session used throughout this section
reconstructs as: one tab; one document plus a hash navigation to
`#section-2`; four observations, the initial state (seq 3) plus three
*after* observations (seq 5 for the click at seq 4, seq 7 for the input at
seq 6, seq 15 for the scroll at seq 13); six actions (two clicks, two
inputs, two scrolls); and a terminal `panel navigation=done`. Note that the
actions at seq 8, 9, and 10 are all anchored (`before_seq`) to the
observation at seq 7: actions point back to the *last* observation, and
several interactions can share one anchor when the page state did not change
between them.
