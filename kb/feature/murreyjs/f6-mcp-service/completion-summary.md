# F6 MCP Server, Offline Mode and Validator Completion Summary

**Branch:** `murreyjs/f6-mcp-service`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-16<br>
**Author:** Joseph Murrey

---

## Overview

F6 puts the analyzer behind an MCP server, so Claude Code and Claude Desktop can analyze stems, read the report, propose changes and have each change checked before it's shown. It's the project's first advice loop. ADR-002 requires every suggestion to cite a finding and pass the validator, and F6 is where that rule is enforced. In v1 the enforcement is cooperative (§6 Q7): a `validate_suggestions` tool, an `advice_rules` prompt, and tool descriptions that tell the model to show only validated suggestions.

F6 also settles the service's process model (§6 Q6) for the features after it. One long-running daemon, `mixcompanion serve`, serves MCP over streamable HTTP on `127.0.0.1:47801`. Later it will also host the probe server (F3) and the device link (F7). A thin stdio shim, `mixcompanion mcp`, is what Claude Desktop launches. It starts the daemon if none answers and forwards to it. Reports are stored on disk with their inputs and snapshot, so they survive a restart and F9's `remeasure` can re-run them.

The spec is F6 in `docs/IMPLEMENTATION.md` §3, the MCP tool table in §4.4, the "Validator" row of §5, and §6 Q6–Q9 and Q13. The choices left open are recorded as Decisions 1–10 in [goals.md](goals.md). The developer approved them on 2026-12-14, and changes found later (Phases 2–5 and the F5 merge) are recorded there and in [plan.md](plan.md) with their dates. F5 merged to `main` first, and F6 merged `main` in (`e5be715`) rather than rebasing. So F6's `goal_targets` moved to mix report 0.4.0, and the service uses F5's mix, reference relation and default-report trimming. There are no related GitHub issues.

## What Changed

### High-Level Summary

- Bumped MCP tools to 0.2.0 and the mix report to 0.4.0, both additive. Fixtures came first, then `tools/codegen.sh`.
  - `validate_suggestions` input gains an optional structured `value` and allows empty `finding_ids`, and its output gains `notes`.
  - `analyze_files` input gains `master_path`, `tempo` and `goal_targets`.
  - The mix report gains optional `meta.goal_targets`.
- Added the service core (`service/core.py`): `analyze_files`, `get_report` and `set_reference` as plain functions over F4's and F5's code. `mixcompanion analyze` now runs through the same path.
- Added the report store (`service/store.py`): each report is kept in memory and under `$MIXCOMPANION_HOME/reports/<id>/` with its inputs, snapshot and mix loudness.
- Added the validator (`validator/rules.py`) with seven reason codes and the `range_unchecked` note.
- Added the MCP server on the SDK's low-level `Server`, with the four tools and the `advice_rules` prompt, plus the daemon (`serve`) and the stdio shim (`mcp`).
- Added `mixcompanion.contracts.bundle`, which makes each MCP schema self-contained. `tools/codegen.sh` writes the bundled files, and the server serves them.
- Added `tools/inspect_mcp.sh` (MCP Inspector 2.19.0 in CLI mode against the daemon) and a CI step that runs it.
- Wrote `docs/mcp.md`, and updated the contracts, docs and analyzer READMEs and `docs/IMPLEMENTATION.md`.

### Detailed Changes

#### Contracts (`schemas/`)

- `mcp/v0`: `analyze-files-input`, `validate-suggestions-input` and `validate-suggestions-output` at 0.2.0. `finding_ids` lost its `minItems: 1`, so its two invalid fixtures became one valid one (Decision 3). New valid and invalid fixtures cover `value`, `notes`, `goal_targets`, `master_path` and `tempo`.
- `mix-report/v0`: `meta.goal_targets`, optional, at 0.4.0 (F5 kept 0.3.0). New valid and invalid fixtures.
- Regenerated the pydantic models, the TypeScript types and the bundled MCP schemas under `analyzer/src/mixcompanion/contracts/generated/bundled/`.

#### Service (`analyzer/src/mixcompanion/service/`)

