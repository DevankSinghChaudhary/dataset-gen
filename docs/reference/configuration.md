# Configuration reference

The complete configuration surface of DataSet Generation 0.1.1: constructor
arguments, environment variables, launch behavior, and file locations.
DataSet Generation has no config file; everything is code-level.

## Environment variables

| Variable | Read by | Where | Effect |
| --- | --- | --- | --- |
| `TINYFISH_API` | `search_urls` | `urls.py`, at call time via `os.environ` | TinyFish API key. **Required** for URL discovery. `.env` files are loaded because `load_dotenv()` runs when `DataSet Generation.urls` is first imported. |
| `DG_DIAGNOSTICS` | `BrowserSession.__init__` | `session.py`, only when no explicit `diagnostics=` passed | Diagnostics sink selector: unset/empty → off; `1`/`stderr` → stderr; `stdout` → stdout; any other value → path of a JSONL file appended to. |

## `DataSet(...)`

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `session_dir` | `str` | `"./session"` | Directory `JsonlRecorder` writes into (one `events.jsonl` + JPEGs per directory, see truncation caveat) |
| `topic_limit` | `int` | `10` | Hard limit passed into topic generation |
| `query_limit` | `int` | `10` | Hard limit per topic in query expansion |
| `web_search` | `bool` | `False` | Codex threads may use live web search when `True`; otherwise the constructor warns for 5 s at `Generator` creation |

## `BrowserConfig(...)`, `browser/config.py`

| Field | Type | Default | Meaning |
| --- | --- | --- | --- |
| `persistent` | `bool` | `True` | `launch_persistent_context(profile_dir, ...)` vs the legacy `launch()` + `new_context()` path |
| `profile_dir` | `Path` or `str` | `Path("data") / "browser-profile"` | Chromium profile directory; resolved to an absolute path in `__post_init__`; created if missing |
| `reset_profile` | `bool` | `False` | Wipe `profile_dir` before launch (guarded, see below) |

`reset_profile_dir(profile)` refuses to delete `/`, the user's home, the
current working directory, or any path whose final component is empty, and
raises `ValueError` naming the offending path.

Module constant `DEFAULT_PROFILE_DIR = Path("data") / "browser-profile"`.

Launch arguments: the session launches Chromium with
`--disable-blink-features=AutomationControlled` by default; pass
`launch_args=[...]` to `BrowserSession` to replace them. No proxies, no
stealth patches, no verification solving.

## `browser_loop(...)`, `browser/loop.py`

| Parameter | Type | Default | Meaning |
| --- | --- | --- | --- |
| `url` | `str` | required | Start URL; the human navigates from here |
| `on_event` | callable or `None` | `None` | Sink receiving every event dict (fan-out with `recorder`) |
| `recorder` | `Recorder` or `None` | `None` | Recorder whose `.record` becomes a sink; auto-created `InMemoryRecorder` if both absent |
| `headless` | `bool` | `False` | Visible window for human sessions; `True` for tests/demo |
| `viewport` | dict or `None` | `None` | e.g. `{"width": 1120, "height": 780}`; `None` → `no_viewport` (window-sized) |
| `screenshot` | `bool` | `True` | JPEG per observation |
| `session_id` | `str` or `None` | `None` | Own session id; otherwise UUID 4 |
| `max_duration_s` | float or `None` | `None` | Absolute cap → `timeout`; `None` = no cap (recommended for real sessions) |
| `poll_ms` | `int` | `120` | Loop pump interval; also the window in which Playwright delivers binding callbacks |
| `config` | `BrowserConfig` or `None` | `None` | `BrowserConfig()` default (persistent profile) when omitted |

## `BrowserSession(...)`, beyond the config above

| Parameter | Default | Meaning |
| --- | --- | --- |
| `playwright` | required | A started `Playwright` instance (sync API) |
| `on_raw` | `None` | Raw-record callback `(record, page)`; may be assigned after construction (the loop does so before `goto`) |
| `diagnostics` | `None` | Explicit `Diagnostics` instance; otherwise `DG_DIAGNOSTICS` is consulted |

## `Collector(...)` / recorders

- `Collector(session_id, session, on_event, *, screenshot=True)`, one knob.
- `JsonlRecorder(directory)`, no options; behavior fixed (truncate-on-open,
  `<seq:06d>.jpg`, flush-per-event).
- `PrintingRecorder(stream=None)`, defaults to `sys.stdout`.
- `InMemoryRecorder()`, no arguments.

## `Generator(...)` / `AuthCodex`

- `Generator(model=DEFAULT, web_search=False)`; `DEFAULT` is picked at
  module import from `AuthCodex().models()` (first non-hidden entry).
- `AuthCodex` takes no constructor arguments.

## Files DataSet Generation writes

| Path | Writer | Content |
| --- | --- | --- |
| `<session_dir>/events.jsonl` | `JsonlRecorder` | Event stream (truncated per recorder open) |
| `<session_dir>/<seq:06d>.jpg` | `JsonlRecorder` | Observation screenshots |
| `data/browser-profile/` (or custom) | Chromium | Persistent profile: cookies, localStorage, preferences |
| `src/DataSet Generation/session/negatives.json` | `Generator` | `{"alr_topics": [...]}` accumulated used topics |
| `<demo out>/…` | `collect_demo` | Sample session output (default `src/DataSet Generation/sample_session/`) |
| `$DG_DIAGNOSTICS` path (if set) | `Diagnostics` | JSONL diagnostics lines, appended |

## What you cannot configure in 0.1.1

Fixed by implementation and worth knowing:

- JPEG quality is 72; screenshot format is JPEG (no PNG option).
- `domain_type="research_paper"` in the TinyFish search, no parameter.
- Observation capture thresholds: 250-action cap, 6000-char text cap,
  200 ms settle, 2 s pending grace.
- Debounce windows: 350 ms input, 220 ms scroll, 500 ms panel URL poll.
- `DataSet.run()` passes no `BrowserConfig` to `browser_loop`; the default
  persistent profile always applies in that flow.
- `Generator` state file location is fixed inside the package directory.
