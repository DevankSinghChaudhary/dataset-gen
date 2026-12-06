# Installation

## Clone the repository

```bash
git clone https://github.com/DevankSinghChaudhary/dataset-gen.git
cd dataset-gen
```

## Install with uv (recommended)

The repository ships a `uv.lock` and uses the `uv_build` backend, so `uv` is
the natural workflow:

```bash
uv sync                 # create .venv and install DataSet Generation + dependencies
source .venv/bin/activate
uv run DataSet Generation      # would run the console script (see note below)
```

## Install with pip

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .        # editable install of DataSet Generation 0.1.1
```

!!! warning "The `dataset-gen` console script is declared but not implemented"
    `pyproject.toml` declares a console script `dataset-gen =
    "DataSet Generation:main"`, but `DataSet Generation/__init__.py` exports only `DataSet`
    and defines no `main`. The declared entry point therefore does not work in
    0.1.1. Use the Python API instead, exactly as the README does.

## Install the Chromium browser for Playwright

```bash
playwright install chromium
```

This is required once per machine; the package itself does not download
browsers.

## Authenticate Codex (topic/query generation)

The generation components authenticate through the Codex SDK. The simplest way
is to enter the `DataSet` context manager once:

```python
from DataSet Generation import DataSet

with DataSet(session_dir="./session", topic_limit=2, query_limit=2) as ds:
    ds.run()
```

On first use, `AuthCodex.authenticate()` opens the ChatGPT login page in your
browser and blocks until the login completes. You can also manage the state
directly:

```python
from DataSet Generation.auth import AuthCodex

auth = AuthCodex()
auth.authenticate()   # interactive login if no account is signed in
auth.models()        # dict of display_name -> model id
auth.logout()
```

## Configure the TinyFish API key (URL discovery)

```bash
cp .env.example .env
# then edit .env: TINYFISH_API=<your key>
```

`search_urls` reads `TINYFISH_API` through `load_dotenv()` and raises
`KeyError` if the variable is missing.

## Verify the installation

Import the package and print its public names:

```bash
python -c "import DataSet Generation; print(DataSet Generation.__all__)"
```

Expected output:

```text
['DataSet']
```

!!! note "This import touches Codex"
    Because the package `__init__` imports the generation machinery, the
    import itself performs a Codex model lookup (see
    [Requirements](requirements.md#authentication-and-credentials)).

## Verify the browser subsystem (no external services)

The repository contains a self-driving demo that exercises the full browser
loop against a local fixture page, no Codex or TinyFish credentials are used
by the session itself:

```bash
PYTHONPATH=src python src/test/collect_demo.py
```

This serves the bundled fixture site locally, runs a headless
self-driving session, and writes `src/DataSet Generation/sample_session/` with
`events.jsonl` and per-observation JPEGs. (The session needs no external
service, but the package import itself still requires the Codex setup , 
see the note above.) To record yourself browsing a real
site instead:

```bash
PYTHONPATH=src python src/test/collect_demo.py \
    --url https://example.com --out ./my_session --headless false
```

## Troubleshooting

| Symptom | Cause and fix |
| --- | --- |
| `ModuleNotFoundError: DataSet Generation` when running demo/tests | Run from the repository root with `PYTHONPATH=src`, or install the package. |
| `KeyError: 'TINYFISH_API'` | `.env` missing or the variable is not set; see above. |
| Codex login browser never opens | `AuthCodex.authenticate()` calls `webbrowser.open` on the login URL; copy the printed URL manually if the environment has no default browser. |
| `Executable doesn't exist ... chromium` | Run `playwright install chromium`. |
| Demo exits with `navigation_failed` | The start URL refused the connection or timed out (30 s default); check the URL and network. |
| Port already in use when running tests | The test suite binds an ephemeral port; this normally does not happen, if it does, another server is on the port the fixture picked, just re-run. |
| Screenshots appear but `events.jsonl` looks truncated after multiple URLs | Expected behavior of the default `DataSet` flow in 0.1.1; see [Limitations](../development/limitations.md). |
