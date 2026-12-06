# First session

These examples show three ways to record a session with version 0.1.1: the local demo, a human-guided session on a live site, and the full collection pipeline.

## 1. The self-driving demo (fastest start)

The repository ships a demo that records a complete session with no human and
no external service in the collection path. A local fixture page,
`app_robot.html`, plays the role of the human: it clicks, types, scrolls,
navigates by hash, marks the page "Useful", saves a checkpoint, and presses
"Done" in the annotation panel, ending the session.

From the repository root:

```bash
PYTHONPATH=src python src/test/collect_demo.py
```

!!! note "The import itself needs Codex"
    The session talks only to a local fixture server, but *importing the
    package* still performs the Codex model lookup, a signed-in Codex is
    required even for this demo (see
    [Requirements](requirements.md#authentication-and-credentials)).

Console output (abbreviated):

```text
[demo] serving fixture site at http://127.0.0.1:51523/
[demo] collecting self-driving sample -> src/DataSet Generation/sample_session
[demo] done: status=done reason=human marked task done
[demo] events=18 duration_ms=3075
[demo] trace: src/DataSet Generation/sample_session/events.jsonl
[demo] screenshots: 4 file(s)
```

What you get under `src/DataSet Generation/sample_session/`:

```text
events.jsonl     18 events: session_start, navigation, observation, action,
                 panel, session_end, in seq order
000003.jpg       screenshot captured with the observation at seq 3
000005.jpg       ... with the observation at seq 5
000007.jpg
000015.jpg
```

A self-driving run like this one produces a trace that looks like:

```text
seq= 1  session_start   url=.../app_robot.html
seq= 2  navigation      subtype=load     → initial document
seq= 3  observation     (initial DOM snapshot + screenshot)
seq= 4  action          subtype=click    target=#btn "Increment"
seq= 5  observation     (after the click; after_of=4)
seq= 6  action          subtype=input    value="dataset gen"
seq= 7  observation
seq= 8  action          subtype=input    value="[redacted]"  (password field)
seq= 9  action          subtype=scroll   y=600
seq=10  action          subtype=click    (hash link)
seq=11  navigation      subtype=history → #section-2
seq=12  panel           panel=panel      url_changed
seq=13  action          subtype=scroll
seq=14  panel           annotation=useful
seq=15  observation
seq=16  panel           decision=save
seq=17  panel           navigation=done
seq=18  session_end     status=done reason="human marked task done"
```

## 2. A real human-guided session

Record yourself browsing a live site. Run the demo with a URL and a visible
browser:

```bash
PYTHONPATH=src python src/test/collect_demo.py \
    --url https://example.com --out ./my_session --headless false
```

Then, inside the Chromium window that opens:

1. Browse the page: click, type, scroll, follow links. Everything is
   captured.
2. Use the floating panel in the bottom-right corner to record judgments:
   **Page relevance** (`useful` / `not_useful` / `uncertain`),
   **Decision** (`continue` / `skip` / `save`), and **Task status**
   (`done` / `blocked`).
3. End the session with **Done** (task completed), **Blocked** (cannot
   proceed), or **Skip** (decision group), or simply close the browser.

The session ends with a `session_end` event carrying one of the statuses
described in [Sessions](../data/sessions.md#how-a-session-ends).

!!! tip "First-run profile behavior"
    The demo uses the persistent profile at `data/browser-profile/` unless you
    pass `--no-persistent`. To start from a clean profile, pass
    `--reset-profile`.

## 3. The same thing through the Python API

The browser loop is directly usable without the demo wrapper:

```python
from DataSet Generation.browser import browser_loop, JsonlRecorder

with JsonlRecorder("./my_session") as rec:
    result = browser_loop(
        "https://example.com",
        recorder=rec,
        headless=False,          # visible window, you are the driver
        max_duration_s=None,    # no timeout; you decide when to stop
    )

print(result.status, result.reason, result.event_count, result.duration_ms)
```

## 4. The full pipeline

`DataSet` generates topics and queries, discovers URLs, and then opens one
browser session per collected URL:

```python
from DataSet Generation import DataSet

with DataSet(
    session_dir="./session", topic_limit=2, query_limit=2, web_search=True
) as dataset:
    dataset.run()
```

Each iteration prints the `LoopResult` summary line:

```text
Status: done Reason: human marked task done Count: 18 Duration: 3075 Recorder: <...JsonlRecorder object...>
```

!!! warning "One trace per recorder in the default flow"
    In 0.1.1, `DataSet.run()` opens a fresh `JsonlRecorder` for every URL but
    always against the same `session_dir`, and the recorder truncates
    `events.jsonl` when it opens. Only the **last** URL's events survive in
    that file (screenshots of earlier sessions are also overwritten, because
    sequence numbers restart at 1). To keep every session, point each URL at
    its own directory, see
    [Limitations](../development/limitations.md).

## Reading what you recorded

- [Event schema](../data/event-schema.md), every field of every event kind.
- [Observations](../data/observations.md), what a DOM snapshot contains.
- [Sessions](../data/sessions.md), how to reconstruct a full session from
  `events.jsonl`.
