# Instrumentation

Two modules cooperate to instrument every page: the Python side
(`instrumentation.py`) composes and loads assets; the browser side
(`instrumentation.js`, `panel.js`, `snapshot.js`) runs in every document.
The two sides work together, and the order in which they load matters.

## Python side

`DataSet Generation.browser.instrumentation` loads assets with
`importlib.resources` from the `DataSet Generation.browser.assets` package (so it
works from an installed wheel) and caches the text per process.

| Function | Returns |
| --- | --- |
| `panel_js()` | `panel.js` source, defines `window.BrowserPanel` |
| `style_css()` | `style.css` source, panel styles (Shadow DOM scoped) |
| `snapshot_js()` | `snapshot.js` source, the DOM observation expression |
| `instrumentation_js()` | `instrumentation.js` source, interaction capture |
| `build_init_script()` | the full init script (below) |
| `parse_raw(payload)` | `json.loads` for bridge payloads |

### Init script composition

```text
panel.js
+ _PANEL_BOOTSTRAP   (mounts the panel; routes its events to __dgRecord)
+ instrumentation.js
```

Order is load-bearing: `panel.js` must define `BrowserPanel` and its
`isPanelEvent` before the interaction layer runs, and the bootstrap must
mount the panel before the human does anything. The panel CSS is embedded as
a JSON string inside the bootstrap and applied via a constructed stylesheet
(`CSSStyleSheet.replaceSync`), constructed stylesheets are not blocked by a
page's `style-src` CSP, which is why the panel renders even on strict sites.

The bootstrap, in full effect:

```text
if (window !== window.top) return;          // top frame only
panel = BrowserPanel.create({ css: style.css })
panel.on("*", e => window.__dgRecord(JSON.stringify({
  source: "panel", panel_type: e.type, value: e.value,
  ts: e.timestamp, url: e.url
})));
panel.setStatus("recording");
window.__dgPanel = panel;
panel.mount();
```

Every panel event therefore reaches Python as `source="panel"` with
`panel_type` ∈ {`annotation`, `decision`, `navigation`, `panel`}.

## Browser side: interaction capture

`instrumentation.js` runs in the **top frame's main world** after
`panel.js`. It is idempotent (`window.__dgInstrumentation` guard) and sends
one JSON message per interaction through `__dgRecord`. Its design rules:

- **Panel activity is filtered** via `BrowserPanel.isPanelEvent(e)`, clicking
  an annotation button must never be recorded as a page interaction.
- **Sensitive fields never record values** (see below).
- **High-frequency streams are debounced, not sampled**: input (350 ms
  trailing per field), scroll (220 ms per gesture).
- **Element identity is shared** with `snapshot.js` through the
  `__jevFast` cache (`WeakMap` element → int id), so a click's
  `target.node` matches the `node` id of the same element in observations.

### Captured events

| DOM source | Record `kind` | Debounce | Payload highlights |
| --- | --- | --- | --- |
| `click` (capture phase) | `click` | not applicable | `target` = full element description, `modifiers` |
| `input` | `input` | 350 ms per field, trailing; flushed on `blur` | `value` (≤ 4000 chars), `redacted` flag |
| `keydown` | `keydown` | not applicable | meaningful keys only; `key`, `code`, `modifiers` |
| `submit` | `submit` | not applicable | form `action` + `method` |
| `scroll` (window) | `scroll` | 220 ms; emitted only if position changed ≥ 1 px | `scroll = {x, y, h}` |
| `history.pushState` / `replaceState` (monkey-patched), `popstate`, `hashchange` | `navigation` | not applicable | `nav_kind` ∈ `spa_push`, `spa_replace`, `history`, `hashchange`; `from`, `to` |
| document readiness | `page_ready` | once per document | marks an observation point |

Which keys count as *meaningful*: `Enter`, `Tab`, `Escape`, the four
arrows, `Backspace`, `Delete`, `Home`, `End`, `PageUp`, `PageDown`, space,
any `F1`–`F99`, or any key pressed with Ctrl/Meta/Alt. Printable characters
alone are skipped, they surface debounced as `input` instead.

### Element description

`describe(el)` builds the `target` object attached to click/input/keydown
records:

```text
{ tag, type, id, name, role, label (≤300 chars), href,
  rect: {x, y, w, h}, node, aria: {expanded, checked, selected} }
```

`role` derives from explicit `role` attributes or tag/type semantics
(`button`, `link`, `combobox`, `textbox`, `checkbox`, `radio`, `searchbox`,
`spinbutton`); `label` resolves through `aria-labelledby`, `aria-label`,
associated `<label>` elements, button values, `alt`, text content, `title`,
`placeholder`, in that order.

### Sensitive-field detection

A field is sensitive when its type is `password`/`file`/`hidden`, its
`autocomplete` matches the card/OTP/password family, or its `name`/`id`
matches the password/token/secret/card family. For such fields: `input`
records carry `"[redacted]"` with `redacted: true`; single printable
`keydown` records are dropped entirely (so keystroke timing cannot leak
length or content); non-printable keys record with `key="[redacted]"`.

## Browser side: DOM observation

`snapshot.js` is evaluated over CDP (never injected as a listener) whenever an
observation is due. It returns `null` while the document is navigating, and
otherwise builds the payload documented in
[Observations](../data/observations.md): visible text (≤ 6000 chars), the
actionable-control list with shared node ids and geometry, scroll state, and
internal freshness fields. It is the only asset the Python side evaluates
explicitly; the other three run once per document via the init script.

## What is not captured

- Iframe content (top frame only, by design).
- Mouse movement, hover, and non-meaningful keys.
- Anything typed into sensitive fields (values and printable keys).
- Page-network traffic, that belongs to the opt-in
  [Diagnostics](diagnostics.md) layer, which records failures and error
  statuses but never bodies.
