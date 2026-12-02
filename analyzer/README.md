# mixcompanion analyzer

Python analyzer and MCP service for the AI Mixing Companion. Python 3.12+, managed with [uv](https://docs.astral.sh/uv/).

## Build and test

Run from `analyzer/`:

```sh
uv sync                    # create .venv and install dev tools
uv run pytest              # tests, fails under 50% coverage
uv run ruff check          # lint
uv run ruff format --check # formatting
uv run pyright             # type check (strict)
```
