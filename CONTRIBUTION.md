# Contributing to dataset_gen

Thank you for your interest in contributing to `dataset_gen`.

`dataset_gen` is a data-generation and collection system designed to build datasets for browser-navigation decision models using human-in-the-loop (HITL) workflows.

The project currently follows this pipeline:

```text
Topics → Queries → Human-in-the-Loop (HITL)
```

Contributions should prioritize correctness, data quality, reliability, and useful human supervision over unnecessary abstraction or cosmetic complexity.

## Project Principles

### 1. Data quality comes first

The primary objective is to collect meaningful, structured, and reliable data.

A feature should improve at least one of the following:

- Quality of generated topics and queries.
- Quality and diversity of collected browser observations.
- Accuracy of recorded human interactions.
- Consistency of human annotations and decisions.
- Usability of the resulting dataset for training and evaluation.

More collected data does not automatically mean better data.

### 2. Human decisions must remain explicit

HITL is a core part of the project.

The system should distinguish between:

- What happened in the browser.
- What the human explicitly decided.
- Why the human made that decision, when provided.
- What information was available when the decision was made.

Do not treat browser interactions as explicit human judgments.

### 3. Preserve raw data

Raw browser events and observations should remain separate from human annotations and processed training examples.

The collection pipeline should preserve enough information to allow future extraction and transformation without requiring another collection session.

Avoid destructive transformations of raw collected data.

### 4. Keep the implementation functional

Prefer straightforward, maintainable implementations over unnecessary abstractions.

- Avoid adding dependencies without a clear reason.
- Avoid introducing complexity without a practical benefit.
- Keep components modular where their responsibilities genuinely differ.
- Do not add features merely for the sake of extensibility.
- Preserve existing working functionality when making changes.

## Project Structure

The current conceptual workflow consists of three stages:

### Topic generation

Generates research topics that can serve as starting points for data collection.

Topics should be sufficiently diverse, meaningful, and suitable for research.

### Query generation

Expands topics into focused search queries.

Queries should explore different aspects of a topic rather than repeatedly asking the same question with different wording.

### Human-in-the-loop collection

Allows a human to interact with browser pages while the system records relevant observations, interactions, and decisions.

The collection process should preserve the relationship between browser actions, observations, and human annotations.

## Contribution Guidelines

### Before making changes

1. Understand the existing implementation before modifying it.
2. Identify the component responsible for the functionality you want to change.
3. Check whether the required functionality already exists.
4. Consider how your changes affect the collected data and existing workflows.

Avoid rewriting working components without a concrete reason.

### Code contributions

- Write clear and readable code.
- Use descriptive names for functions, variables, and classes.
- Keep functions focused on their intended responsibilities.
- Handle expected failures explicitly.
- Avoid silently discarding important collection data.
- Keep configuration separate from implementation where appropriate.
- Do not introduce hardcoded credentials, API keys, or personal information.

### Data collection contributions

Changes to the collector should be especially careful about data integrity.

- Preserve event ordering.
- Maintain references between observations and actions.
- Distinguish browser events from panel events and human decisions.
- Avoid recording sensitive information.
- Keep raw collection data distinct from processed examples.
- Ensure that incomplete or interrupted sessions are represented accurately.

### Human annotation contributions

Human annotations should be structured and interpretable.

When introducing new annotation options:

- Give each option a clear and distinct meaning.
- Avoid combining multiple independent judgments into one option.
- Distinguish an explicit selection from an unselected alternative.
- Support optional explanations where useful.
- Prefer standardized labels or reason codes over relying exclusively on free-text notes.

Changes to annotation formats should consider compatibility with previously collected data.

## Testing

Before submitting a contribution, verify the affected functionality.

Depending on the change, testing may include:

- Topic generation.
- Query generation and expansion.
- Browser initialization and navigation.
- Interaction recording.
- Observation capture.
- Human annotation and task decisions.
- JSONL serialization and data integrity.
- Privacy filtering.
- Handling of browser errors and interrupted sessions.

Do not claim that a feature or test works unless it has actually been tested.

For changes to the collection pipeline, an end-to-end test is preferred whenever practical.

## Pull Requests

When submitting a pull request, include:

1. **What changed:** A concise description of the implementation.
2. **Why:** The problem being addressed.
3. **Testing:** What you tested and the results.
4. **Data impact:** Whether the change modifies event formats, annotations, observations, or generated data.
5. **Compatibility:** Any migration requirements or impact on existing datasets.

Keep contributions focused. Unrelated changes should be submitted separately.

## Data and Privacy

Collected browser data may contain personal or sensitive information.

Contributors must take care not to expose:

- Passwords and authentication credentials.
- API keys, access tokens, and session identifiers.
- Personal information.
- Sensitive form inputs.
- Other private information captured during browser interaction.

Do not commit raw browser sessions, credentials, private datasets, or other sensitive collection artifacts to the repository.

## Final Note

`dataset_gen` is intended to produce useful training data, not merely large quantities of browser logs.

Every contribution should ultimately help improve the quality, reliability, or usefulness of that data.

---
**THANK YOU**
