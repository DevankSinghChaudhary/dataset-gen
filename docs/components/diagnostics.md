# Diagnostics

`DataSet Generation.browser.diagnostics`, an opt-in, structured diagnostics stream
for browser sessions. It exists to support *evidence-based diagnosis* of
issues like verification-loop symptoms, and it is **disabled by default**:
nothing happens unless a `Diagnostics` object is passed to `BrowserSession`
or the `DG_DIAGNOSTICS` environment variable is set.

## What it captures

Once attached, one JSON line per diagnostic event:

| `kind` | Trigger | Payload |
| --- | --- | --- |
| `page_open` / `page_close` | context page lifecycle | sanitized URL |
| `js_error` | `pageerror` (uncaught exception) | message, truncated to 500 chars |
| `console` | console messages of type `error` / `warning` | level, text ≤ 300 chars |
| `request_failed` | failed network requests | sanitized URL, method, failure text ≤ 200 chars |
| `response` | HTTP responses with status ≥ 400 | sanitized URL, status, method, never bodies |
| `navigation` | main-frame navigation (per page) | sanitized URL, previous URL, `reload: true` when the URL is unchanged |
| `cookies` | after each main-frame navigation | cookie **names only** + count |
| `local_storage` | manual probe `snapshot_storage(page)` | key count only (`-1` when inaccessible) |

Every line also carries `diag_seq` (its own monotonic counter) and a
millisecond `ts`.

## Privacy model

Cookie values, auth tokens, challenge answers, and personal data are never
recorded. URLs are sanitized with the same sensitive-parameter heuristic as
the collector (`password`, `token`, `secret`, `api_key`, `auth`, ...), so
diagnostics and records agree on redaction. Only names and counts are logged
for storage state; network bodies are never read.

## Enabling

```bash
export DG_DIAGNOSTICS=1        # or "stderr"
export DG_DIAGNOSTICS=stdout
export DG_DIAGNOSTICS=/tmp/session-diag.jsonl   # any other value = file path (appended)
```

Or programmatically:

```python
from DataSet Generation.browser import BrowserSession
from DataSet Generation.browser.diagnostics import Diagnostics

with open("diag.jsonl", "a") as fh:
    diag = Diagnostics(lambda line: fh.write(line + "\n"))
    session = BrowserSession(playwright, diagnostics=diag)
```

`BrowserSession` resolves diagnostics in this order: an explicit
`diagnostics=` argument; otherwise a non-empty `DG_DIAGNOSTICS` environment
variable (auto-configured via `sink_from_env()`); otherwise none. When
auto-enabled, `BrowserSession` attaches the diagnostics after the initial
page exists, so the first page's `page_open` is captured and future popups
are caught via the context event.

## Attaching

`Diagnostics.attach_context(context)` subscribes to the context's page
stream and wires every existing page. Attachment is idempotent per page
(tracked by object identity), and every hook is exception-guarded, a
diagnostics failure can never break collection.

A typical stream, from a page that reloads itself in a loop, looks like:

```json
{"diag_seq": 1, "ts": 1780000000123, "kind": "page_open", "url": "https://example.org/start"}
{"diag_seq": 2, "ts": 1780000000456, "kind": "navigation", "frame": "main", "url": "https://example.org/start", "prev_url": null, "reload": false}
{"diag_seq": 3, "ts": 1780000000457, "kind": "cookies", "names": ["session", "lang"], "count": 2}
{"diag_seq": 4, "ts": 1780000000789, "kind": "navigation", "frame": "main", "url": "https://example.org/start", "prev_url": "https://example.org/start", "reload": true}
{"diag_seq": 5, "ts": 1780000001123, "kind": "response", "url": "https://example.org/start", "status": 429, "method": "GET"}
```

The `reload: true` flag is the diagnostic for self-reloading loops: the
same URL navigating again, which the event stream alone would not make
obvious.

## `snapshot_storage(page)`

A manual probe safe to call on a settled page: logs cookie names (via the
page's context) and the `localStorage` key count (`-1` when the page is
cross-origin or navigating, which is also why it is a manual probe rather
than a hook).