- `core.py`: `analyze_files` reads the set with F4's `read_set`, matches it to a snapshot (synthetic or `snapshot_path`), builds the report with `goal_targets`, stores it with full detail, and returns the default report from F5's `summary_report`. `get_report` returns `summary` or `full`. `set_reference` measures a file or a `section` and sets the session's reference. Its gain is matched against the latest report's mix, using F5's mix rule (Decision 5). Audio and snapshot errors are raised as typed errors, which the server returns as tool errors.
- `store.py`: writes `report.json`, `inputs.json`, `snapshot.json` and `mix.json` per report, and reloads them at start (Decision 6). An unknown id is an error.

#### Validator (`analyzer/src/mixcompanion/validator/`)

- `rules.py`: checks each suggestion against the stored report and the snapshot it was measured with. The reason codes are `uncited`, `unknown_finding`, `unknown_track`, `wrong_track`, `device_not_found`, `parameter_not_found` and `out_of_range`. `wrong_track` also covers a suggestion whose cited findings are all about other tracks. Every reason is reported, not just the first.
- Names match case-sensitively first, then case-insensitively. More than one match is rejected with the candidates named.
- The `Mixer` pseudo-device covers volume and pan, with `Volume` and `Pan` as short names.
- The range is checked when `value.unit` is `raw`, or when the device is built-in, the unit matches the parameter's `display`, and the display number equals the raw value. A relative change checks `current + amount`. Quantized parameters must land on a whole step. In every other case the result gets a `range_unchecked` note, but only when the track, device and parameter were all found (Decision 3).

#### MCP server (`analyzer/src/mixcompanion/mcp_server/`)

- `server.py`: the SDK's low-level `Server` (`mcp` 2.3.0), because `MCPServer` (FastMCP) builds schemas from Python signatures. It lists the four tools with the bundled contract schemas, checks arguments against the generated input models, runs the CPU-bound calls in worker threads, and returns structured content that matches each output schema. `advice_rules` is served from `prompts/advice_rules.md`. `tool_list()` and `prompt_list()` are module-level so the shim can list them without a daemon.
- `daemon.py`: `mixcompanion serve` runs uvicorn on `127.0.0.1` (port 47801 by default), with a `/health` route. A lock file, `daemon.json`, records the port and pid, so only one daemon runs per user. A SIGTERM or SIGINT exits 0 and removes the lock.
- `shim.py`: `mixcompanion mcp` is a stdio server that finds or starts the daemon on the first request, not at launch. Each request opens its own short HTTP session, and a failed connection is retried once after looking for the daemon again. Before forwarding, it expands `~` and makes the path fields of `analyze_files` and `set_reference` absolute (Decision 7). With no daemon, it still lists the tools and prompt from its own package, and each call returns a tool error that says how to start the daemon. A daemon the shim started is reaped if it stops.
- `schemas.py`: loads the bundled schemas.

#### CLI and contracts code

- `cli.py`: `serve` and `mcp` subcommands. `analyze` now runs through `service.core`, so it shares one code path with `analyze_files`.
- `contracts/bundle.py`: inlines every cross-file `$ref` into `$defs` named `<title>.<name>`, since the mix report and the snapshot both define `Track`.
- `report/build.py`, `report/mix.py`, `relations/reference.py`: small changes from the F5 merge so the service can use F5's mix (`mix_audio`), reference (`measure_reference_audio`) and default report (`summary_report`), and so `build_report` takes `goal_targets`.

### New Files

