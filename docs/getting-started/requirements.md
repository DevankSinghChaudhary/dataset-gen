# Requirements

Check the requirements below before running DataSet Generation. Some dependencies are only needed for specific workflows.

## Python runtime

| Requirement | Where it comes from | Needed for |
| --- | --- | --- |
| Python **3.14 or newer** | `pyproject.toml` → `requires-python = ">=3.14"` | Installing and running DataSet Generation at all |

The `.python-version` file pins `3.14` for `uv`-managed development. This is a
strict floor: the package metadata refuses installation on older interpreters.

## Application dependencies

Declared in `pyproject.toml`, installed with the package:

| Dependency | Purpose in DataSet Generation |
| --- | --- |
| `playwright >= 1.65.3` | Browser lifecycle, instrumentation injection, CDP observation |
| `openai-codex >= 0.173.0` | Codex SDK used for topic/query generation and authentication |
| `tinyfish >= 0.11.1` | Client for the TinyFish search API used by URL discovery |
| `dotenv >= 0.9.9` | Loads `.env` for the `TINYFISH_API` key |
| `questionary >= 2.1.1` | Declared but not referenced by any module in 0.1.1 |

!!! note "Two implicit dependencies"
    `DataSet Generation.model` imports `pydantic` for output schemas, but `pydantic`
    is **not** declared in `pyproject.toml`, it arrives transitively through
    `openai-codex`. Similarly, `questionary` is declared but unused. See
    [Limitations](../development/limitations.md).

## Chromium browser

Playwright drives a real Chromium. After installing the package, the browser
binaries must be installed once per machine:

```bash
playwright install chromium
```

Sessions default to a **visible** window (`headless=False`); headless mode is
used by the test suite and the self-driving demo fixture.

## Authentication and credentials

Two separate credentials are involved in the full pipeline:

### OpenAI Codex (topic/query generation)

The `Generator` and `AuthCodex` components use the Codex SDK. Authentication
is interactive, `DataSet.__enter__` calls `AuthCodex.authenticate()`, which
opens the ChatGPT login URL in your browser when no account is signed in.
There is no API-key file for this step.

!!! warning "Import-time Codex dependency"
    `DataSet Generation/model/model.py` performs a Codex model lookup at *module
    import time* (it selects a default model from your account). Because the
    top-level package `__init__` imports the API module, **importing any part
    of `DataSet Generation`, including `DataSet Generation.browser`, requires a working
    Codex installation**. Keep this in mind for browser-only use.

### TinyFish (URL discovery)

URL discovery reads the key `TINYFISH_API` from the environment (via
`load_dotenv()`). Copy `.env.example` to `.env` and fill in the key:

```bash
cp .env.example .env
echo 'TINYFISH_API=your_key_here' > .env
```

The browser subsystem does not read this key; only `search_urls` does.

## System expectations

- A desktop environment for human-controlled sessions (a visible Chromium
  window must be usable by a person).
- Network access to the sites you intend to collect from, to the Codex
  service, and to the TinyFish API when running the full pipeline.
- Write access to the working directory: the default persistent browser
  profile lives at `data/browser-profile/`, and recorded sessions are written
  where you point the recorder (default `./session`).
