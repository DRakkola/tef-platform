# TEF Platform API

Python 3.14 FastAPI modular monolith, managed with uv.

Run from `apps/api` with the gitignored `.env` configured:

```sh
uv sync --all-groups
uv run uvicorn app.main:app --reload --port 8000
uv run pytest
```

See [the workspace guide](../../README.md) and
[engineering instructions](../../AGENTS.md) for setup, infrastructure, and quality gates.
