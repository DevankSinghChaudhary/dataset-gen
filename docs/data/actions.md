# Actions

An `action` event records one human interaction with the page. Actions are
captured in the browser by `instrumentation.js` (capture phase, top frame
only) and correlated in the collector with the observations before and
after them.

`subtype` ∈ `click` · `input` · `scroll` · `keydown` · `submit`

## The target object

Click, input, and keydown actions describe the element they acted on. From
a real session, a click on the fixture's "Increment" button:

```json
{
  "seq": 4,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "action",
  "ts": 1796563814504,
  "tab_id": "tab-1",
  "view_id": "8fdf8547-f72e-45a3-ab49-09433230f517",
  "url": "http://127.0.0.1:57401/app_robot.html",
  "subtype": "click",
  "before_seq": 3,
  "target": {
    "tag": "button",
    "type": "button",
    "id": "btn",
    "role": "button",
    "label": "",
    "rect": { "x": 24, "y": 160, "w": 102, "h": 38 },
    "node": 1,
    "aria": {}
  },
  "modifiers": { "alt": false, "ctrl": false, "meta": false, "shift": false }
}
```

| `target` field | Type | Meaning |
| --- | --- | --- |
| `tag` | str | Lowercased tag name |
| `type` | str\|absent | Input type attribute |
| `id` / `name` | str\|absent | Element id / name attribute |
| `role` | str\|absent | Explicit or derived ARIA role |
| `label` | str | Accessible name, ≤ 300 chars |
| `href` | str\|absent | Link target, for anchors |
| `rect` | object | Rounded `{x, y, w, h}` |
| `node` | int | Shared element identity, matches `node` in observation actions |
| `aria` | object | `{expanded, checked, selected}` when present |

The click resolution walks up from the event target:
`closest("a,button,input,select,textarea,summary,[contenteditable='true'],[role]")`,
falling back to the raw target when nothing matches. Panel clicks are
excluded by `BrowserPanel.isPanelEvent` before any of this runs.

## `click`

Captured on document `click` in the capture phase, before page handlers can
`stopPropagation`, so visibility of the interaction does not depend on the
page's own event handling. Fields: `target`, `modifiers`.

## `input`

Text entry, debounced **350 ms trailing per field** (each keystroke restarts
the field's timer; a `blur` flushes immediately). Two real examples from one
session, a plain query field, then a password field:

```json
{
  "seq": 6,
  "kind": "action",
  "subtype": "input",
  "before_seq": 5,
  "target": { "tag": "input", "type": "text", "id": "text", "name": "q",
              "role": "textbox", "label": "Query",
              "rect": { "x": 78, "y": 213, "w": 220, "h": 38 }, "node": 2,
              "aria": {} },
  "value": "dataset gen",
  "redacted": false
}
```

```json
{
  "seq": 8,
  "kind": "action",
  "subtype": "input",
  "before_seq": 7,
  "target": { "tag": "input", "type": "password", "id": "pw", "name": "password",
              "role": "textbox", "label": "Password",
              "rect": { "x": 104, "y": 267, "w": 220, "h": 38 }, "node": 4,
              "aria": {} },
  "value": "[redacted]",
  "redacted": true
}
```

Fields: `target`, `value` (string, ≤ 4000 chars), `redacted` (bool, present
whenever a sensitivity decision was made, `true` means withheld). Content
editables and textareas report their `innerText` when `value` is absent.

Redaction triggers (any one suffices): input type `password`/`file`/`hidden`;
`autocomplete` in the card/OTP/password family (`cc-number`, `current-password`,
`one-time-code`, `pin`, `ssn`, ...); `name`/`id` matching the
password/token/secret/card family.

## `keydown`

Only *meaningful* keys are recorded: `Enter`, `Tab`, `Escape`, arrows,
`Backspace`, `Delete`, `Home`, `End`, `PageUp`, `PageDown`, space, any
`F1`–`F99`, or any key with Ctrl/Meta/Alt. Plain printable characters are
skipped here, they surface as the field's debounced `input` instead.

Fields: `target`, `key`, `code`, `modifiers`. For sensitive fields:
printable keys are dropped entirely (so key timing cannot leak content), and
non-printable keys record `key="[redacted]"` with the true `code`.

## `scroll`

One event per gesture, debounced **220 ms**, and only when the position
actually moved ≥ 1&nbsp;px in x or y. A real scroll event:

```json
{
  "seq": 9,
  "kind": "action",
  "subtype": "scroll",
  "before_seq": 7,
  "scroll": { "x": 0, "y": 600, "h": 1745 }
}
```

`scroll` is `{x: window.scrollX, y: window.scrollY, h: scrollHeight}` , 
`y: 0` is the top of the page; `y + h` comparisons tell you whether more
content lies below. Note the absence of `target`: scrolling is a window-level
gesture.

## `submit`

Form submission: `target` is a compact form descriptor, not an element
description.

```json
{
  "kind": "action",
  "subtype": "submit",
  "target": { "tag": "form", "action": "app2.html", "method": "get" }
}
```

`action` falls back to the DOM property when the attribute is absent;
`method` defaults to `get`. The navigation that follows (full load or GET
query string) appears as the subsequent `navigation` event, the URL's
query parameters are sanitized like every other URL.

## What never becomes an action

- Panel clicks (annotation buttons), filtered at capture, recorded instead
  as `panel` events.
- Mouse movement, hover, plain printable keystrokes, scroll jitter below
  1&nbsp;px, and anything inside iframes (top frame only).
- Anything typed into a sensitive field, the value and the printable
  keystrokes are both withheld at capture time.
