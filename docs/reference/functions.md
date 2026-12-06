# Functions

Public functions and methods, exact signatures and behavior, transcribed
from the 0.1.1 source. Constructors are on [Classes](classes.md).

## `DataSet Generation.browser.browser_loop`

```python
def browser_loop(
    url: str,
    *,
    on_event: Callable[[dict], None] | None = None,
    recorder: Recorder | None = None,
    headless: bool = False,
    viewport: dict | None = None,
    screenshot: bool = True,
    session_id: str | None = None,
    max_duration_s: float | None = None,
    poll_ms: int = 120,
    config: BrowserConfig | None = None,
) -> LoopResult: ...
```

Runs one human-controlled collection session over `url`. Blocking. Emits
`session_start` before navigation and exactly one terminal `session_end`.
On a start-URL failure, ends with `navigation_failed` and returns early.
Returns `LoopResult(session_id, status, reason, event_count, duration_ms,
recorder)` where `recorder` is the auto-created `InMemoryRecorder` when
neither sink was supplied.

## `DataSet Generation.browser.fingerprint`

```python
def fingerprint(state: Dict[str, Any]) -> str:
```

SHA-256 hexdigest of the canonical JSON of `{url, text, actions, scroll}` , 
Jev's content hash, reused verbatim. Raises `KeyError` if a key is absent.

## `DataSet Generation.browser.reset_profile_dir`

```python
def reset_profile_dir(profile: Union[str, Path]) -> None:
```

Wipes `profile` recursively. Raises `ValueError` for unsafe paths: the
filesystem root, the user's home, the current working directory, or a path
with an empty final component. Does nothing if the path does not exist.

## `DataSet Generation.browser.instrumentation` members

```python
def panel_js() -> str: ...            # cached panel.js source
def style_css() -> str: ...           # cached style.css source
def snapshot_js() -> str: ...         # cached snapshot.js source
def instrumentation_js() -> str: ...  # cached instrumentation.js source
def build_init_script() -> str: ...    # panel.js + bootstrap(with css) + instrumentation.js
def parse_raw(payload: str) -> Dict[str, Any]: ...  # json.loads
```

Assets load via `importlib.resources.files("DataSet Generation.browser.assets")`
and are cached module-globally after the first read.

## `DataSet Generation.browser.diagnostics` members

```python
def sanitize_url(url: Optional[str]) -> Optional[str]: ...
def sink_from_env() -> Optional[Callable[[str], None]]: ...
```

- `sanitize_url`, redacts query parameters whose names match the shared
  sensitive heuristic (`password`, `token`, `secret`, `api_key`, `auth`, ...).
  Falls back to the original URL on any parsing error.
- `sink_from_env`, reads `DG_DIAGNOSTICS`: unset/empty → `None`; `1` or
  `stderr` → stderr sink; `stdout` → stdout sink; any other value → an
  appending file sink (file opened eagerly). The returned sink writes one
  line and flushes per call.

## `DataSet Generation.urls.search_urls`

```python
def search_urls(query: str) -> list[str]:
```

TinyFish `search.query(query=query, domain_type="research_paper")`, mapped
to `[r.url for r in response.results if r.url and r.url.strip()]`,
deduplicated order-preserving. Raises `KeyError` when `TINYFISH_API` is
unset. Side effect at module import: `load_dotenv()`.

## `DataSet Generation.instructs` members

```python
def topic_instruct(topic_state: list | None, limit: int) -> tuple[str, str, str]:
def query_instruct(limit: int, topic: str) -> tuple[str, str, str]:
```

Both return `(BASE_INSTRUCT, DEV_INSTRUCT, QUERY)`. Pure functions; the
negative list and topic are interpolated verbatim (their source is
`Generator` state).

## `BrowserSession` methods

```python
def goto(self, url: str, *, timeout_ms: int = 30000) -> None
@staticmethod
def wait_ready(page: Page, *, timeout_s: float = 15.0) -> None
def evaluate(self, page: Page, expression: str)                  # raises StalePage
def observe(self, page=None, *, screenshot: bool = True) -> Dict[str, Any]
def fresh(self, page: Optional[Page], observation: Dict[str, Any]) -> bool
def fingerprint_changed(self, page: Optional[Page], observation: Dict[str, Any]) -> bool
def close(self) -> None
```

`observe()` retries `StalePage` up to 10 times (20 ms apart), then raises
`StalePage("Page did not settle")`.

## `Collector` methods

```python
def enqueue_raw(self, record: dict[str, Any], page: Any) -> None   # non-blocking intake
def process(self) -> None                                           # drain the queue
def capture_due_observations(self) -> None                          # settle-due afters
def ensure_initial_observation(self, page: Any) -> None             # one-shot fallback
def emit_session_start(self, url: str) -> None
def emit_session_end(self, status: str, reason: str) -> None         # idempotent
```

## `JsonlRecorder` / `InMemoryRecorder` / `PrintingRecorder` methods

```python
def record(self, event: dict[str, Any]) -> None   # all three
def by_kind(self, kind: str) -> list[dict]        # InMemoryRecorder only
def close(self) -> None                           # JsonlRecorder only
```

All three are also callable objects (`__call__`), so a recorder instance can
be passed directly as `on_event`.

## `AuthCodex` methods

```python
def authenticate(self) -> None
def logout(self) -> None
def models(self) -> dict[str, str]
```

## `Generator` methods

```python
def generate(
    self,
    action: Literal["topic", "query"],
    _query: str | None = None,
    limit: int = 10,
    generated_topics: list | None = None,
) ...
```

## Exceptions reference

| Exception | Raised by | When |
| --- | --- | --- |
| `DataSet Generation.browser.StalePage` (`RuntimeError`) | `BrowserSession.evaluate`, `observe` | Document changed mid-operation; retries exhausted |
| `DataSet Generation.model.NoTopicError` (`TypeError`) | `Generator.generate` | `"query"` action without topics (and any unknown action) |
| `ValueError` | `reset_profile_dir` | Unsafe wipe target |
| `playwright.sync_api.Error` | `BrowserSession.goto` and loop internals | Playwright-level failures (timeout, refused connection) |
| `KeyError` | `search_urls` | Missing `TINYFISH_API` |
| `IndexError` | module import of `DataSet Generation.model` | Empty Codex model list while selecting the default |
