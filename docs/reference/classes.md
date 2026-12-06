# Classes

Every public class with its exact constructor signature, members, and
exceptions, transcribed from the 0.1.1 source.

## `dataset_gen.DataSet`

```python
class DataSet:
    def __init__(
        self,
        session_dir: str = "./session",
        topic_limit: int = 10,
        query_limit: int = 10,
        web_search: bool = False,
    ): ...
    def __enter__(self): ...     # authenticates Codex; returns self
    def __exit__(self, exc_type, exc_value, traceback): ...  # prints status only
    def run(self): ...           # the full pipeline (see Workflows)
```

`__exit__` performs no cleanup, it prints either `DataSet exiting: <error>`
or `DataSet exiting, work completed`.

## `dataset_gen.auth.AuthCodex`

```python
class AuthCodex:
    _authenticate_message_shown: bool = False
    def authenticate(self) -> None: ...
    def logout(self) -> None: ...
    def models(self) -> dict[str, str]: ...
```

- `authenticate()`, opens the ChatGPT login URL via `webbrowser.open` when
  no account is signed in, then blocks on the login wait. Prints
  `Already Authenticated` (once per process).
- `logout()`, no-op when nobody is signed in.
- `models()`, `{display_name: model_id}` for non-hidden models.

## `dataset_gen.model.Generator`

```python
class Generator:
    def __init__(self, model: str = DEFAULT, web_search: bool = False): ...
    def __enter__(self): ...    # enters the underlying Codex context
    def __exit__(self, exc_type, exc_val, exc_tb): ...
    def generate(
        self,
        action: Literal["topic", "query"],
        _query: str | None = None,
        limit: int = 10,
        generated_topics: list | None = None,
    ): ...
```

- `model` defaults to the import-time-selected first non-hidden model.
- `web_search=False` triggers the 5-second warning countdown at
  construction.
- `generate` returns `list[str]` for `"topic"`, or
  `list[dict]` (`{"topic": str, "queries": list[str]}`) for `"query"`.
- Raises `NoTopicError` (a `TypeError` subclass) when `"query"` runs without
  topics, and, incidentally, for any unknown action.
- Attribute set during runs: `self.count` (per-topic progress counter).

## `dataset_gen.browser.BrowserConfig`

```python
@dataclass
class BrowserConfig:
    persistent: bool = True
    profile_dir: Path = field(default_factory=lambda: DEFAULT_PROFILE_DIR)
    reset_profile: bool = False
    def __post_init__(self) -> None: ...  # expanduser + resolve to absolute
```

`DEFAULT_PROFILE_DIR = Path("data") / "browser-profile"`.

## `dataset_gen.browser.BrowserSession`

```python
class BrowserSession:
    def __init__(
        self,
        playwright: Playwright,
        *,
        headless: bool = False,
        viewport: Optional[Dict[str, int]] = None,
        on_raw: Optional[Callable[[Dict[str, Any], Page], None]] = None,
        launch_args: Optional[list] = None,
        config: Optional[BrowserConfig] = None,
        diagnostics: Optional["Diagnostics"] = None,
    ) -> None: ...

    def goto(self, url: str, *, timeout_ms: int = 30000) -> None: ...
    @staticmethod
    def wait_ready(page: Page, *, timeout_s: float = 15.0) -> None: ...
    def evaluate(self, page: Page, expression: str): ...
    def observe(self, page: Optional[Page] = None, *, screenshot: bool = True) -> Dict[str, Any]: ...
    def fresh(self, page: Optional[Page], observation: Dict[str, Any]) -> bool: ...
    def fingerprint_changed(self, page: Optional[Page], observation: Dict[str, Any]) -> bool: ...
    def close(self) -> None: ...

    # attributes: pw, headless, on_raw, config, diagnostics, context, browser, page
    # properties: pages -> list[Page]; is_connected -> bool
```

Raises `playwright.sync_api.Error` from `goto` on navigation failure;
`StalePage` from `evaluate`/`observe` when the document changes mid-operation
(after 10 retries in `observe`).

## `dataset_gen.browser.StalePage`

