# MCP service (F6)

The analyzer's MCP service lets Claude Code or Claude Desktop measure a set of stems, read the mix report, set a reference and check its own suggestions before showing them. The model never hears the audio (ADR-002). It works from the report's measurements and findings, and every suggestion it shows must have passed `validate_suggestions`.

F6 is offline mode: the model works from audio files and an optional snapshot file, with no Live session. The tools that need Live (`snapshot`, `listen`, `remeasure`) come with F7 to F9. The choices behind this page are the Decisions in the F6 [goals.md](../kb/feature/murreyjs/f6-mcp-service/goals.md).

## How it runs

One long-running daemon per user, `mixcompanion serve`, runs the MCP server over streamable HTTP at `http://127.0.0.1:47801/mcp`. It listens on localhost only and refuses requests whose `Host` or `Origin` header isn't local. Later features add the probe server (F3) and the device link (F7) to the same process, so they share the store.

Claude Desktop starts local MCP servers only as stdio processes, so it launches the stdio shim, `mixcompanion mcp`. The shim finds the daemon, or starts one in the background, and forwards each request to it. Claude Code can use the HTTP URL directly, or the shim.

```mermaid
flowchart LR
  desktop[Claude Desktop] -- stdio --> shim[mixcompanion mcp]
  code[Claude Code] -- HTTP --> daemon
  shim -- HTTP --> daemon[mixcompanion serve<br>127.0.0.1:47801]
  daemon --> store[(~/.mixcompanion)]
```

**macOS and Linux only for now.** On Windows, `serve` and `mcp` exit with an error. The daemon's process handling is POSIX-only, and IMPLEMENTATION.md §3 F6 records the fix that's due before F12. `mixcompanion analyze` works on Windows.

