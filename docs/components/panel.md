# Annotation panel

`panel.js`, the floating human-in-the-loop UI that renders in every
collected page. Vanilla JavaScript + Shadow DOM, no dependencies, one global:
`window.BrowserPanel`. The Python side never modifies the panel's public API
(`create`/`on`/`off`/`mount`/`unmount`/`setStatus`/`getState`); it only
changes *how* panel events reach Python (one `__dgRecord` binding, so each
event carries its originating page).

![The BrowserPanel annotation overlay, as rendered during a real collection
session against a bundled fixture page.](../assets/images/panel-annotation.png)

## The three judgment groups

The panel presents every choice the human can express during a session. This
is the complete, exact set of options in 0.1.1:

| Group | Label in UI | Options | Meaning |
| --- | --- | --- | --- |
| `annotation` | Page relevance | `useful`, `not_useful`, `uncertain` | Is this page relevant to the research objective? |
| `decision` | Decision | `continue`, `skip`, `save` | Session-level decision: keep going, abandon the task, or checkpoint |
| `navigation` | Task status | `done`, `blocked` | The task is complete, or cannot proceed further |

A fourth event type, `panel`, covers the panel's own lifecycle:
`collapsed` / `expanded` (collapse toggle), `closed` (panel closed), and
`url_changed` (the panel noticed a URL change).

Selection semantics:

- Selecting an option only **records a choice**, it never navigates or
  otherwise acts on the page.
- Selections are per-page: when the URL changes, the panel resets
  `annotation`, `decision`, and `navigation` state and emits
  `panel=url_changed`.
- Selection is not color-only: selected options get a check mark (`aria-pressed`).

## Termination mapping

Panel selections are the human's explicit voice; three of them end the
session:

| Human presses | Panel event | Session end status |
| --- | --- | --- |
| Task status **Done** | `navigation=done` | `done` |
| Task status **Blocked** | `navigation=blocked` | `blocked` |
| Decision **Skip** | `decision=skip` | `skipped` |
| Decision **Continue** | `decision=continue` |, (non-terminal) |
| Decision **Save** | `decision=save` |, (non-terminal checkpoint) |

## Event shape

Every panel event is a frozen object:

```text
{ type, value, timestamp, url }   // e.g. {type: "annotation", value: "useful", ...}
```

The bootstrap subscribes with `panel.on("*", ...)` and forwards every event
to Python as `source="panel"` records; the collector turns them into `kind="panel"`
events with `panel_type`, `panel_value`, and the `observation_seq` anchor
(the observation the human was looking at).

## API

```javascript
const panel = BrowserPanel.create();          // or create({ css: "<style.css>" })
panel.on("annotation", handler);               // "annotation" | "decision" |
                                               //   "navigation" | "panel" | "*"
const off = panel.on("decision", handler);     // call off() to unsubscribe
panel.mount();                                 // attach to the document
panel.setStatus("recording");                 // "idle" | "recording" | "paused"
panel.getState();                              // {annotation, decision, navigation,
                                               //  collapsed, status, url}
panel.unmount();
BrowserPanel.isPanelEvent(e);                  // true if a DOM event came from the panel
```

Details worth knowing:

- **Events never throw into the page**: listener exceptions are caught and
  logged.
- **Mount is idempotent** and safe before the document exists
  (it defers to `DOMContentLoaded`).
- `setStatus` validates its input and throws for unknown statuses.
- `getState()` includes the current `url` alongside the selection state.

## Isolation engineering

The panel must survive arbitrary, hostile-to-overlays pages without
disturbing the page it observes:

| Technique | Purpose |
| --- | --- |
| Shadow DOM (open mode on its host) | Page CSS cannot restyle the panel |
| Inline `!important` host styles | Page CSS cannot move/hide the host; `z-index: 2147483647` |
| `stopPropagation` on host for 13 event types (click, key, pointer, touch, focus…) | Page bubbling handlers never see panel input, and panel clicks are therefore not recorded as page interactions |
| Element-builder (`createElement`) instead of `innerHTML` | Trusted-Types/CSP-safe DOM construction |
| `CSSStyleSheet.replaceSync` with inlined CSS | `style-src` CSP-safe styling (the injected path); `<link>` fallback only when loaded as a script |
| `window !== window.top` guard in the bootstrap | The panel mounts in the top frame only |

## URL-change tracking

SPAs change URLs without firing navigation events the panel could listen
to, so the panel **polls** `location.href` every 500&nbsp;ms and also listens
to `popstate` / `hashchange`. On change it resets the three selections and
emits `panel=url_changed`. (The interaction layer performs its own
SPA-navigation detection via monkey-patched `history.pushState` /
`replaceState`, which is how `navigation` events are produced; the panel's
polling is about resetting its own per-page state.)

## Styles

`style.css` is scoped to the panel's Shadow DOM and ships next to the
Python module; the Python bootstrap embeds its text at composition time.
The visual treatment is a dark floating card (fixed at the bottom-right,
288&nbsp;px wide) with a status dot (idle / recording / paused), the compact
current URL, three grouped option rows, and a collapse control. Tones mark
selected options ("good"/"bad"/"warn" accents), always paired with a check
mark so state is never color-only.