- `analyzer/src/mixcompanion/service/` (`__init__.py`, `core.py`, `store.py`) - Service core and report store
- `analyzer/src/mixcompanion/validator/` (`__init__.py`, `rules.py`) - Suggestion validator
- `analyzer/src/mixcompanion/mcp_server/` (`server.py`, `daemon.py`, `shim.py`, `schemas.py`, `prompts/advice_rules.md`) - MCP server, daemon, stdio shim and the prompt
- `analyzer/src/mixcompanion/contracts/bundle.py` - Self-contained MCP schemas
- `analyzer/src/mixcompanion/contracts/generated/bundled/mcp/v0/*.schema.json` - Generated bundled schemas
- `analyzer/tests/fixtures/f6/report.json`, `snapshot.json` - Fixture report with findings and a snapshot with devices
- `analyzer/tests/mcp/` (`support.py`, `test_daemon.py`, `test_http.py`, `test_server.py`, `test_shim.py`, `test_stdio.py`) - MCP tests over both transports
- `analyzer/tests/unit/validator/` (`test_cases.py`, `test_properties.py`), `test_service_core.py`, `test_service_store.py`, `test_contract_bundle.py` and `test_f6_fixtures.py` under `analyzer/tests/unit/` - Unit tests
- `schemas/fixtures/...` - New MCP 0.2.0 and mix report 0.4.0 fixtures (listed under Contracts)
- `tools/inspect_mcp.sh` - MCP Inspector check against the daemon
- `docs/mcp.md` - Running the daemon, connecting clients, the tools, the prompt, the validator's codes and range rule, and the store

### Modified Files

- `schemas/mcp/v0/analyze-files-input.schema.json`, `validate-suggestions-input.schema.json`, `validate-suggestions-output.schema.json`, `schemas/mix-report/v0/mix-report.schema.json` - The schema bumps
- `analyzer/src/mixcompanion/contracts/generated/...`, `companion/src/contracts/generated/...` - Regenerated
- `analyzer/src/mixcompanion/cli.py` - `serve`, `mcp` (refused on Windows for now), and `analyze` through the service core
- `analyzer/src/mixcompanion/report/build.py`, `report/mix.py`, `relations/reference.py` - F5 merge integration and `goal_targets`
- `analyzer/pyproject.toml`, `analyzer/uv.lock` - `mcp`, `uvicorn`, `starlette` and `anyio`, the `serve` and `mcp` entry points, and coverage of subprocesses
- `THIRD_PARTY.md` - Rows for `mcp`, `uvicorn`, `starlette` and `anyio`
- `tools/codegen.sh` - Writes the bundled schemas, covered by the drift check
- `.github/workflows/ci.yml` - Runs `tools/inspect_mcp.sh` in the `contracts` job
- `analyzer/tests/unit/test_cli.py`, `test_report_build.py` - New cases
- `docs/IMPLEMENTATION.md` - Dated F6 note in §3, and F6 answers in §6 Q6, Q7, Q8, Q9 and Q13
- `docs/contracts/README.md`, `docs/README.md`, `analyzer/README.md` - MCP 0.2.0 and mix report 0.4.0 rows, the `docs/mcp.md` link, and the `serve` and `mcp` commands

### Deleted Files

- `schemas/fixtures/invalid/mcp/v0/validate-suggestions-input/empty-finding-ids.json` - Moved to `valid/`, since empty `finding_ids` is now allowed and comes back as `uncited`

## Key Implementation Details

### A daemon plus a stdio shim

Claude Desktop runs local MCP servers only as stdio processes, and its custom connectors can't reach `127.0.0.1` (checked in Phase 5, Decision 1). A stdio-only server would die with each chat and couldn't hold the probe and device connections that F7 and F8 need. So the daemon is the one process, and the shim only proxies. Claude Code can use either one. The shim starts the daemon lazily so the client's handshake is never held up, and it lists tools from its own package so a missing daemon shows up as a readable tool error, not a dead server.

### The low-level server and bundled schemas

`MCPServer` derives tool schemas from Python signatures, which wouldn't match `schemas/mcp/v0`. The low-level `Server` takes the contract schemas directly, so the model sees the same contract the tests check. The 2.x client checks every result against the output schema and refuses `$ref`s that leave the document, so `contracts.bundle` inlines them at codegen time. The bundled files are generated, and the drift check covers them.

### One code path for the CLI and the tool

