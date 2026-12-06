# Future Updates

This page outlines areas that may be explored as `DataSet Generation` develops.

**This is an expected direction, not an update schedule or a list of confirmed releases.** The items below are rough plans and possibilities. Their order, scope, implementation, and availability may change. Some ideas may be dropped, replaced, or approached differently after testing.

No version numbers or delivery dates are implied.

## Browser support and backends

The browser layer may be expanded to support more than the current Playwright-based setup.

### Browser Harness integration

One area to explore is integration with `browser_harness` and its browser-management capabilities. This may include investigating whether it can work with an existing Chrome installation or a user-selected Chrome profile.

The exact level of profile reuse is not decided. A dedicated collection profile may remain the safer default so that collection sessions do not interfere with a person's everyday browser data, accounts, or open tabs.

Any implementation would need to account for profile locking, browser lifecycle ownership, session isolation, and the handling of cookies and stored website data.

### CloakBrowser support

Another possible direction is adding a browser backend or integration layer for CloakBrowser.

This would be evaluated as an additional browser option, not assumed to be a replacement for the current browser implementation. Compatibility with the existing instrumentation, event collection, screenshots, navigation tracking, and persistent-session behavior would need to be tested first.

### Replaceable browser layer

As browser options grow, the browser integration may be separated further from the collection pipeline. The aim would be to let the collector work with different supported browser backends without tying the rest of `DataSet Generation` to one browser implementation.

This is an architectural direction to evaluate, not a confirmed redesign.

## Trajectory inspection and review

A separate tool for reviewing recorded sessions may be explored.

Possible capabilities include:

- Reading a session's `events.jsonl` file.
- Reconstructing the sequence of observations, actions, navigation events, and human decisions.
- Displaying screenshots alongside their corresponding observations.
- Showing the state before and after an action.
- Making it easier to inspect the path taken through a website.
- Recording reviewer notes and validation results separately from the original session.

The original collected events should remain unchanged. Review results, if implemented, should be stored separately so that raw collection data is preserved.

## Data validation and quality

Future work may focus on making collected demonstrations easier to evaluate and use.

Areas to investigate include:

- More consistent validation of event relationships.
- Detection of missing or incomplete observations.
- Better reporting of interrupted or partially recorded sessions.
- Review states for accurate, incorrect, or uncertain trajectories.
- Clear separation between recording accuracy, the quality of a human decision, and whether the task was completed.
- Tools for identifying sessions that need manual review.

These are possible quality improvements. Their final rules and data structures have not been settled.

## Annotation and collection workflow

The human-in-the-loop workflow may be refined as more sessions are collected and reviewed.

Possible areas include:

- More consistent annotation options.
- Optional reasons or notes attached to human decisions.
- Clearer distinction between task-level decisions and source-level relevance judgments.
- Better handling of skipped, blocked, incomplete, and completed tasks.
- Improvements to the collection panel based on actual use.

Changes should preserve the distinction between what the browser recorded and what the human later judged about that recording.

## Dataset organization and export

As the amount of collected data grows, additional dataset-management tools may become useful.

Possible directions include:

- Session indexing and metadata summaries.
- Filtering sessions by task status or annotation.
- Exporting selected and reviewed sessions.
- Preparing validated trajectories for downstream training workflows.
- Keeping raw recordings separate from processed or curated datasets.
- Tracking which transformations have been applied to a dataset.

The exact export formats and training-data schema remain open to future design and validation.

## Diagnostics and reliability

The collection process may gain more detailed diagnostics for investigating failures.

Potential areas include:

- Browser startup and shutdown reporting.
- Navigation and redirect diagnostics.
- Page lifecycle events.
- JavaScript errors and failed requests, where safely available.
- More explicit timeout and retry reporting.
- Better visibility into why an event or observation could not be recorded.

Diagnostics should avoid storing credentials, authentication tokens, private form values, or other sensitive browser data.

## How to read this page

This page is a record of possible development directions. It should not be used to infer release dates, guarantees, or a committed implementation order.

For the current behavior of `DataSet Generation`, use the architecture, component, workflow, and API reference sections of this documentation. Those sections describe the implementation that has been inspected and documented.
