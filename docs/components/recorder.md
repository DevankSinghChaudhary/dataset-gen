# Recorder

`DataSet Generation.browser.recorder`, persistence for collected events. The
browser loop is intentionally independent of storage: anything with a
`record(event: dict) -> None` callable can be used as the `on_event` sink.
The module ships three implementations plus a `Recorder` type alias.

## Module surface

```python
from DataSet Generation.browser import (
    Recorder,          # Callable[[dict], None], duck typing is fully supported
    InMemoryRecorder,
    PrintingRecorder,
    JsonlRecorder,
)
```

## InMemoryRecorder

Collects every event in a list. Useful for tests, inspection, and ad-hoc
analysis.

| Member | Behavior |
| --- | --- |
| `events: list[dict]` | All events, in emission order |
| `record(event)` | Append |
| `by_kind(kind)` | Filter the list by `event["kind"]` |
| `__call__(event)` | Delegates to `record`, the object is itself a valid sink |

## PrintingRecorder

Writes one JSON line per event to a stream (default `sys.stdout`), with
screenshot bytes reduced to a `"<N bytes>"` marker. Useful for piping a live
session through `jq`:

```python
from DataSet Generation.browser import PrintingRecorder, browser_loop

result = browser_loop("https://example.com", recorder=PrintingRecorder())
```

## JsonlRecorder

The default persistence for real collection. Persists events to
`<directory>/events.jsonl` and screenshots to `<directory>/<seq:06d>.jpg`,
referencing them from the JSON via `screenshot_file`.

```python
from DataSet Generation.browser import JsonlRecorder

with JsonlRecorder("./session") as rec:      # context manager closes the file
    result = browser_loop("https://example.com", recorder=rec)
```

Behavior details that matter when you use it:

- **The trace file is truncated when the recorder opens.** `events.jsonl` is
  opened with mode `"w"`, so a run maps to exactly one file. Opening a second
  `JsonlRecorder` on the same directory *replaces* the previous trace (the
  screenshots are separate files; see below).
- **Screenshots are keyed by `seq`.** The filename is the event's `seq`
  zero-padded to six digits (`000003.jpg`); if `seq` is missing, a
  millisecond timestamp fallback (`event_<ms>.jpg`) is used. Because `seq`
  restarts at 1 in every session, two sessions writing into one directory
  overwrite each other's screenshots.
- **The `screenshot` key is popped** from the event before serialization and
  replaced by `screenshot_file`.
- Lines are flushed per event (`flush()` after every write), so a killed
  process loses at most the in-flight event.

The resulting directory for a real 18-event self-driving session:

```text
session/
├── events.jsonl     18 JSON lines, seq 1..18
├── 000003.jpg       observation @ seq 3
├── 000005.jpg
├── 000007.jpg
└── 000015.jpg
```

## JSON safety: `_jsonable`

All recorders serialize through `_jsonable`, which:

- converts `bytes`/`bytearray` to the `"<N bytes>"` marker,
- drops `None`-valued keys recursively (both in dicts and lists),
- passes everything else through unchanged.

This is also why a raw event handed to `json.dumps` directly raises
(`screenshot` is bytes until a recorder splits it out), route ad-hoc
serialization through `_jsonable`, as the test suite does.

## Writing a custom recorder

A recorder is any callable taking one event dict; the ABC-like classes exist
for convenience, not enforcement:

```python
def my_recorder(event: dict) -> None:
    ...  # push to a queue, a database, an HTTP endpoint, ...

result = browser_loop("https://example.com", recorder=my_recorder)
```

`browser_loop` also accepts `on_event=` for the same purpose, and both can be
combined, the loop fans out to every sink and never lets one sink's
exception break another.

## Choosing a sink

| Need | Use |
| --- | --- |
| Structured dataset on disk with screenshots | `JsonlRecorder` |
| Live console inspection / piping | `PrintingRecorder` |
| Tests, asserts, in-process analysis | `InMemoryRecorder` |
| Custom pipeline (DB, queue, streaming) | any callable / `on_event` |
