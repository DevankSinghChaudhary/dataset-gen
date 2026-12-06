# Data flow

The diagrams below trace a unit of work through the system, from topic generation to the event stream written to disk.

## Generation flow

```mermaid
flowchart TB
    A["AuthCodex.authenticate()<br/>(interactive ChatGPT login)"] --> G["Generator(web_search=...)"]
    N["negatives.json<br/>(previously used topics)"] --> G
    G -->|"thread.run + topicsSchema"| T["topics: list[str]"]
    T -->|"persisted as negative topics"| N
    T -->|"one thread per topic + queriesSchema"| Q["[{topic, queries: [str]}]"]
    Q -->|"one TinyFish search per query"| U["URLs (deduplicated, per topic)"]
```

Points worth knowing at the data level:

- Topics and queries are JSON-validated with **strict schemas**
  (`ConfigDict(extra="forbid")`), so generator output cannot smuggle extra
  fields into the pipeline.
- Topics accumulate in `negatives.json` under
  `src/DataSet Generation/session/negatives.json`; every subsequent topic run embeds
  the full negative list in the developer instructions to avoid repeats.
- Per topic, `DataSet.run()` stores the URL list under the topic dict's
  `"urls"` key. Because each query's result overwrites the same key, **only
  the last query's URLs survive per topic** in 0.1.1 (see
  [Limitations](../development/limitations.md)).

## Collection flow

```mermaid
flowchart TB
    URL["Start URL"] --> L["browser_loop(url, ...)"]
    L --> S0["emit session_start(url)"]
    S0 --> NAV["session.goto(url)<br/>domcontentloaded, then wait_ready"]
    NAV -->|"PlaywrightError / StalePage"| FAIL["emit session_end(navigation_failed)"]
    NAV -->|ok| INIT["first page_ready arrives →<br/>initial observation (once)"]
    INIT --> PUMP{"loop while not terminated"}
    PUMP -->|"process()"| RAW["drain queued raw events<br/>from __dgRecord"]
    RAW --> HANDLED["structured events<br/>(navigation / action / panel / tab_closed)"]
    PUMP -->|"capture_due_observations()"| AFTER["due after-observations<br/>(≈200 ms settle)"]
    AFTER --> OBS["observe(): snapshot.js via CDP<br/>→ fingerprint → JPEG q72"]
    HANDLED & OBS --> SINKS["sink fan-out:<br/>on_event callbacks + recorder.record"]
    SINKS --> DISK["events.jsonl + NNNNNN.jpg"]
    PUMP -->|"panel done/blocked/skip,<br/>browser closed, timeout"| END["emit session_end(status, reason)"]
```

## The observation/action pairing

The collector maintains per-tab bookkeeping that links events to the state
they refer to. Three reference fields implement the pairing:

| Field | On event | Points to |
| --- | --- |
| `before_seq` | `action`, `navigation` | The `seq` of the last observation on that tab **before** the event |
| `after_of` | `observation` | The `seq` of the action/navigation this observation is the **result** of |
| `observation_seq` | `panel` | The `seq` of the observation the human was looking at when judging |

```mermaid
sequenceDiagram
    participant H as Human
    participant JS as instrumentation.js
    participant B as __dgRecord binding
    participant C as Collector
    participant S as BrowserSession (CDP)
    H->>JS: clicks "#btn"
    JS->>JS: describe(el) → node id (shared __jevFast cache)
    JS->>B: {source:"web", kind:"click", target, modifiers, ts, view_id}
    B->>C: enqueue_raw(record, page)
    Note over C: loop pump delivers the record
    C->>C: emit action: before_seq=last observation
    C->>C: schedule after-observation in 200 ms
    Note over C: ...200 ms later (capture_due_observations)
    C->>S: observe(page) → snapshot.js
    S->>S: fingerprint + Page.captureScreenshot
    S->>C: {url, title, text, actions, scroll, marker}
    C->>C: emit observation: after_of=action.seq<br/>sanitize payload, keep screenshot bytes
```

## Event flow to sinks

`browser_loop` builds a **fan-out sink**: every `on_event` callable and the
`recorder.record` method are called in order for each event; a failure in one
sink never propagates (exceptions are swallowed per sink). If neither is
provided, an `InMemoryRecorder` is created so the `LoopResult` always carries
the events.

`JsonlRecorder` then splits the event for storage: screenshot bytes are
written as `<seq:06d>.jpg` and referenced by the `screenshot_file` field; the
remaining dict is made JSON-safe (`_jsonable`: bytes → `"<N bytes>"` marker,
`None` values dropped) and appended as one JSON line.

## What never flows through

By design, the following never reach any sink:

- password/file/hidden field values (dropped in the browser),
- printable keystrokes in sensitive fields (dropped in the browser),
- sensitive query-parameter values in URLs (redacted in the collector),
- 13–19-digit runs in observed page text (masked as `[redacted-digits]`),
- snapshot internals: `marker`, `page_key`, `guards`, raw screenshot bytes in
  the `observation` payload,
- cookie values and storage values in diagnostics (names and counts only).