`mixcompanion analyze` and `analyze_files` both go through `service.core`, and `analyze_files` returns the same default report the CLI prints (F5's `summary_report`). The store always keeps full detail, so `get_report(detail=full)` doesn't re-measure.

### The validator says when it can't check

Live reports raw `min`/`max`, and for plug-ins these are often 0 to 1 whatever the real range is. The validator checks a range only when it can tell the units agree. Otherwise it adds `range_unchecked` and doesn't guess. Every reason is reported, and the validator never raises: a property test feeds it arbitrary suggestions.

### Architecture Changes

- New packages: `mixcompanion.service` (core and store), `mixcompanion.validator` and `mixcompanion.mcp_server`.
- A long-running daemon with a lock file in `$MIXCOMPANION_HOME` (default `~/.mixcompanion`). F7 and F8 add the device link and probe server to it.
- MCP tools at 0.2.0 and the mix report at 0.4.0.

## Testing

### Test Coverage

Measured with `pytest --cov-branch` on 2026-12-16 (generated contract code is omitted, as in F2–F5):

- **Line (statement) coverage:** 99.42% (2,416 of 2,430 statements)
- **Branch coverage:** 97.4% (495 of 508 branches)
- **Combined:** 99.08% (target: the Level 1 baseline of 50%; F5 closed at 98.70% combined)

`validator/rules.py` is at 100% line and branch coverage, as §5 requires. Every F6 module is at 100% line coverage. Two F6 branches are partial: the daemon's exit path after uvicorn returns (`mcp_server/daemon.py:70`) and a loop exit in the store's reload (`service/store.py:180`). The other 14 missed lines and 11 partial branches are in F3's `capture/` modules and F2's `contracts/probe_frame.py`, as before.

### Test Strategy

- **Validator, table-driven:** one case per reason code, valid suggestions, several reasons on one suggestion, a mixed batch, the `Mixer` pseudo-device, and each range rule (known range, unknown range, relative change, quantized). A property test checks that the validator never raises and keeps input order.
- **Service core and store:** each tool against the F4 golden audio and the F6 fixtures, outputs checked against `schemas/mcp/v0`. The store reloads reports, inputs, snapshots and mix loudness after a restart. An unknown id is an error.
- **Scripted MCP client, two transports:** an SDK client lists the tools and the prompt and calls all four tools over HTTP against a daemon subprocess (`test_http.py`) and over stdio through the shim (`test_stdio.py`). Every output validates against its schema, and the stdio results equal the HTTP ones.
- **Process model:** the shim starts a daemon when none is running, a second shim reuses it, a port held by something else fails clearly, a stopped daemon is restarted, and relative and `~` paths resolve against the shim's folder. The daemon restart test checks that stored reports survive.
- **Contracts:** the F6 fixtures validate and agree on the snapshot hash. The bundled schemas are self-contained and equal to the originals once resolved.
- **MCP Inspector:** `tools/inspect_mcp.sh` calls each tool and gets the prompt against a daemon over HTTP.

### Test Results

- Analyzer pytest: 1327 passed, 1 skipped, 5 xfailed (F5's masking cases)
- `tests/contracts/run.sh` (Python, TypeScript, C++), `tools/codegen.sh --check`, `tools/check_third_party.py` and `tools/inspect_mcp.sh`: pass
- ruff, ruff format and pyright strict: clean
- Companion: build, typecheck, lint and 236 tests pass with the regenerated types
- New tests added: 115 test functions across the MCP, service, store, validator, bundle and fixture modules, more cases once parametrized (the validator table alone is one parametrized test)

## Documentation

### Structured API Documentation

- `service/core.py`, `service/store.py`, `validator/rules.py`, `mcp_server/server.py`, `daemon.py`, `shim.py` and `contracts/bundle.py` have module and function docstrings for the public functions.
- The four tool descriptions and the `advice_rules` prompt tell the model to validate before showing any suggestion.

### Implementation Documentation

- `docs/mcp.md` (new): the daemon, the shim, Claude Code and Claude Desktop configuration, the tools, the prompt, the reason and note codes, the range rule and the store.
- `docs/IMPLEMENTATION.md`: a dated F6 note in §3 and F6 answers in §6 Q6, Q7, Q8, Q9 and Q13.

### Source Comments

- The range rule, the shim's retry and reaping, and the daemon's signal handling have comments explaining why.

### Usage Documentation

- `analyzer/README.md`: the `serve` and `mcp` commands.
- `docs/contracts/README.md`: the MCP 0.2.0 and mix report 0.4.0 rows.

## Permanent Documentation Assessment

### Assessment Questions

- **Did we learn something valuable?** Yes. Claude Desktop runs local servers only over stdio, the 2.x SDK client refuses `$ref`s that leave the schema, and uvicorn re-raises the stop signal. All three are in `docs/mcp.md` or the code, and the transport check is in goals.md Decision 1.
- **Did we make an architectural decision that should be recorded?** Yes, the process model. It's recorded as the dated F6 answer to §6 Q6 in `docs/IMPLEMENTATION.md`, which is where this project records such decisions.
- **Did we discover a best practice?** No new one.
- **Is there technical debt to track?** Yes: no tool shows the model the snapshot's devices, and the daemon has no authentication. Both are recorded in `docs/IMPLEMENTATION.md` (§6 Q7 and F12).
- **Did we create implementation documentation that applies beyond this feature?** Yes, `docs/mcp.md`.

### Documentation Preserved

- `docs/mcp.md` (new), and the F6 answers in `docs/IMPLEMENTATION.md` §3 and §6 Q6, Q7, Q8, Q9 and Q13.

## Breaking Changes

None. Both schema bumps are additive minor versions. Allowing empty `finding_ids` loosens a constraint, which is a minor change for producers.

## Migration Guide

### For Users

1. Start the daemon with `mixcompanion serve`, or let the shim start it.
2. Add the server to Claude Code (`claude mcp add --transport http mixcompanion http://127.0.0.1:47801/mcp`, or the stdio shim) or to Claude Desktop's `claude_desktop_config.json`, as `docs/mcp.md` shows.

### For Developers

1. Run `uv sync` in `analyzer/` to pick up `mcp`, `uvicorn`, `starlette` and `anyio`.
2. Run `tools/codegen.sh` after any schema change. It also writes the bundled MCP schemas.

## Known Limitations

- **The daemon and shim don't run on Windows yet.** Its liveness check, `os.kill(pid, 0)`, terminates the process there, and `start_new_session` doesn't detach. `serve` and `mcp` exit 1 on Windows with an error, and their tests skip there. `docs/IMPLEMENTATION.md` §3 F6 records the fix, due before F12. Found by PR #7's Windows CI job.
- **No tool shows the snapshot's devices.** In the advice conversation the model read the fixture snapshot from the repo. In Claude Desktop it would have to guess names and learn them from rejections. F7's `snapshot` tool should also serve a stored report's snapshot (§6 Q7).
- **Enforcement is cooperative.** A model can skip `validate_suggestions` or add claims the validator doesn't check. In the conversation it added "+2 dB is well within the fader's travel" to an unchecked range. F10's eval owns this.
- **Claude Desktop wasn't tried by hand.** The developer has no install. Its config follows its docs, and the shim it launches is the one Claude Code ran.
- **No authentication on the daemon.** It's bound to `127.0.0.1` only, which is enough for one user. F12 revisits it.
- **Bus routing in the mix.** F5's mix counts a track that feeds a given bus twice. Real routing comes with F7 and F8.
- **Nothing is deleted from the store** in v1.

## Future Work

- `snapshot` (F7), `listen` (F8) and `remeasure` (F9) tools, which the store and the daemon are ready for.
- Scoring against `goal_targets` (F9, F10).
- Packaging and starting the daemon at login (F12).

## Performance Impact

- Tool calls run the same measures as `mixcompanion analyze`, in a worker thread, so the daemon stays responsive. No measure changed.
- The full analyzer test run takes about 6.5 minutes, most of it F5's fault suite.

## Related Issues

- None.

## Verification Steps

1. Checkout the branch: `git checkout murreyjs/f6-mcp-service`
2. Install: `cd analyzer && uv sync`
3. Run tests: `uv run pytest --cov-branch` (about 7 minutes), then `uv run ruff check . && uv run pyright`
4. Contracts: `tests/contracts/run.sh` and `tools/codegen.sh --check` from the repository root
5. MCP Inspector: `tools/inspect_mcp.sh` (needs Node)
6. Manual check: `claude mcp add --transport stdio mixcompanion -- uv run --project <repo>/analyzer mixcompanion mcp`, run `/mcp__mixcompanion__advice_rules`, and ask for advice on the F6 fixture report as `docs/mcp.md` describes
