# Collection pipeline

The complete workflow, from an empty slate to recorded sessions, as
orchestrated by `DataSet.run()`. The steps below follow the execution order in `DataSet.run()`.

## Pipeline overview

```mermaid
flowchart TB
    A["DataSet.__enter__<br/>AuthCodex.authenticate()"] --> B["Generator(web_search)<br/>context"]
    B -->|"generate(action='topic')<br/>topic_limit ×"| T["topics"]
    T -->|"generate(action='query')<br/>query_limit × per topic"| Q["queries per topic"]
    Q -->|"search_urls(query)<br/>TinyFish, per query"| U["URL list on the topic dict"]
    U -->|"for each url"| S["JsonlRecorder(session_dir)<br/>+ browser_loop(url)"]
    S --> R["LoopResult printed<br/>next URL"]
```

## The orchestrator, concretely

```python
from DataSet Generation import DataSet

with DataSet(
    session_dir="./session",
    topic_limit=10,
    query_limit=10,
    web_search=True,
) as dataset:
    dataset.run()
```

`DataSet` holds only the four constructor options; the context manager's sole
job is authentication (enter) and a status line (exit). The work happens in
`run()`:

1. **Topics.** `Generator.generate(action="topic", limit=topic_limit)`
   returns up to `topic_limit` topics; each generation merges its topics
   into the persistent negative list.
2. **Queries.** `Generator.generate(action="query",
   generated_topics=topics, limit=query_limit)` runs one Codex thread per
   topic and returns `[{"topic": ..., "queries": [...]}, ...]`.
3. **URL discovery.** For every topic, for every query,
   `search_urls(query)` calls TinyFish and attaches the URLs to the topic
   dict.
4. **Sessions.** For every topic's URL list, for every URL: open a
   `JsonlRecorder` on `session_dir`, run `browser_loop(url, recorder=rec)`
  , a visible Chromium opens and the human works, then print the
   `LoopResult` and move to the next URL.

## What the console shows

```text
Already Authenticated
Topic Generated: 4.12s
Queries Generated: 6.31s | 1/2
Parent Query Searching: <topic> | 1/2
Recieved: 2
Child Query Searching: <query text> | 1/2
Status: done Reason: human marked task done Count: 18 Duration: 3075 Recorder: <DataSet Generation.browser.recorder.JsonlRecorder object at 0x...>
```

(Typos like "Recieved" are the program's own output.)

## Operator's checklist per session

Inside each browser window:

1. Judge the page quickly: **Useful / Not useful / Uncertain** (annotation
   group).
2. Work the task: navigate, search within the site, read, everything is
   captured (see [Actions](../data/actions.md)).
3. Use the decision group to **Continue** (no-op marker), **Save**
   (checkpoint), or **Skip** (abandon this URL).
4. End with **Done** or **Blocked** (task status group), or close the
   browser (session ends as `browser_closed`).

## Practical knobs

| Knob | Effect |
| --- | --- |
| `topic_limit`, `query_limit` | Pipeline breadth; generation cost scales with these |
| `web_search=True` | Codex threads may use live web search while generating |
| `session_dir` | Where traces land; give each URL run its own directory to avoid truncation (below) |
| `BrowserConfig` | Not exposed through `DataSet` in 0.1.1, `DataSet.run()` calls `browser_loop` without `config`, so the default persistent profile (`data/browser-profile/`) applies; use `browser_loop` directly for per-session profile control |

## Known pipeline quirks (as shipped)

These are properties of the 0.1.1 orchestration, not of the components:

- **Last query wins.** Each query's `search_urls` result *overwrites* the
  topic dict's `"urls"` key, so only the final query's URLs are visited per
  topic.
- **One trace survives.** `JsonlRecorder` opens `events.jsonl` in write mode
  per URL against the same `session_dir`, so each URL's trace replaces the
  previous one; screenshots additionally collide because `seq` restarts.
- **No pause between sessions.** The next URL's window opens right after the
  previous session ends.

Each quirk is itemized with its code location in
[Limitations](../development/limitations.md); the underlying components
(`browser_loop`, recorders) behave correctly when driven directly.

## Skipping parts of the pipeline

- Have URLs already? Use `browser_loop` in a loop of your own (see
  [First session](../getting-started/first-session.md#3-the-same-thing-through-the-python-api)).
- Only want generation? Use `Generator` directly; its two actions are
  independently callable.
- Want browser-only, no Codex/TinyFish? Not possible in 0.1.1 without the
  package import succeeding, the import itself performs the Codex model
  lookup; see [Requirements](../getting-started/requirements.md#authentication-and-credentials).
