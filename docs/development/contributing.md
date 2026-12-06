# Contributing

Condensed from the repository's `CONTRIBUTION.md`, with the parts the
documentation adds marked. The pipeline the guidelines assume is the
shipped one:

```text
Topics → Queries → Human-in-the-Loop (HITL)
```

## Principles

1. **Data quality comes first.** A change should improve the quality of
   generated topics and queries, of collected observations, of recorded
   interactions, of human annotations, or of the dataset's trainability.
   More data ≠ better data.
2. **Human decisions stay explicit.** Never conflate what happened in the
   browser with what the human explicitly decided, or what information was
   available when they decided it.
3. **Preserve raw data.** Keep browser events, annotations, and derived
   training examples separable. Collection should retain enough
   information to re-derive transformations without a new session, no
   destructive rewrites of raw traces.
4. **Keep it functional.** Prefer straightforward implementations; no
   dependency or abstraction without a concrete reason; keep modular only
   what genuinely has separate responsibilities; preserve working behavior.

## Before you change code

1. Read the existing implementation of the component you're touching
   (start from [Modules](../reference/modules.md)).
2. Check whether the capability already exists.
3. Think through the data impact: event formats, ordering, observation
   pairing, annotation semantics.

## Code expectations

- Clear naming; focused functions; explicit failure handling.
- Never silently discard collection data.
- Keep configuration separate from implementation.
- No hardcoded credentials, API keys, or personal information, ever.

## Collection-specific rules

- Preserve `seq` ordering and the observation/action link fields
  (`before_seq`, `after_of`, `observation_seq`).
- Keep browser events, panel events, and human decisions distinguishable.
- Don't record sensitive information (the layered redaction in
  [System design](../architecture/system-design.md#privacy-is-enforced-at-capture-time-not-by-policy-alone)
  is the floor, not the ceiling).
- Represent incomplete and interrupted sessions accurately, terminal
  statuses exist precisely so aborted work is not silently dropped or
  mislabeled.

## Annotation changes

- Every option needs a distinct, single meaning; don't merge independent
  judgments into one button.
- An explicit selection must remain distinguishable from an unselected
  alternative.
- Prefer standardized labels/reason codes over free-text notes.
- Consider compatibility with previously collected data, the format in
  [Event schema](../data/event-schema.md) is the contract.

## Testing your change

Run the suite (`PYTHONPATH=src python src/test/test_loop.py`) and, where
practical, add or extend an end-to-end exercise, the guidelines explicitly
prefer end-to-end tests for collection-pipeline changes. Don't claim a
feature works untested. Coverage areas to consider per the guidelines:
topic generation, query expansion, browser init/navigation, interaction
recording, observation capture, annotations/decisions, JSONL integrity,
privacy filtering, and interrupted-session handling.

## Pull requests

Include: **what** changed, **why**, **what you tested** (and results),
**data impact** (event formats? annotations? observations?), and
**compatibility** (migrations for existing datasets?). Keep PRs focused;
unrelated changes go separately.

## Privacy bar for contributors

Never commit raw browser sessions, credentials, private datasets, or
collection artifacts. If your local run produced traces while testing,
keep them out of the diff (`.gitignore` already excludes the standard
locations, see [Repository layout](repository.md)).

## Documentation additions

These docs live in a separate project and are built with Zensical. When
changing behavior described here: update the affected page in the same PR
if you also maintain the docs project, or open a follow-up there; every
page states the behavior of the *shipped* code, and the
[Limitations](limitations.md) page is the shared registry of known gaps.
