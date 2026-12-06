# Event schema

Each line in `events.jsonl` is a JSON object. The field definitions below follow the `Event` dataclass in `collector.py` and the recorder serialization code.

## Field inventory

### Identity and ordering, on every event

| Field | Type | Always present | Meaning |
| --- | --- | --- | --- |
| `seq` | int | yes | 1-based monotonic sequence number within the session; file order |
| `session_id` | str | yes | UUID 4 (or caller-supplied via `session_id=`) |
| `ts` | int | yes | Epoch milliseconds; from the raw browser record where available, else emission time |
| `kind` | str | yes | One of the seven kinds below |

### Context, present when applicable

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `tab_id` | str | all but `session_start`/`session_end` | Stable tab identity: `tab-1`, `tab-2`, ... in open order |
| `view_id` | str | `navigation` (`load`), `action` | Per-document UUID; changes with every new document |
| `url` | str | most kinds | Sanitized URL of the document at event time |

### Correlation, the pairing fields

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `before_seq` | int | `action`, `navigation` | `seq` of the last observation on the tab before this event |
| `after_of` | int | `observation` | `seq` of the event this observation is the outcome of |
| `observation_seq` | int | `panel` | `seq` of the observation anchoring the judgment |

### Navigation fields

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `subtype` | str | `navigation`, `action`, `panel` | Navigation source, action type, or panel group (see per-kind sections) |
| `from_url` | str | `navigation` | Previous URL (sanitized); absent for the first load |
| `to_url` | str | `navigation` | Destination URL (sanitized) |

### Action fields

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `target` | object | `action` (click, input, keydown) | Element description (see [Actions](actions.md#the-target-object)) |
| `value` | any | `action` (input), `session_end` no, input only | Input value (≤ 4000 chars) or `"[redacted]"` |
| `redacted` | bool | `action` (input) | `true` when the value was withheld |
| `scroll` | object | `action` (scroll) | `{x, y, h}`, viewport-relative scroll position and page height |
| `modifiers` | object | `action` (click, keydown) | `{alt, ctrl, meta, shift}` |
| `key` / `code` | str | `action` (keydown) | Keyboard `key` (redacted for sensitive fields) and `code` |

### Observation fields

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `fingerprint` | str | `observation` | SHA-256 content hash of `{url, text, actions, scroll}` |
| `observation` | object | `observation` | The sanitized DOM snapshot payload (see [Observations](observations.md)) |
| `screenshot_file` | str | `observation` (JSONL only) | JPEG filename for this observation, e.g. `000003.jpg` |

!!! note "In-memory vs JSONL"
    In the in-memory event dict, the observation's `screenshot` key holds raw
    JPEG `bytes`. `JsonlRecorder` pops those bytes, writes them to the JPEG
    file, and replaces the field with `screenshot_file`. Everything else is
    identical.

### Session-end and panel fields

| Field | Type | On | Meaning |
| --- | --- | --- | --- |
| `status` | str | `session_end` | Terminal status (table below) |
| `reason` | str | `session_end` | Human-readable reason string |
| `panel_type` | str | `panel` | `annotation`, `decision`, `navigation`, or `panel` |
| `panel_value` | str | `panel` | The selected value or lifecycle value |

## `session_start`

Emitted exactly once, before navigation to the start URL.

```json
{
  "seq": 1,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "session_start",
  "ts": 1796563814159,
  "url": "http://127.0.0.1:57401/app_robot.html"
}
```

## `navigation`

Two shapes: full document loads (synthesized from `page_ready`) and SPA
transitions (from the monkey-patched history API / `popstate` /
`hashchange`).

`subtype` ∈ `load` · `spa_push` · `spa_replace` · `history` · `hashchange`

A full load (note: no `from_url` on the initial load; `before_seq` present
because an observation existed on the tab):

```json
{
  "seq": 2,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "navigation",
  "ts": 1796563814203,
  "tab_id": "tab-1",
  "view_id": "8fdf8547-f72e-45a3-ab49-09433230f517",
  "url": "http://127.0.0.1:57401/app_robot.html",
  "subtype": "load",
  "to_url": "http://127.0.0.1:57401/app_robot.html"
}
```

A hash navigation produced by clicking an in-page anchor (SPA family,
`from_url` and `before_seq` present):

```json
{
  "seq": 11,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "navigation",
  "ts": 1796563815957,
  "tab_id": "tab-1",
  "view_id": "8fdf8547-f72e-45a3-ab49-09433230f517",
  "url": "http://127.0.0.1:57401/app_robot.html#section-2",
  "subtype": "history",
  "before_seq": 7,
  "from_url": "http://127.0.0.1:57401/app_robot.html",
  "to_url": "http://127.0.0.1:57401/app_robot.html#section-2"
}
```

## `action`

`subtype` ∈ `click` · `input` · `scroll` · `keydown` · `submit`

See [Actions](actions.md) for the per-subtype payloads, including the
redaction behavior.

## `observation`

One per new document, plus one per bracketed action outcome; carries the
fingerprint, the snapshot payload, and the screenshot reference. See
[Observations](observations.md).

## `panel`

Human judgments and panel lifecycle. See
[Annotations and decisions](annotations.md).

## `tab_closed`

Emitted when a page closes (popup or primary); carries only the `tab_id` (and
identity fields). Terminal only when the primary tab or the last tab closes.

## `session_end`

Emitted exactly once per session (the first terminal event wins).

`status` ∈ `done` · `blocked` · `skipped` · `browser_closed` · `timeout` ·
`navigation_failed` · `stopped`

```json
{
  "seq": 18,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "session_end",
  "ts": 1796563816765,
  "status": "done",
  "reason": "human marked task done"
}
```

## Required vs optional, formally

Every event has exactly: `seq`, `session_id`, `kind`, `ts`. All other fields
are optional and their presence is determined by kind, per the tables above.
Serializers drop `None` values recursively (recorders' `_jsonable`), so an
absent key and a `null` key are equivalent, and neither appears in files.
