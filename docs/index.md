# DataSet Generation

**DataSet Generation** is a human-in-the-loop (HIL) data generation system for
collecting real-world browser interaction data. It is an independent project
within the [Evident](https://github.com/DevankSinghChaudhary/evident)
ecosystem, designed to produce the training data that specialized browser
navigation and research models learn from.

The system observes what a browser sees, asks a human
what should happen next, and records both the observation and the resulting
decision as structured training examples. Browser automation handles the
repetitive parts of browsing and collection; humans supply the judgment that
turns raw page visits into meaningful labels.

## Why DataSet Generation was built

Modern browser agents need to learn three related skills: how to navigate
webpages, how to identify useful information, and how to distinguish relevant
resources from irrelevant ones. Synthetic data and model-generated labels
cannot reliably teach these skills, because the quality of the label is exactly
what is in question. A webpage may load successfully but contain nothing
useful; a link may look unrelated but lead to the key resource; relevance
depends on the research objective, not the page alone.

DataSet Generation addresses this by making a **human** the source of judgment.
Every recorded example connects:

- a research objective,
- the browser state at the moment of decision,
- the available choices on the page,
- the action or classification the human selected, and
- the outcome of that decision.

The project deliberately avoids making an external AI model a mandatory
dependency for label generation, which keeps collection independent of paid
inference services.

## How collection works

The end-to-end pipeline, as implemented in version 0.1.1:

1. **Generates research topics**, a Codex-driven generator produces diverse
   research topics, while accumulating "negative topics" (already used ones)
   so future runs avoid repetition.
2. **Expands topics into queries**, each topic is expanded into a set of
   web search queries covering different research angles.
3. **Discovers URLs**, queries are sent to the TinyFish search API
   (`domain_type="research_paper"`), and the returned URLs are deduplicated.
4. **Runs human-controlled browser sessions**, for each URL, a real Chromium
   window opens. The human browses; the system records.
5. **Captures observations and interactions**, every new document triggers a
   DOM observation (visible text, actionable controls, scroll state) plus a
   JPEG screenshot; every click, input, key press, scroll, form submit, and
   navigation is captured as a structured event.
6. **Collects human judgments**, a floating annotation panel in the page lets
   the human classify page relevance and control the task (continue, save,
   skip, done, blocked).
7. **Persists the session**, everything is written as ordered JSON Lines
   (`events.jsonl`) with screenshots as separate JPEG files.

## Design philosophy

- **Human decisions are explicit.** Browser events and human judgments are
  never conflated; they are different event kinds with different semantics.
- **Quality over volume.** The system records *meaningful* examples, the
  connection between objective, state, choice, and outcome, not raw logs.
- **Observation without interception.** The instrumentation captures what the
  human does; it does not drive the browser. No model decides anything during
  collection.
- **Raw data stays raw.** Events are stored close to what happened, so future
  extraction or transformation does not require re-collection.
- **Privacy by default.** Passwords, tokens, and sensitive form values are
  redacted at capture time; URLs are scrubbed of sensitive query parameters;
  long digit runs that look like card numbers are masked.

## Scope and non-goals

The current release implements **human-guided navigation** (called *HIL Mode
A* in the project's README): the human drives the browser and the system
records. The README also describes *HIL Mode B*, automated link exploration
with human classification, as a complementary approach; that mode is
**not implemented** in 0.1.1. See [Limitations](development/limitations.md)
for a precise list of implemented, experimental, and missing functionality,
including several known quirks of the current release.

## Next steps

- New to the project? Start with [Requirements](getting-started/requirements.md)
  and [Installation](getting-started/installation.md).
- Want to understand the machinery? Read the [Architecture
  overview](architecture/overview.md).
- Working with recorded data? Begin with the [Data format
  overview](data/overview.md).
- Looking for exact signatures? See the [API reference](reference/modules.md).
