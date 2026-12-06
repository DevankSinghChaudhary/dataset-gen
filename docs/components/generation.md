# Topic and query generation

`DataSet Generation.model` (with `DataSet Generation.auth` and `DataSet Generation.instructs`) , 
the generation half of the pipeline: authentication, topic generation,
query expansion, and the negative-list state that prevents repetition.

## Module surface

```python
from DataSet Generation.model import Generator, NoTopicError
from DataSet Generation.auth import AuthCodex
from DataSet Generation.instructs import topic_instruct, query_instruct
```

| Name | Kind | Purpose |
| --- | --- | --- |
| `Generator` | class | Codex-backed topic and query generation |
| `NoTopicError` | exception (`TypeError`) | Query generation attempted without topics |
| `AuthCodex` | class | Codex authentication and model listing |
| `topic_instruct / query_instruct` | functions | Instruction templates for the two actions |

## AuthCodex

```python
auth = AuthCodex()
auth.authenticate()          # ensure a signed-in Codex account
auth.models()               # {display_name: model_id} for non-hidden models
auth.logout()
```

`authenticate()` opens the ChatGPT login URL in the system browser when no
account is signed in, then blocks until the login flow completes. A
class-level flag ensures the "Already Authenticated" message prints once per
process rather than once per session.

!!! warning "Module import runs a model lookup"
    `model.py` instantiates `AuthCodex()` and calls `models()` at **import
    time** to pick a default model (`list(models().values())[0]`). Since the
    package `__init__` imports the API, this runs for *any* `import
    DataSet Generation...`. Two consequences: importing requires a working Codex
    setup, and an empty model list raises `IndexError` at import.

## Generator

```python
with Generator(model=None, web_search=False) as generator:   # model=None -> import-time default
    topics = generator.generate(action="topic", limit=10)
    queries = generator.generate(action="query", generated_topics=topics, limit=10)
```

- **Context manager** delegates to the underlying Codex instance.
- `web_search=True` sets the Codex config override `web_search="live"`
  (otherwise `"disabled"`). With it disabled, the constructor prints a
  five-second warning countdown before continuing.
- `model` defaults to the import-time selected default model id.

### `generate(...)`

```python
generate(
    action: Literal["topic", "query"],
    _query: str | None = None,          # optional custom user prompt
    limit: int = 10,                    # hard limit embedded in the instructions
    generated_topics: list | None = None,  # required for action="query"
)
```

**Topic mode** returns `list[str]`:

1. Read previously used topics from the negative-list state file.
2. Build `(BASE, DEV, QUERY)` instructions via `topic_instruct(topic_state=..., limit=...)`.
3. Start a Codex thread with those instructions; run the prompt with
   `output_schema` = the strict `topicsSchema`.
4. Validate the JSON response (`topics: list[str]`, `extra="forbid"`).
5. Merge the new topics into the negative list and persist it.
6. Return the new topics.

**Query mode** requires `generated_topics` and returns a list of
`{"topic": str, "queries": list[str]}` dicts, one entry per topic, one
Codex thread per topic, each validated against `queriesSchema`. A missing or
empty topic list raises `NoTopicError("Supply list of topics before running
queries agent")`.

!!! note "Unknown actions raise the wrong error"
    `generate` validates nothing beyond the two `if` branches; an unrecognized
    `action` falls through to the same `NoTopicError`, misleading, but
    accurate to document.

## Output schemas

Both schemas are `pydantic.BaseModel` classes with `extra="forbid"`:

```python
class topicsSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    topics: list[str] = Field(description="Generate varietry of topics, not single type")

class queriesSchema(BaseModel):
    model_config = ConfigDict(extra="forbid")
    queries: list[str] = Field(description="Generate Different Angles of same topic for research purpose")
```

Strictness matters: generator output that deviates from the schema in *any*
field fails validation loudly instead of polluting the pipeline.

## Negative-topic state

```text
state_path = src/DataSet Generation/session/negatives.json
contents:  {"alr_topics": ["...", ...]}
```

- Created on first topic generation; appended to on every run.
- Read once per `generate(action="topic")` and embedded verbatim in the
  developer instructions as "Previously Used Topics or Negative Topics",
  with rules to avoid not just exact duplicates but paraphrases, minor
  variations, and substantially overlapping research directions.
- The file lives **inside the package directory** (it is git-ignored via
  `src/DataSet Generation/session/`), which is unusual and worth knowing if you
  install the package rather than run from a checkout, see
  [Limitations](../development/limitations.md).

## Instruction design

`topic_instruct` and `query_instruct` return `(BASE_INSTRUCT, DEV_INSTRUCT,
QUERY)`, three roles per action:

- **BASE**, the general task framing and the balanced mixture to aim for
  (domains for topics; research dimensions for queries).
- **DEV**, the engine's rulebook: requirements, diversity rules, quality
  rules, the hard limit, and (for topics) the negative list with
  deduplication semantics.
- **QUERY**, the per-run prompt, embedding the topic (for query expansion)
  or the open-ended generation request.

The query instructions include their own "Negative Queries" section
(duplicate-intent avoidance within a run), mirroring the topic rules at the
query level.

## Dependencies

`Generator` imports `pydantic` (transitively provided by `openai-codex`)
and the Codex SDK (`Codex`, `CodexConfig`, thread API). There is no fallback
provider; generation is unavailable without Codex authentication.
