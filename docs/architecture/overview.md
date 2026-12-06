# Architecture overview

DataSet Generation is a pipeline with two halves: a **generation half** that turns an
empty slate into a list of URLs worth visiting, and a **collection half** that
turns each URL into a recorded, human-annotated browser session.

```mermaid
flowchart LR
    subgraph GEN["Generation (Codex SDK + TinyFish)"]
        T["Generator<br/>topics"] --> Q["Generator<br/>queries"]
        Q --> S["search_urls<br/>(TinyFish API)"]
    end
    subgraph COLLECT["Collection (Playwright + human)"]
        B["BrowserSession<br/>(Chromium, CDP)"] --> C["Collector"]
        C --> R["Recorder(s)"]
    end
    DS["DataSet"] --> GEN
    S -->|"list of URLs"| DS
    DS -->|"one URL per session"| COLLECT
    COLLECT -->|"events.jsonl + JPEGs"| OUT["Session store"]
```

The two halves are only connected at the `DataSet` orchestration level. The
browser subsystem (`DataSet Generation.browser`) knows nothing about Codex, TinyFish,
topics, or queries; it accepts a URL, runs until the human ends the task, and
emits ordered event records to whatever sink it was given. This is what makes
the collection half independently testable, the bundled test suite exercises
it against a local fixture site with no credentials at all.

## Layers of the collection half

```mermaid
flowchart TB
    subgraph PY["Python (DataSet Generation.browser)"]
        loop["browser_loop<br/>(loop.py)"]
        sess["BrowserSession<br/>(session.py)"]
        col["Collector<br/>(collector.py)"]
        rec["Recorders<br/>(recorder.py)"]
        diag["Diagnostics<br/>(diagnostics.py, optional)"]
    end
    subgraph PW["Playwright"]
        ctx["BrowserContext<br/>expose_binding + init script"]
        cdp["CDP sessions<br/>per page"]
    end
    subgraph JS["Browser (every document)"]
        panel["panel.js<br/>BrowserPanel"]
        inst["instrumentation.js<br/>interaction capture"]
        snap["snapshot.js<br/>DOM observation"]
    end
    loop --> sess --> ctx
    sess --> cdp --> snap
    ctx --> panel & inst
    panel -->|"source=panel"| BR["__dgRecord binding"]
    inst -->|"source=web"| BR
    BR -->|"raw records"| col --> rec
    col -->|"observe() via CDP"| sess
    loop --> col
    sess -.-> diag
```

Responsibility boundaries:

| Module | Owns |
| --- | --- |
| `loop.py` | The blocking session pump: start, wire, poll, terminate, clean up |
| `session.py` | Browser lifecycle: launch/context, pages/tabs, navigation, CDP observation, staleness |
| `instrumentation.py` | Asset loading and composition of the injected init script |
| `panel.js` | The human-facing annotation UI (Shadow DOM) |
| `instrumentation.js` | Capture-phase listeners for clicks, input, keys, submit, scroll, SPA navigation |
| `snapshot.js` | The DOM observation payload (visible text + actionable controls) |
| `collector.py` | Event correlation: sequencing, before/after pairing, sanitization, termination |
| `recorder.py` | Persistence sinks: memory, stdout, JSONL + JPEG |
| `diagnostics.py` | Opt-in structured browser diagnostics stream |

## The one-way bridge

Everything the browser observes flows to Python through a single Playwright
binding named `__dgRecord`, installed with `context.expose_binding` before any
page exists. Each browser-side event is a small JSON object; each call carries
the originating `Page`, which is how the system supports multiple tabs and
labels every record with a stable `tab_id` (`tab-1`, `tab-2`, ...).

Two rules keep this bridge reliable:

1. **The binding never blocks the browser.** `Collector.enqueue_raw` only
   appends to a deque; all processing happens on the loop's thread.
2. **Callbacks are only delivered while a Playwright method runs.** This is
   why `browser_loop` "pumps" with `page.wait_for_timeout(...)` instead of
   `time.sleep(...)`, the pump is what lets queued browser events actually
   arrive in Python.

## Design lineage

The browser subsystem explicitly reuses infrastructure from the project the
codebase calls *Jev*: `snapshot.js` is reused verbatim as the DOM observation;
`fingerprint()` is Jev's content hash; `observe()` mirrors Jev's
snapshot → hash → screenshot pipeline, including the stale-retry loop. What is
deliberately **not** carried over: model-driven action execution (no `act()`
path, the human acts), background-tab setups, and anti-detection machinery.
See [System design](system-design.md).
