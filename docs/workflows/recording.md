# Recording

Everything about getting events out of a session: sinks, screenshots, and
what each recording choice means for the data you end up with.

## Choosing a sink

`browser_loop` accepts both an `on_event` callable and a `recorder`; if both
are given, both are called (fan-out, exceptions swallowed per sink). If
neither is given, an `InMemoryRecorder` is auto-created and returned inside
the `LoopResult`, so nothing is ever silently lost.

| Goal | Choice |
| --- | --- |
| Structured dataset with screenshots | `JsonlRecorder(directory)` |
| Live console observation / piping to `jq` | `PrintingRecorder()` |
| In-process asserts (tests, analysis) | `InMemoryRecorder()` |
| Custom storage (DB, queue, stream) | `on_event=my_callable` or a custom recorder object |

```python
from DataSet Generation.browser import JsonlRecorder, browser_loop

with JsonlRecorder("./session") as rec:
    result = browser_loop("https://example.com", recorder=rec)
```

## Screenshots

- Captured **with observations only** (not with actions), when
  `browser_loop(screenshot=True)` (the default).
- One JPEG per observation, quality 72, viewport-sized, exactly what
  `Page.captureScreenshot` returns via CDP.
- Stored by `JsonlRecorder` as `<seq:06d>.jpg` in the recorder directory;
  the event references it via `screenshot_file` (`000003.jpg` for the
  observation at seq 3).
- Disabling screenshots (`screenshot=False`) removes the per-observation
  JPEG, text and action snapshots are still captured; the observation event
  simply has no `screenshot_file`.
- In the in-memory event dict, `screenshot` holds the raw JPEG bytes until
  a recorder splits it out (see the JSON-safety notes in
  [Recorder](../components/recorder.md#json-safety-_jsonable)).

No video, no full-page capture, no scroll-stitching, a screenshot is the
viewport state at the observation moment, paired with the DOM snapshot in
the same event.

## What the recorded stream guarantees

| Property | Where it comes from |
| --- | --- |
| Order | `seq` is assigned under a single emission path, 1-based, dense unless an event was dropped (which prints to stderr) |
| Pairing | Every `action` carries `before_seq`; the settled outcome observation carries `after_of` pointing back |
| Anchoring | Every `panel` event carries `observation_seq` |
| Identity | Stable `session_id` (caller-suppliable), per-tab `tab_id`, per-document `view_id` |
| Privacy | Browser-level and collector-level redaction, sanitized URLs, digit-run masking |
| Durability | `JsonlRecorder` flushes after every event line |

## Recording multiple sessions safely

The recorder contract has two sharp edges (both properties of
`JsonlRecorder`, and both hit by the default `DataSet` flow):

1. **Truncation on open.** Opening `JsonlRecorder(dir)` truncates
   `dir/events.jsonl`.
2. **`seq`-keyed screenshots.** Every session restarts `seq` at 1, so two
   sessions writing into one directory overwrite each other's
   `000001.jpg`... screenshots and the trace file.

The fix is a directory per session:

```python
from pathlib import Path
from DataSet Generation.browser import JsonlRecorder, browser_loop

for i, url in enumerate(urls):
    out = Path(f"./sessions/{i:03d}-{url.split('//')[-1][:40].replace('/', '_')}")
    with JsonlRecorder(out) as rec:
        result = browser_loop(url, recorder=rec)
```

## Observing events without storing them

For live monitoring (a dashboard, metrics, a vLLM-less streaming consumer),
use `on_event`:

```python
from DataSet Generation.browser import browser_loop

def monitor(event: dict) -> None:
    if event["kind"] == "panel":
        print("human judgment:", event["panel_type"], event["panel_value"])

result = browser_loop("https://example.com", on_event=monitor)
```

`on_event` receives the same dicts a recorder would, **including** the
screenshot bytes on observations, strip or persist them yourself when
building custom sinks.

## Reading a recording back

See [Sessions](../data/sessions.md#reconstructing-a-session) for the
reconstruction walkthrough, including the tab/document/action grouping and
the minimal loader implementation.
