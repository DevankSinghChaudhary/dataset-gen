# Browser session

`DataSet Generation.browser.session`, the module that owns the browser itself:
launch, context, pages and tabs, navigation, CDP-based observation, and
staleness handling. The public class is `BrowserSession`; everything it
exposes is re-exported from `DataSet Generation.browser`.

## Module surface

```python
from DataSet Generation.browser import BrowserSession, StalePage, fingerprint
```

| Name | Kind | Purpose |
| --- | --- | --- |
| `BrowserSession` | class | One Chromium browser/context, instrumented end to end |
| `StalePage` | exception (`RuntimeError`) | The page navigated or its document changed during an operation |
| `fingerprint(state)` | function | SHA-256 content hash of `{url, text, actions, scroll}` |

## Constructor

```python
BrowserSession(
    playwright,                  # a started Playwright instance (sync API)
    *,
    headless=False,              # visible window for human sessions
    viewport=None,               # dict, e.g. {"width": 1120, "height": 780};
                                 # None -> no_viewport=True (window-sized)
    on_raw=None,                 # callback(record: dict, page: Page)
    launch_args=None,            # None -> ["--disable-blink-features=AutomationControlled"]
    config=None,                 # BrowserConfig; None -> BrowserConfig()
    diagnostics=None,            # Diagnostics instance (or enable via DG_DIAGNOSTICS)
)
```

The constructor sequence matters and is documented in
[Execution lifecycle](../architecture/execution-lifecycle.md#browser-lifecycle);
the two invariants are: the `__dgRecord` binding is exposed before the init
script is added, and both exist before the first page is created. `on_raw` may
be set *after* construction (the loop does exactly that before navigating).

## Public methods

| Method | Behavior |
| --- | --- |
| `goto(url, *, timeout_ms=30000)` | Navigate the primary page (`domcontentloaded`), then wait for readiness. Raises `PlaywrightError` on failure. |
| `wait_ready(page, *, timeout_s=15.0)` | Static method: poll `document.readyState` until `complete` or `interactive`. |
| `observe(page=None, *, screenshot=True)` | Full DOM observation: run `snapshot.js` via CDP `Runtime.evaluate`, compute `fingerprint`, optionally capture a JPEG (`Page.captureScreenshot`, quality 72). Retries `StalePage` up to 10 times (20 ms apart); raises `StalePage("Page did not settle")` otherwise. Returns the snapshot dict with `fingerprint` and, if requested, `screenshot` bytes. |
| `fresh(page, observation)` | Cheap freshness check: re-run the snapshot, compare its `marker`. Runs a full snapshot read, so use sparingly. |
| `fingerprint_changed(page, observation)` | `True` if the current fingerprint differs from the observation's. |
| `close()` | Detach CDP sessions; close the context (and `Browser` on the ephemeral path). Idempotent. |

Properties:

- `pages`, `list(self.context.pages)`; live page objects, popups included.
- `is_connected`, for persistent contexts, whether any live pages remain;
  for ephemeral contexts, additionally requires `browser.is_connected()`.
  `False` after `close()`.

## Observation output

`observe()` returns the snapshot produced by `snapshot.js` (see
[Observations](../data/observations.md) for the payload), to which the
session adds:

| Key | Type | Meaning |
| --- | --- | --- |
| `fingerprint` | `str` | SHA-256 of the canonical JSON of `{url, text, actions, scroll}` |
| `screenshot` | `bytes` | JPEG bytes (quality 72), only when `screenshot=True` |

`fingerprint` is the *content* identity: two observations with the same
fingerprint saw the same URL, visible text, action list, and scroll state , 
regardless of transient rendering noise.

## Tab identity and popups

Pages are labeled lazily and stably: the first page becomes `tab-1`, each new
page (popup or `new_page()`) gets the next id. `_on_new_page` registers a
close handler for every page, so a human closing a popup surfaces as a
synthetic `tab_closed` raw event to `on_raw` (see
[Collector](collector.md#termination-semantics)).

## Staleness model

`BrowserSession.evaluate(page, expression)` runs the expression via the
page's CDP session with `returnByValue=True`. If the response carries
`exceptionDetails`, the module assumes the document changed mid-evaluation
and raises `StalePage` rather than returning garbage. The same applies to a
snapshot that returns `None` (no `<body>` yet).

```mermaid
flowchart LR
    E["evaluate(snapshot.js)"] -->|"exceptionDetails or null"| ST["StalePage"]
    ST -->|"attempt &lt; 10"| W["sleep 20 ms"] --> E
    ST -->|"attempt = 10"| RAISE["raise StalePage"]
    E -->|"value"| OK["snapshot dict"]
    OK --> F["+ fingerprint"]
    F --> S["+ JPEG bytes (optional)"]
```

## Dependencies and edge cases

- Depends on Playwright's sync API; one CDP session is created lazily per
  page and detached on `close()` or page closure.
- The persistent profile directory is created if missing (`mkdir(parents=True)`).
  Chromium locks the profile while running, so two concurrent sessions cannot
  share one `profile_dir`.
- `is_connected` swallows all exceptions and returns `False`, a browser
  process that died mid-run ends the loop as `browser_closed`, never as an
  exception.
- The module docstring is explicit that the persistent profile is *session
  continuity*, not anti-detection: a single dedicated profile, no proxies, no
  verification solving.
