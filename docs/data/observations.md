# Observations

An `observation` event is a full DOM snapshot of one page at one moment,
produced by `snapshot.js` over CDP, hashed with a content fingerprint, and , 
by default, accompanied by a JPEG screenshot. Observations are the *state*
half of the observation/action pairs that make the dataset trainable.

## The event envelope

From a real session (JPEG referenced by `screenshot_file`):

```json
{
  "seq": 3,
  "session_id": "5ee7cfeb-8b62-4ff9-bac2-ed3391d6c75e",
  "kind": "observation",
  "ts": 1796563814372,
  "tab_id": "tab-1",
  "url": "http://127.0.0.1:57401/app_robot.html",
  "fingerprint": "ee5b4c54fa61fc6499f6530281e002a873029a11b76d4a03c0fa6bd4440a7863",
  "observation": { "...": "payload below" },
  "screenshot_file": "000003.jpg"
}
```

When the observation is the outcome of an action, `after_of` points to that
action's `seq`.

## The payload

The `observation` object contains the sanitized snapshot:

| Field | Type | Meaning |
| --- | --- | --- |
| `url` | str | Sanitized page URL |
| `title` | str | `document.title` |
| `w`, `h` | int | Viewport dimensions (inner width/height) |
| `text` | str | Visible page text, joined by newlines, **capped at 6000 chars** |
| `scroll` | object | `{y, height}`, scroll offset and total document height |
| `actions` | list | Actionable controls (below), capped at **250** (`e1`…`e250`) |
| `omitted_actions` | int | How many controls were cut off by the cap |

From the same real session, the payload's top level and first actions:

```json
{
  "url": "http://127.0.0.1:57401/app_robot.html",
  "title": "Self-driving app",
  "w": 1120,
  "h": 780,
  "text": "Self-driving app\nrobot idle\nButton clicks:\n0\nIncrement\nQuery\nPassword\nHash jump\nSection 2\nLorem ipsum dolor sit amet, co...",
  "scroll": { "y": 0, "height": 1745 },
  "actions": [
    {
      "node": 1,
      "role": "button",
      "label": "Increment",
      "rect": { "x": 24, "y": 159.65625, "w": 101.578125, "h": 37.59375 },
      "kind": "click",
      "value": "",
      "id": "e1"
    },
    {
      "node": 2,
      "role": "textbox",
      "label": "Query",
      "rect": { "x": 77.71875, "y": 213.25, "w": 220, "h": 37.59375 },
      "kind": "fill",
      "value": "",
      "id": "e2"
    },
    {
      "node": 2,
      "role": "textbox",
      "label": "Open Query",
      "rect": { "x": 77.71875, "y": 213.25, "w": 220, "h": 37.59375 },
      "kind": "click",
      "value": "",
      "id": "e3"
    }
  ],
  "omitted_actions": 0
}
```

## Action entries

Each entry in `actions` describes one *actionable control* with identity and
geometry:

| Field | Meaning |
| --- | --- |
| `id` | Positional id `e1`…`e250` (assigned after the cap) |
| `node` | Element identity from the shared `__jevFast` cache, **stable across the whole document**, matching `target.node` in action events |
| `role` | `button`, `link`, `textbox`, `combobox`, `checkbox`, `radio`, `searchbox`, `spinbutton`, `switch`, `tab`, `menuitem`, `option`, `gridcell` |
| `label` | Accessible name (aria-labelledby → aria-label → labels → value → alt → text → title → placeholder) |
| `rect` | `{x, y, w, h}` bounding box at capture time |
| `kind` | `click`, `fill`, `select`, or synthetic `scroll` / `wait` |
| `value` | Current value: text content for fill-able elements; the option's value for `select` |
| `checked` / `selected` / `expanded` | Aria states, when the attribute is present |

Rules the snapshot applies when listing controls:

- Only visible, enabled controls: `checkVisibility` (opacity + CSS), not
  inside `[aria-hidden="true"]` / `[inert]`, not `:disabled` or inside
  `[aria-disabled="true"]`.
- The element's center must be inside the viewport (hit-testable).
- Safe inputs only: `password`, `file`, and `hidden` inputs are never
  listed (and their values are never recorded).
- `select` elements expand to one `select` action per unselected, enabled
  option, the only way a dropdown's choices can be represented, with
  `current_value` carrying the current selection and the label reading
  `"<label> → <option>"`.
- Editable elements produce **two** entries: the `fill` (typing) and a
  synthetic `click` ("Open <label>") for focusing.
- When the page is scrollable, two synthetic actions are appended:
  `scroll_down` / `scroll_up` (delta ±560), plus a `wait` action
  (`"Wait for the page to update"`).

## Fingerprint

`fingerprint` is `sha256` over the canonical JSON of
`{url, text, actions, scroll}`, the page's *content identity*. The system
compares fingerprints to answer "did the state actually change?" without
comparing raw payloads, and re-reading `marker` (an internal freshness
token) for the cheap `fresh()` check. Note the fingerprint covers content,
not geometry: a scroll that only moves the viewport changes it (scroll is
included), but transient rendering jitter does not.

## What is deliberately absent

| Absent | Why |
| --- | --- |
| `marker`, `page_key`, `guards` | Internal snapshot fields used for freshness detection; stripped before emission |
| Screenshot bytes | Written to the JPEG file, referenced by `screenshot_file` |
| Hidden/off-screen DOM | Never captured, only what a human could see and click |
| Sensitive values | Redacted in the browser (password/file/hidden fields) and in the collector (sensitive-labeled fills, 13–19-digit runs in text) |

## When observations happen

| Trigger | Anchor |
| --- | --- |
| New document (`page_ready`) | No `after_of`, a fresh state (navigation to it, if any, is the preceding `navigation` event) |
| ≈ 200 ms after a human action | `after_of` = that action's `seq` |
| ≈ 200 ms after an SPA navigation | `after_of` = that navigation's `seq` |

Two properties make the stream well-formed: exactly one observation per new
document (the initial-capture path is guarded against the race with
`page_ready`), and an after-observation either lands within the 2-second
grace window or is dropped, a pending *after* never blocks the session.
