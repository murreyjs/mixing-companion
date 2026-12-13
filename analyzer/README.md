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

The golden tests in `tests/golden/` check every measurement against [generated audio](../tests/golden/README.md). The timing check is opt-in: `MIXCOMPANION_TIMING=1 uv run pytest`.

## Analyze audio files

`uv sync` installs the `mixcompanion` command. `analyze` measures audio files into a [mix report](../schemas/mix-report/v0/mix-report.schema.json), with no Live session needed:

```sh
uv run mixcompanion analyze FILE... [--snapshot PATH | --tempo BPM] [--master FILE]
                                    [--goal TEXT] [--detail {summary,full}]
                                    [--out PATH] [--snapshot-out PATH]
```

For example, from the repo root:

```sh
uv run --project analyzer mixcompanion analyze tests/golden/audio/*.wav --out report.json
```

| Option | Meaning |
| --- | --- |
| `FILE...` | The tracks to measure: WAV, AIFF or FLAC, mono or stereo, all at one sample rate. Files of different lengths are cut to the shortest. |
| `--snapshot PATH` | A Live snapshot to match the files to by track name. Without it, the analyzer makes one track per file. |
| `--tempo BPM` | The tempo when there's no snapshot (default 120). Not allowed with `--snapshot`. |
| `--master FILE` | The master (mix) file. |
| `--goal TEXT` | The mix goal, stored in the report as given. |
| `--detail full` | Also add each track's short-term loudness series. The default is `summary`. |
| `--out PATH` | Write the report here instead of stdout. |
| `--snapshot-out PATH` | Write the snapshot that was used, so a later run can pass it to `--snapshot`. |

The report is printed as indented JSON. Warnings (such as files cut by more than 10 ms) and errors go to stderr. Every measurement is marked `placeholder`, and `findings` stays empty until F5.

| Exit status | Meaning |
| --- | --- |
| 0 | The report was written. |
| 1 | The files or snapshot couldn't be analyzed: a file is missing or unreadable, has more than two channels, or has a different sample rate, or a file matches no snapshot track. |
| 2 | Usage error, such as a missing file argument or `--tempo` with `--snapshot`. |

What each measurement computes, and how files map to tracks, is in [docs/measurements.md](../docs/measurements.md).
