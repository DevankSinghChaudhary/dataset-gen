# Modules

Module map of the `DataSet Generation` package (v0.1.1), each with its
responsibility, public surface, and dependencies. Exact signatures for the
individual callable members are on the
[Classes](classes.md) and [Functions](functions.md) pages.

## Package layout

```text
DataSet Generation/
├── __init__.py            exports DataSet
├── api.py                 DataSet orchestration
├── auth/
│   ├── __init__.py        exports AuthCodex
│   └── _codex.py          AuthCodex
├── instructs/
│   ├── __init__.py        re-exports topic_instruct, query_instruct
│   ├── topic.py           topic_instruct
│   └── query.py           query_instruct
├── model/
│   ├── __init__.py        exports Generator
│   └── model.py           Generator, NoTopicError, schemas, state
├── urls.py                search_urls
└── browser/
    ├── __init__.py        public surface of the browser subsystem
    ├── loop.py            browser_loop, LoopResult
    ├── session.py         BrowserSession, StalePage, fingerprint
    ├── collector.py       Collector, Event
    ├── recorder.py        Recorder, InMemoryRecorder, PrintingRecorder, JsonlRecorder
    ├── instrumentation.py asset loading and init-script composition
    ├── config.py          BrowserConfig, reset_profile_dir, DEFAULT_PROFILE_DIR
    ├── diagnostics.py     Diagnostics, sanitize_url, sink_from_env
    ├── collect_demo.py    demo entry (older copy; see note)
    ├── assets/            panel.js, instrumentation.js, snapshot.js, style.css
    ├── fixtures/          app.html, app2.html, app_robot.html
    └── backup/            retained older revisions (not imported)
```

## Import graph

```mermaid
flowchart LR
    INIT["DataSet Generation/__init__"] --> API["api.py"]
    API --> AUTH["auth"]
    API --> MODEL["model"]
    API --> URLS["urls"]
    API --> BROWSER["browser"]
    MODEL --> AUTH
    MODEL --> INSTRUCTS["instructs"]
    BROWSER --> CONFIG["browser.config"]
    BROWSER --> SESSION["browser.session"]
    SESSION --> INSTR["browser.instrumentation"]
    INSTR --> ASSETS["browser.assets"]
    BROWSER --> COLLECTOR["browser.collector"]
    COLLECTOR --> SESSION
    BROWSER --> LOOP["browser.loop"]
    LOOP --> SESSION & COLLECTOR & RECD["browser.recorder"]
    SESSION -.opt-in.-> DIAG["browser.diagnostics"]
```

Consequence to keep in mind: **importing anything in the package, even
`DataSet Generation.browser` alone, executes `api.py`'s imports, which reach
`model.py` and perform an import-time Codex model lookup.** The browser
subsystem's runtime does not need Codex, but its import currently does.

## Module reference

### `DataSet Generation` (package)

Exports exactly one name: `DataSet`. Importing the package triggers the
Codex-dependent import chain above.

### `DataSet Generation.api`

`DataSet`, the four-parameter orchestrator (`session_dir`, `topic_limit`,
`query_limit`, `web_search`) whose `run()` wires `Generator` →
`search_urls` → `JsonlRecorder`/`browser_loop`. See [Classes](classes.md#dataset_gendataset).

### `DataSet Generation.auth` / `DataSet Generation.auth._codex`

`AuthCodex`, Codex authentication (`authenticate`, `logout`) and model
listing (`models`). Internal module `_codex` is re-exported as `AuthCodex`.

### `DataSet Generation.instructs`

`topic_instruct(topic_state, limit)` and `query_instruct(limit, topic)` , 
pure functions returning `(BASE, DEV, QUERY)` instruction strings. No
imports beyond stdlib; the only state they touch is their arguments.

### `DataSet Generation.model`

`Generator`, `NoTopicError`, and (module-level) `topicsSchema`,
`queriesSchema`, `authcodex`, `DEFAULT`, `state_path`. Depends on
`openai_codex`, `pydantic` (transitive), `DataSet Generation.auth`,
`DataSet Generation.instructs`. Stateful: reads/writes the negative-topic file and
prints progress and timing.

### `DataSet Generation.urls`

`search_urls(query)`, TinyFish search. Imports `dotenv` (executes
`load_dotenv()` at import) and `tinyfish`. Raises `KeyError` on a missing
`TINYFISH_API`.

### `DataSet Generation.browser` (package)

The public surface, re-exported from the submodules below:

```python
from DataSet Generation.browser import (
    DEFAULT_PROFILE_DIR, BrowserConfig, BrowserSession, Collector,
    Diagnostics, Event, InMemoryRecorder, JsonlRecorder, LoopResult,
    PrintingRecorder, Recorder, StalePage, browser_loop, fingerprint,
    reset_profile_dir,
)
```

| Submodule | Public members |
| --- | --- |
| `browser.loop` | `browser_loop`, `LoopResult` |
| `browser.session` | `BrowserSession`, `StalePage`, `fingerprint` |
| `browser.collector` | `Collector`, `Event` |
| `browser.recorder` | `Recorder`, `InMemoryRecorder`, `PrintingRecorder`, `JsonlRecorder` |
| `browser.instrumentation` | `build_init_script`, `parse_raw`, `panel_js`, `style_css`, `snapshot_js`, `instrumentation_js` |
| `browser.config` | `BrowserConfig`, `reset_profile_dir`, `DEFAULT_PROFILE_DIR` |
| `browser.diagnostics` | `Diagnostics`, `sanitize_url`, `sink_from_env` |

Not exported (internal): the collector's `_SETTLE_S` / `_PENDING_TIMEOUT_S`
constants and sanitization helpers; the session's CDP plumbing; the
instrumentation assets' internals. `browser.collect_demo` and
`browser.backup/` are not part of the importable API (see
[Repository layout](../development/repository.md)).
