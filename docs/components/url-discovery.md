# URL discovery

`DataSet Generation.urls`, the single function that turns a query into candidate
URLs. The entire module is deliberately small; this page documents its exact
behavior and what it does *not* do.

## `search_urls`

```python
from DataSet Generation.urls import search_urls

search_urls(query: str) -> list[str]
```

Implementation, in full effect:

1. `load_dotenv()` runs at **module import** (the only side effect), so a
   `.env` next to the working directory populates the process environment.
2. The TinyFish client is constructed with `api_key=os.environ["TINYFISH_API"]` , 
   a missing variable raises `KeyError` immediately, with no default or
   fallback.
3. One search request is issued:

   ```python
   client.search.query(query=query, domain_type="research_paper")
   ```

4. The response is mapped to URLs, keeping only truthy, non-blank values:
   `[r.url for r in response.results if r.url and r.url.strip()]`.
5. Deduplication preserves first-seen order: `list(dict.fromkeys(urls))`.

The `domain_type="research_paper"` filter is **hardcoded** in 0.1.1, there
is no parameter to steer discovery toward other content types.

## Where it sits in the pipeline

```mermaid
flowchart LR
    Q["Queries from Generator"] --> U["search_urls(query)<br/>TinyFish API"] --> D["deduplicated URL list"]
    D --> DS["DataSet.run()<br/>attaches tq['urls']"]
    DS --> BL["browser_loop(url) per URL"]
```

See [Data flow](../architecture/data-flow.md#generation-flow) for how the
result is (over)written per query in the current `DataSet` orchestration.

## What it does not do

There is no URL *validation* beyond the non-empty filter, no scheme
checking, no domain filtering, no robots or reachability probing, and no
cross-query deduplication. Two queries returning the same URL produce that
URL twice across sessions; dedup happens only within one query's results.
Whether a URL is reachable is first tested by the browser session itself , 
a connection-refused start URL ends that session with
`navigation_failed` (see [First session](../getting-started/first-session.md)).

## Configuration

| Item | Value |
| --- | --- |
| Environment variable | `TINYFISH_API` (required) |
| Loaded by | `dotenv` at import of `DataSet Generation.urls` |
| Typical file | `.env` in the working directory, created from `.env.example` |

## Testing

The repository has no unit test for `search_urls`, it requires live
credentials. (`src/test/url.py` holds a *sample payload* fixture, a topic
and its expanded queries used as generator output reference, not a test.)
The function's behavior is verified transitively through manual runs of the
full pipeline.