```python
class StalePage(RuntimeError): ...
```

## `dataset_gen.browser.Collector`

```python
class Collector:
    def __init__(
        self,
        session_id: str,
        session: BrowserSession,
        on_event: Callable[[dict[str, Any]], None],
        *,
        screenshot: bool = True,
    ) -> None: ...

    def enqueue_raw(self, record: dict[str, Any], page: Any) -> None: ...
    def process(self) -> None: ...
    def capture_due_observations(self) -> None: ...
    def ensure_initial_observation(self, page: Any) -> None: ...
    def emit_session_start(self, url: str) -> None: ...
    def emit_session_end(self, status: str, reason: str) -> None: ...

    # state exposed to the loop:
    #   terminated: bool, end_status: str | None, end_reason: str | None
    #   pending_after: dict[tab_id -> seq], last_obs: dict[tab_id -> seq]
```

## `dataset_gen.browser.Event`

```python
@dataclass
class Event:
    seq: int
    session_id: str
    kind: str
    ts: int
    tab_id: str | None = None
    view_id: str | None = None
    url: str | None = None
    subtype: str | None = None
    before_seq: int | None = None
    after_of: int | None = None
    observation_seq: int | None = None
    target: dict[str, Any] | None = None
    value: Any = None
    redacted: bool | None = None
    scroll: dict[str, Any] | None = None
    modifiers: dict[str, Any] | None = None
    key: str | None = None
    code: str | None = None
    from_url: str | None = None
    to_url: str | None = None
    status: str | None = None
    reason: str | None = None
    fingerprint: str | None = None
    observation: dict[str, Any] | None = None
    screenshot: bytes | None = None
    panel_type: str | None = None
    panel_value: str | None = None

    def to_dict(self) -> dict[str, Any]: ...
```

`to_dict` drops `None` fields and sanitizes `url` / `from_url` / `to_url`.

## `dataset_gen.browser.LoopResult`

```python
@dataclass
class LoopResult:
    session_id: str
    status: str | None
    reason: str | None
    event_count: int
    duration_ms: int
    recorder: Recorder | None = None
```

## `dataset_gen.browser.InMemoryRecorder`

```python
class InMemoryRecorder:
    events: list[dict[str, Any]]
    def record(self, event: dict[str, Any]) -> None: ...
    def by_kind(self, kind: str) -> list[dict[str, Any]]: ...
    def __call__(self, event: dict[str, Any]) -> None: ...
```

## `dataset_gen.browser.PrintingRecorder`

```python
class PrintingRecorder:
    def __init__(self, stream=None) -> None: ...  # default sys.stdout
    def record(self, event: dict[str, Any]) -> None: ...
    def __call__(self, event: dict[str, Any]) -> None: ...
```

## `dataset_gen.browser.JsonlRecorder`

```python
class JsonlRecorder:
    def __init__(self, directory: os.PathLike | str) -> None: ...
    # attributes: dir: Path, path: Path (dir/events.jsonl)
    def record(self, event: dict[str, Any]) -> None: ...
    def close(self) -> None: ...
    def __call__(self, event: dict[str, Any]) -> None: ...
    def __enter__(self) -> JsonlRecorder: ...
    def __exit__(self, *_exc) -> None: ...
```

Truncates `events.jsonl` on construction.

## `dataset_gen.browser.Diagnostics`

```python
class Diagnostics:
    def __init__(self, sink: Optional[Callable[[str], None]] = None) -> None: ...  # default: stderr
    def attach_context(self, context: Any) -> None: ...
    def snapshot_storage(self, page: Any) -> None: ...
```

## `dataset_gen.model.topicsSchema` / `queriesSchema`

```python
class topicsSchema(BaseModel):    # model_config = ConfigDict(extra="forbid")
    topics: list[str] = Field(description="Generate varietry of topics, not single type")

class queriesSchema(BaseModel):
    queries: list[str] = Field(description="Generate Different Angles of same topic for research purpose")
```

Module-level instances `tschema` / `qschema` expose
`.model_validate_json(...)` used by `Generator.generate`.