*Update, Dec 18, 2026:* Claude Code is the only supported client (IMPLEMENTATION.md §3 re-plan). The Claude Desktop setup below still works but is no longer tested, and the Windows fix is no longer due. F6d adds investigation tools and measurement IDs ([ADR-008](ADR.md#adr-008-claude-investigates-on-demand)).

Both commands come from `uv sync` in `analyzer/`. From the repo root, run them as `uv run --project analyzer mixcompanion …`.

| Command | What it does |
| --- | --- |
| `mixcompanion serve [--port N] [--home PATH]` | Runs the daemon until it's stopped (Ctrl-C or SIGTERM). `--port 0` picks a free port. |
| `mixcompanion mcp [--port N] [--home PATH]` | MCP over stdin and stdout, forwarded to the daemon for `--home`. Starts the daemon on `--port` if none is running. |

- **Home folder.** `--home` defaults to `$MIXCOMPANION_HOME`, or `~/.mixcompanion`. The daemon and the shim must use the same one.
- **Lock file.** While the daemon runs, `<home>/daemon.json` records its port, pid and version. A second daemon on the same home refuses to start. A stale lock, left by a crash, is replaced.
- **`serve` exit status.** It exits 1 if it can't start: a daemon is already running for that home, or the port is taken.
- **Daemon started by the shim.** It runs detached, logs to `<home>/daemon.log`, and keeps running after the chat ends, so the next chat finds it. To stop it, `kill` the pid in `daemon.json`.
- **When the shim finds no daemon.** It looks for one on the first request, not at launch, so the client's handshake is never held up. If it can't reach or start a daemon within 10 seconds, the tools are still listed, and each call returns an error that says how to start the daemon.
- **`--port` and the shim.** The shim uses `--port` only to start a daemon. It finds a running daemon through its lock file, whatever its port.

## Connect a client

The snippets below use `uv run --project` with the repo's absolute path, so they work from any folder. Replace `/path/to/mixing-companion` with your checkout.

### Claude Desktop

Add the shim to `mcpServers` in `claude_desktop_config.json` (on macOS, `~/Library/Application Support/Claude/claude_desktop_config.json`), then restart Claude Desktop:

```json
{
  "mcpServers": {
    "mixcompanion": {
      "command": "uv",
      "args": ["run", "--project", "/path/to/mixing-companion/analyzer", "mixcompanion", "mcp"]
    }
  }
}
```

If Claude Desktop can't find `uv`, give its absolute path (`which uv`) as `command`. Claude Desktop's custom connectors can't reach `127.0.0.1`, since they're connected from Anthropic's cloud, so the shim is the only way in.

### Claude Code

Start the daemon in a terminal and add its URL:

```sh
uv run --project analyzer mixcompanion serve
claude mcp add --transport http mixcompanion http://127.0.0.1:47801/mcp
```

Or let Claude Code launch the shim, which starts the daemon itself:

```sh
claude mcp add --transport stdio mixcompanion -- \
  uv run --project /path/to/mixing-companion/analyzer mixcompanion mcp
```

`claude mcp list` shows whether it connected. Add `--scope project` to either command to write it to the repo's `.mcp.json` instead of your user settings.

### Paths

The daemon is shared by every client, so it has no useful working folder: it refuses relative paths. The shim makes the path fields (`paths`, `master_path`, `snapshot_path` and `path`) absolute against its own working folder and expands `~` before forwarding. Over HTTP, pass absolute paths. Files are only read. Nothing is written next to them.

## Tools

The four tools below are the ones in F6's "Done when". Their inputs and outputs are the [`schemas/mcp/v0`](../schemas/mcp/v0/) contracts, which the server shows to clients as is, and every output validates against its schema.

| Tool | Input | Output |
| --- | --- | --- |
| `analyze_files` | `paths[]` (one file per track), `snapshot_path?`, `master_path?`, `tempo?`, `goal?`, `goal_targets[]?` | The mix report's summary, with its `report_id` and findings. The report is stored. |
| `get_report` | `report_id`, `detail?` (`summary` or `full`) | A stored report. `full` adds per-track series. |
| `set_reference` | `path`, `section?` (start and end in seconds) | The reference's loudness, crest, width and band energies, and the gain that matches the latest mix's loudness to it |
| `validate_suggestions` | `report_id`, `suggestions[]` | Per suggestion: `accepted` or `rejected`, with reasons and notes |

- **`analyze_files`** measures files as `mixcompanion analyze` does, through the same code: tracks match a snapshot by name, or there's one track per file. Findings come from F5's rules ([findings.md](findings.md)). Masking is off in reports until F5b fixes it.
- **`goal_targets`** is the goal as measurable targets, once the user agrees on them (§6 Q8). The report records it in `meta.goal_targets`. F6 stores it and doesn't score against it. F9 and F10 do.
- **`set_reference`** measures a reference file with the F4 measures. The loudness-match gain is the mix's integrated loudness minus the reference's. "The mix" is the one F5's reference comparison uses: the latest report's master track, or else every track summed. So the gain equals the one the next report on the same files records in `meta.reference`. With no report yet, the gain is 0 and the text says the match is pending. Later reports compare the mix to the reference and record it in `meta.reference`.
- **Errors.** Bad arguments, a missing file or an unknown `report_id` come back as a tool error with a message the model can show. The daemon doesn't crash.
- **One call at a time.** Calls run one at a time in a worker thread, since the measures are CPU-bound.

## The `advice_rules` prompt

The server serves one prompt, `advice_rules` ([source](../analyzer/src/mixcompanion/mcp_server/prompts/advice_rules.md)). It tells the model to:

- work only from the report, and never say it heard the mix
- cite at least one finding ID in every suggestion
- say how it reads the user's goal as measurable targets, and send what the user agrees to as `goal_targets`
- call `validate_suggestions` before showing anything, show only accepted suggestions, and fix or drop rejected ones
- say so when a result has a `range_unchecked` note

The server's instructions and the tool descriptions repeat the validation rule, so a client that doesn't load the prompt still sees it. Enforcement is cooperative in v1: nothing stops the model from writing advice without validating it (§6 Q7).

## The validator

`validate_suggestions` checks each suggestion against the report it cites and the snapshot that report was measured with ([`validator/rules.py`](../analyzer/src/mixcompanion/validator/rules.py), ADR-002). It's a pure function. Every check runs, and every reason is reported, not just the first.

| Reason code | When |
| --- | --- |
| `uncited` | `finding_ids` is empty. |
| `unknown_finding` | A cited ID isn't in the report. One reason per ID. |
| `unknown_track` | No track has the name, or more than one does. |
| `wrong_track` | Every cited, known finding is about other tracks, or the device is only on other tracks. A finding about the master track may be addressed on any track. |
| `device_not_found` | The device isn't on the track, or is on it twice. |
| `parameter_not_found` | The named parameter isn't on the device. |
| `out_of_range` | The value, or the current value plus a relative change, is outside the parameter's range, or a quantized parameter's value isn't a whole step. |

| Note code | When |
| --- | --- |
| `range_unchecked` | The value's range can't be known, so it wasn't checked. Added only when the track, device and any named parameter were all found. The model should tell the user. |

- **Names.** Names match case-sensitively first, then case-insensitively.
- **The Mixer.** The device name `Mixer` is the track's mixer, with `Volume` and `Pan` as short names for its parameters. Level and pan moves can then be checked against a snapshot with no devices.
- **A suggestion's `value`.** `{amount, unit, relative}`: `relative: true` changes the parameter by `amount`, `false` sets it to `amount`. It's optional, for changes with no number such as bypassing a device.

### The range rule

The range is checked only when its unit is known (§6 Q13):

- `unit: "raw"`: the value is in the scale of the snapshot parameter's `value`, `min` and `max`, so it's always checked.
- A built-in device's parameter whose `display` ends in the value's unit and shows the same number as the raw `value`, within the display's rounding: `min` and `max` are then in that unit too. EQ Eight's gain (`0.0 dB`, value 0) is checked in dB. The mixer's volume (`-4.1 dB`, value 0.7) isn't, so it needs a raw value.
- Plug-in parameters are often 0 to 1 whatever they control (ADR-004), so they're checked only in raw units.

Anything else gets a `range_unchecked` note instead of a range check.

## The store

Reports live under `<home>/reports/<report_id>/`. They survive a daemon restart, and nothing is deleted automatically in v1.

| File | Holds |
| --- | --- |
| `report.json` | The report with full detail. Written last, so a report is there only once all its files are. |
| `inputs.json` | What it was measured from, so F9's `remeasure` can re-run it |
| `snapshot.json` | The snapshot it was measured with, which the validator checks suggestions against |
| `mix.json` | The mix's integrated loudness, which `set_reference` matches the reference to |

### Trying it with the fixture report

Stems analyzed without a snapshot get a synthetic one with no devices, so the validator can only accept changes on the `Mixer`. To try the advice loop with devices, load the F6 test fixture (a snapshot with devices and a report with five findings) into your store. It must run in `analyzer/`, where uv finds the analyzer's environment and Python finds the `tests` package:

```sh
cd /path/to/mixing-companion/analyzer && uv run python -c 'from mixcompanion.service.store import default_home; from tests.mcp.support import store_f6_fixture; print(store_f6_fixture(default_home()))'
```

It prints the report id (`0f6a1b2c-3d4e-4f5a-8b6c-7d8e9f0a1b2c`). Ask the model to get that report and suggest changes. The fixture has four tracks: Drum Bus (Glue Compressor), Kick (EQ Eight, Pro-Q 3), Bass (EQ Eight, Compressor) and Master (Limiter). Its findings are `f1` masking between Kick and Bass at 60 to 120 Hz, `f2` crest on Master, `f3` loudness on Kick, `f4` spectral balance on Bass at 200 to 400 Hz, and `f5` transients on Drum Bus.

## Testing

- `analyzer/tests/mcp/` drives the server with the SDK's client, over HTTP and through the shim, and validates every output against its schema.
- [`tools/inspect_mcp.sh`](../tools/inspect_mcp.sh) runs MCP Inspector's CLI against a daemon on a temp home and calls every tool and the prompt. It needs Node.
