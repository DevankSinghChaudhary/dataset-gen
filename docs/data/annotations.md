# Annotations and decisions

`panel` events are the human's explicit voice in the event stream: page
relevance annotations, session decisions, and task status. They are produced
by the annotation panel's buttons (see [Panel](../components/panel.md)) and
are deliberately kept a *separate kind* from browser interactions, the code
never treats what happened in the browser as what the human judged.

## The event

`panel` events carry `panel_type` (the group), `panel_value` (the choice),
and `observation_seq` (the anchor). Three real events from one session:

```json
{
  "seq": 14,
  "kind": "panel",
  "ts": 1796563816258,
  "tab_id": "tab-1",
  "url": "http://127.0.0.1:57401/app_robot.html#section-2",
  "subtype": "annotation",
  "observation_seq": 7,
  "panel_type": "annotation",
  "panel_value": "useful"
}
```

```json
{
  "seq": 16,
  "kind": "panel",
  "ts": 1796563816509,
  "tab_id": "tab-1",
  "url": "http://127.0.0.1:57401/app_robot.html#section-2",
  "subtype": "decision",
  "observation_seq": 15,
  "panel_type": "decision",
  "panel_value": "save"
}
```

```json
{
  "seq": 17,
  "kind": "panel",
  "ts": 1796563816759,
  "tab_id": "tab-1",
  "url": "http://127.0.0.1:57401/app_robot.html#section-2",
  "subtype": "navigation",
  "observation_seq": 15,
  "panel_type": "navigation",
  "panel_value": "done"
}
```

`subtype` mirrors `panel_type`; both are kept because the collector stores
one as the kind discriminator and the other as the payload group.

## The complete option set

This is the full, exact set of panel values in 0.1.1:

| `panel_type` | `panel_value` | Effect on the session | Meaning |
| --- | --- | --- | --- |
| `annotation` | `useful` | none | The page is relevant to the research objective |
| `annotation` | `not_useful` | none | The page is irrelevant |
| `annotation` | `uncertain` | none | Cannot judge (e.g., page still loading, ambiguous) |
| `decision` | `continue` | none | Keep the session going |
| `decision` | `save` | none | Checkpoint request, non-terminal by design; recorders may flush on it |
| `decision` | `skip` | **ends** (`skipped`) | Abandon the task at this URL |
| `navigation` | `done` | **ends** (`done`) | The task is complete |
| `navigation` | `blocked` | **ends** (`blocked`) | Cannot proceed (e.g., dead end, login wall, verification loop) |
| `panel` | `collapsed` / `expanded` | none | The human collapsed/expanded the panel UI |
| `panel` | `closed` | none | The human closed the panel for this document (collection continues) |
| `panel` | `url_changed` | none | The panel detected a URL change and reset all selections |

## Anchoring: `observation_seq`

Every judgment is anchored to the observation the human was looking at when
they made it, the most recent observation on that tab. This is what makes
an annotation interpretable later: for any `panel` event you can retrieve the
exact DOM state (text, actions, fingerprint, screenshot) it refers to by
looking up the observation with `seq == observation_seq`.

## Annotation scope and the URL-reset rule

Annotations belong to *one page state*. The panel watches
`location.href` (500 ms polling plus `popstate`/`hashchange`) and, on
change, resets `annotation`, `decision`, and `navigation` selections and
emits `panel=url_changed`. Consequences for reading data:

- A new URL invalidates prior unsubmitted selections, the reset is an
  explicit event, so it is visible in the stream.
- A judgment always refers to the anchored observation, so hash changes
  (which are real `navigation` events and produce new observations) get
  fresh judgment opportunities.

## Distinguishing the three voices in one stream

| Voice | Event kind | Example |
| --- | --- | --- |
| What the browser did / what the human did *in* the page | `navigation`, `action` | clicked a link, typed a query |
| What the human explicitly judged / decided | `panel` | `useful`, `save`, `done` |
| What the collector did mechanically | `observation`, `tab_closed`, `session_*` | snapshot at seq 7 |

The [project's contribution
guidelines](https://github.com/DevankSinghChaudhary/dataset-gen/blob/main/CONTRIBUTION.md)
state the rule that this structure enforces: *never treat browser
interactions as explicit human judgments.*
