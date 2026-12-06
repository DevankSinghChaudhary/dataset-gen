# Configuration

DataSet Generation has no central configuration file. Its behavior is controlled by constructor arguments and a small set of environment variables. Exact signatures are listed in the [configuration reference](../reference/configuration.md).

## Environment variables

| Variable | Used by | Meaning |
| --- | --- | --- |
| `TINYFISH_API` | `search_urls` (via `dotenv`) | TinyFish search API key. Loaded from `.env` when present. **Required** for URL discovery. |
| `DG_DIAGNOSTICS` | `BrowserSession` | Opt-in structured diagnostics sink. Unset/empty = disabled; `1` or `stderr` = stderr; `stdout` = stdout; any other value = append JSON lines to that file path. |

Everything else is explicit Python configuration at call time.

## The `DataSet` constructor

The top-level entry point controls pipeline sizes:

```python
from DataSet Generation import DataSet

dataset = DataSet(
    session_dir="./session",   # where JsonlRecorder writes events.jsonl + JPEGs
    topic_limit=10,            # number of topics generated per run
    query_limit=10,            # number of queries expanded per topic
    web_search=False,          # enable Codex live web search during generation
)
```

`web_search=True` switches the Codex config override to `web_search="live"`,
which lets the generation threads use live web search. With it disabled, the
constructor prints a five-second warning before continuing.

## Browser profile configuration

The browser subsystem uses a **persistent Chromium profile by default**, stored
at `data/browser-profile/` relative to the working directory. Cookies, local
storage, and site preferences survive across runs and across collector
restarts. This is session continuity, not fingerprint spoofing; no proxy
rotation or stealth patching is performed.

```python
from DataSet Generation.browser import BrowserConfig

BrowserConfig()                          # persistent, data/browser-profile/
BrowserConfig(profile_dir="~/dg-profile")  # custom profile location
BrowserConfig(persistent=False)          # legacy ephemeral context
BrowserConfig(reset_profile=True)        # wipe profile before launch
```

!!! warning "Dedicated profile only"
    The profile directory must not point at your personal everyday browser
    profile. The reset guard refuses to wipe the filesystem root, your home
    directory, or the current working directory, but it cannot know whether an
    arbitrary path is personally important.

## Session-level options

`browser_loop` exposes the knobs that matter for a single collection session:

```python
from DataSet Generation.browser import browser_loop

result = browser_loop(
    "https://example.com",   # start URL; the human navigates from here
    headless=False,          # visible window for humans (default)
    screenshot=True,         # JPEG per observation (default)
    viewport=None,           # None = honor the window size (no_viewport)
    session_id=None,         # None = generate a UUID 4 session id
    max_duration_s=None,     # absolute cap; None = no timeout
    poll_ms=120,             # event pump interval
)
```

Passing `on_event` and/or `recorder` controls persistence; see
[Recording](../workflows/recording.md).

## What lands on disk

| Path | Written by | Contents |
| --- | --- | --- |
| `<session_dir>/events.jsonl` | `JsonlRecorder` | One JSON object per event, in `seq` order |
| `<session_dir>/<seq:06d>.jpg` | `JsonlRecorder` | Screenshot captured with observation `seq` |
| `data/browser-profile/` | Chromium (persistent context) | Browser profile reused across sessions |
| `src/DataSet Generation/session/negatives.json` | `Generator` | Accumulated already-used topics |
| `.env` | You | `TINYFISH_API=...` |

Note that the topic-negatives state file lives **inside the package
directory** (see [Limitations](../development/limitations.md)).

## Choosing a workflow

- **Full pipeline (topics → queries → URLs → sessions):** use `DataSet`.
  Requires Codex authentication and a TinyFish key.
- **Browser sessions only (known URLs):** use `browser_loop` with your own list
  of URLs, exactly like the demo does. Note that *importing the package*
  still performs the Codex model lookup described in
  [Requirements](requirements.md#authentication-and-credentials).
- **Automated check without a human:** the bundled fixture
  `app_robot.html` drives itself and ends the session via the panel, which is
  what the end-to-end test and the unattended demo use.
