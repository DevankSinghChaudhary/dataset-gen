# Human in the loop

DataSet Generation is a human-in-the-loop system by construction: during collection,
every judgment that matters is made by a person, in the browser, while the
system observes. The human drives the browser and makes the judgments. The system records those actions and decisions without taking control of the page.

## The division of labor

| Actor | Does | Never does |
| --- | --- | --- |
| Human | Drives the browser; judges pages; makes task decisions | not applicable |
| System | Observes the DOM and interactions; records judgments as events; ends the session on the human's word | Decides, act, judge |
| Model (Codex) | Generates topics/queries *before* browsing; never sees the session | Participates during collection |

The enforcement is structural, not procedural: there is no code path that
executes a page action during collection (no `act()`, no click synthesis
outside the test robot), and the panel is a *recording* UI, selecting an
option never navigates. The loop's docstring states the invariant: "No model
decides anything. The human drives the browser; we only observe and record."

## What the human's session looks like

1. A Chromium window opens at the start URL with an annotation panel fixed
   at the bottom-right.
2. The human reads and works the page: following links, searching, typing,
   scrolling, all captured as `action` events with `before`/`after` states.
3. Whenever they form an opinion, they press a panel button (see
   [Annotations and decisions](../data/annotations.md) for the full set and
   semantics).
4. When the task is finished (or hopeless), they end it: **Done**,
   **Blocked**, or **Skip**, or close the browser.

## What the record captures

The three-layer trace, all in one file:

```text
state      observation   what the human saw (text, controls, fingerprint, JPEG)
behavior   action        what the human did (click/input/scroll/keydown/submit)
judgment   panel         what the human concluded (useful? continue? done?)
```

Because `panel` events anchor to `observation_seq`, a downstream reader can
recover, for every human judgment: the exact page state, the available
choices (`observation.actions`), and what the human did next. That tuple , 
state, options, judgment, action, outcome, is the training example the
whole system exists to produce.

## Why not rules or models for the judgment?

Three reasons stated by the project's README and borne out by the design:

- **Context**: a page may load fine and be useless; a link may look
  irrelevant and lead to the key resource; relevance depends on the research
  objective, which only the human holds.
- **Independence**: an external AI model as the label source would make
  collection depend on paid inference; humans plus browser automation keep
  generation runnable without it.
- **Quality over throughput**: the intent is meaningful examples, not raw
  volume; slower human judgment is the accepted cost.

## HIL Mode A and Mode B, implemented vs described

The README frames two complementary collection modes:

| Mode | Description | Status in 0.1.1 |
| --- | --- | --- |
| **Mode A, human-guided navigation** | Human drives; system records observations, actions, and judgments | **Implemented** (`browser_loop` + panel + collector) |
| **Mode B, automated exploration with human classification** | System discovers links and visits them automatically; human only classifies relevance | **Not implemented**, no link-queue or auto-visit code exists; only described in the README |

Everything in these docs about collection describes Mode A. When Mode B
lands, it would change how URLs reach the browser, not the recording
contract, the event schema in this documentation describes the part that
exists today.

## Ethical and practical guardrails

- **Dedicated browser profile.** The persistent profile is a *collection*
  profile, not your personal one; `reset_profile_dir` refuses to wipe home,
  root, or the working directory, but the operator must point it at a
  dedicated directory.
- **Sensitive inputs are never recorded.** Passwords, tokens, card numbers:
  dropped or `[redacted]` at every layer (browser, collector, diagnostics).
- **Sanitized URLs.** Sensitive query parameters are redacted in every
  recorded URL.
- **Human-visible browser by default.** Collection happens in a window the
  human can see and close at any time; headless mode is a test/demo affordance.
- **Session ends on the human's word.** The three terminal panel actions are
  the human's exclusive privilege; timeouts are opt-in and off by default.
