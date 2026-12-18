# F6 MCP Server, Offline Mode and Validator Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Overview

Phase 1 lands both schema bumps (MCP tools 0.2.0, mix report 0.3.0) and the fixtures that the later phases test against, because F5 may bump the mix report in parallel. Phase 2 adds the report store and the service core: `analyze_files`, `get_report` and `set_reference` as plain Python functions over F4's code. Phase 3 is the validator. Phase 4 puts them behind the MCP server in the daemon, over streamable HTTP, with the `advice_rules` prompt, the scripted client test and MCP Inspector. Phase 5 adds the stdio shim. Phase 6 writes the docs, runs the full check and has the developer hold one advice conversation. The spec is F6 in `docs/IMPLEMENTATION.md` §3. The choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. Fixtures and table cases come before code. The service core and the validator are plain functions with no MCP in them, so they're tested directly. The MCP layer is a thin adapter, tested end to end with a real client.

**Time in Live:** none. Phase 6 needs about 20 minutes of the developer's time in Claude Code or Claude Desktop, with no Live. Phases 1–5 run without the developer.

### Overall Assessment

- **Complexity:** MEDIUM. The validator's rules and the shim's proxying carry the detail. The rest is glue over F4.
- **Risk:** MEDIUM. Claude Desktop's transport support and a parallel F5 schema bump are the two outside risks (see Risk Mitigation).

## Phase 1: Schema bumps and fixtures

### Goals

- MCP tools are at 0.2.0 and the mix report is at 0.3.0, with fixtures, and the generated code is regenerated (goals.md REQ-10, Decisions 2, 3 and 4).
- The fixture report and snapshot that Phases 3–5 test against exist.

### Approach

- **Fixtures first**, under `schemas/fixtures/{valid,invalid}/`:
  - `validate-suggestions-input`: a valid case with `value` set (absolute and relative), and a valid case with `finding_ids: []`. Move `empty-finding-ids.json` from `invalid` to `valid` and update `cases.json`. Keep `suggestion-without-finding-ids.json` invalid (the key stays required; only the list may be empty). Add invalid cases: `value` without `amount`, and `value.relative` not a boolean.
  - `validate-suggestions-output`: a valid case with `notes` (`range_unchecked`), and an invalid case with an unknown note code.
  - `analyze-files-input`: a valid case with `master_path`, `tempo` and `goal_targets`. Invalid cases: `tempo: 0`, and a goal target with an unknown `direction`.
  - `mix-report`: a valid report with `meta.goal_targets`, and an invalid one with a goal target missing `measure`.
- **Then the schemas:**
  - In `validate-suggestions-input`, add `value: {amount, unit, relative}` (all required inside it), and change `finding_ids` to `minItems: 0`. Describe both with "Added in 0.2.0".
  - In `validate-suggestions-output`, add `SuggestionResult.notes[]` of `{code: "range_unchecked", message}`. One code for now. The enum allows more later as a minor change.
  - In `analyze-files-input`, add `master_path`, `tempo` (`exclusiveMinimum: 0`) and `goal_targets`.
  - Define `GoalTarget` once in the mix report's `$defs` (`measure`, `track?` as a track name, `band_hz?` as the existing `Band`, `direction` enum, `target_value?`, `unit?`, `note?`). Add the optional `meta.goal_targets`. The MCP input `$ref`s it.
  - Set `schema_version` to 0.3.0 where the analyzer writes it (`report/build.py`'s `SCHEMA_VERSION` changes in Phase 2, not here, so Phase 1 is schema-only).
- Then `tools/codegen.sh`. `tools/codegen.sh --check` and `tests/contracts/run.sh` pass in Python, TS and C++.
- **Test fixtures** (in `analyzer/tests/fixtures/f6/`, not in `schemas/fixtures/`, since they're test inputs and not contract examples):
  - `snapshot.json`: three tracks (Kick, Bass, Drum Bus) plus Master, with devices that cover every validator rule: EQ Eight and Compressor (built-in, ranges in display units), a VST3 plug-in with 0 to 1 parameters, a quantized parameter, and two tracks that share a device name (for the ambiguous case).
  - `report.json`: a report against that snapshot with five findings (`f1`–`f5`) on known tracks, built from the F2 full fixture's findings. Its `snapshot_hash` matches `snapshot.json`.
  - A test checks that both validate against their schemas and that the hash matches.

### Testing

- The new fixtures pass, and the invalid ones fail at their pointers, in Python and TS through `tests/contracts/run.sh`.
- The existing analyzer tests, and the companion's build and tests with the regenerated TS types, still pass.

### Success Criteria

- [x] MCP tools 0.2.0 and mix report 0.3.0 are in place with fixtures, and the codegen drift check and `tests/contracts/run.sh` pass.
- [x] The F6 test snapshot and report exist, validate, and agree on the snapshot hash.

### Explicitly Deferred

- Writing 0.3.0 reports (Phase 2).
- The `docs/contracts/README.md` rows (Phase 6).

### Rationale

Schema changes touch generated code in three languages, and F5 may change the mix report too. Landing them first keeps the conflict window short.

### Risk

LOW to MEDIUM: a merge conflict in `generated/` if F5 lands a bump first (see Risk Mitigation).

---

## Phase 2: Report store and service core

### Goals

- `analyze_files`, `get_report` and `set_reference` work as plain functions, and reports survive a restart (REQ-3, REQ-4, REQ-5, REQ-9, Decisions 5, 6, 7).

### Approach

- **`mixcompanion/service/store.py`:** a `ReportStore(home: Path)` with `put(report, inputs, snapshot)`, `get(report_id) -> StoredReport`, `latest() -> StoredReport | None`. It writes `report.json`, `inputs.json` and `snapshot.json` under `home/reports/<id>/` (writing to a temp file and renaming it, so a crash never leaves half a file), and loads lazily from disk on a miss. `Inputs` is a frozen dataclass: paths, master path, snapshot path (if one was given), tempo, goal, goal targets, reference (path, section) and detail. `home` comes from `MIXCOMPANION_HOME` or `~/.mixcompanion`.
- **`mixcompanion/service/core.py`:** a `Service` that holds the store and the current reference.
  - `analyze_files(input: AnalyzeFilesInput) -> MixReport` refuses relative paths (Decision 7). It runs the same steps as `cli._analyze`: `read_set`, then `synthetic_snapshot` or `load_snapshot`, then `match_tracks`, then `build_report(detail="full")`. It adds `goal_targets` and, if a reference is set, `meta.reference`. It stores the full report and returns the summary. The CLI's `_analyze` is refactored to call the same helper, so the two can't drift.
  - `get_report(input) -> MixReport` returns the stored report with `detail` removed unless `detail=full`.
  - `set_reference(input) -> SetReferenceOutput` reads the file, cuts `section` (an error if it's outside the file or under 400 ms, since integrated loudness needs one block), measures it with the F4 measures, computes the loudness-match gain against `store.latest()` (Decision 5), and stores the reference in the service.
  - `build_report` gains optional `goal_targets` and `reference` arguments, and `SCHEMA_VERSION` becomes 0.3.0.
  - Errors: `AudioError`, `OfflineError` and `OSError` become a `ServiceError` with the same message. An unknown report id is a `ServiceError` too.

### Testing

- Store: put and get, get after a new `ReportStore` on the same folder (restart), an unknown id, and atomic writes (a leftover temp file is ignored).
- `analyze_files` on the F4 golden audio: the report validates against `analyze-files-output`, matches `mixcompanion analyze` on the same files (apart from `report_id` and `created_at`), and carries `goal` and `goal_targets`.
- `analyze_files` with `snapshot_path` set to the F6 fixture snapshot and files named after its tracks.
- `get_report` summary has no `detail`, and full has it.
- `set_reference`: output validates. The gain is 0 with no report, and equals mix loudness minus reference loudness after one. A section outside the file is an error. The next report has `meta.reference`.
- Error mapping: missing file, relative path, mismatched sample rates, unmatched snapshot track.
- The existing CLI tests still pass after the refactor.

### Success Criteria

- [x] The store passes its tests, including the restart case.
- [x] `analyze_files`, `get_report` and `set_reference` pass their tests, and their outputs validate against `schemas/mcp/v0`.
- [x] `mixcompanion analyze` and `analyze_files` share one code path, and the CLI tests pass.

### Explicitly Deferred

- The MCP layer (Phase 4).
- Reference-delta findings (F5).

### Rationale

Keeping the tool logic free of MCP makes it testable without a server, and F8's `listen` and F9's `remeasure` will call the same service.

### Risk

LOW.

---

## Phase 3: Validator

### Goals

- `validate_suggestions` checks each suggestion as in REQ-6 and REQ-7 and Decision 3, at 100% branch coverage.

### Approach

- **`mixcompanion/validator/`:** `validate(report: MixReport, snapshot: Snapshot, suggestions) -> ValidateSuggestionsOutput`. It's a pure function, with no store and no I/O.
- **Checks per suggestion**, all run and all reasons collected:
  1. `uncited` when `finding_ids` is empty. Otherwise `unknown_finding` for each ID not in `report.findings`.
  2. The track is resolved by name in the snapshot (case-sensitive, then case-insensitive). None gives `unknown_track`, and more than one gives `unknown_track` with the candidates in the message.
  3. When every cited, known finding is about other tracks (by `lom_id`, falling back to the name), the result is `wrong_track` with a message naming the findings' tracks. A master-track finding may be addressed on any track, since a mix-bus problem can be fixed on a source track.
  4. The device is resolved on the track. "Mixer" means the track's mixer. If it's not on the track but is on another track, the result is `wrong_track` naming that track. If it's on none, `device_not_found`.
  5. If `parameter` is given, it's looked up on the device (`parameter_not_found` if missing).
  6. The range check (Decision 3) runs only when there's a `value` and a resolved parameter. Unit parsing for `display` is a small table of the units Live's built-in devices show (dB, Hz, kHz, ms, s, %, ratio `: 1`). kHz is converted to Hz. Anything else is `range_unchecked`.
- Results come back in input order. `status` is `accepted` when `reasons` is empty, so a suggestion with only notes is still accepted.

### Testing

- One table in `analyzer/tests/unit/validator/test_cases.py`, each row being (name, suggestion, expected status, expected reason codes, expected note codes), run against the Phase 1 fixtures. Rows:
  - valid: built-in parameter in display units, in range
  - valid on "Mixer" volume, raw value
  - uncited, an unknown ID, and both a known and an unknown ID
  - unknown track, an ambiguous track, a case-insensitive match
  - a device on another track (`wrong_track`), a device on no track
  - findings all on other tracks, and a master-track finding addressed on a source track (accepted)
  - parameter not found
  - out of range absolute, out of range relative, at the exact bound (accepted)
  - quantized and off-step (rejected), quantized on a step (accepted)
  - plug-in 0 to 1 parameter given in dB (`range_unchecked`, accepted) and given raw out of range (rejected)
  - no `value` (`range_unchecked`)
  - several reasons on one suggestion
- A mixed batch keeps input order and indexes.
- Property test: the validator never raises on any suggestion that matches the input schema (hypothesis strategies built from the snapshot's names plus random strings).
- `pytest --cov=mixcompanion.validator --cov-branch` reports 100%.

### Success Criteria

- [x] Every table case passes, covering each reason code and the note.
- [x] The validator has 100% branch coverage.
- [x] The no-raise property test passes.

### Explicitly Deferred

- Checking that the change moves the finding in the right direction (that's F9's re-measure and F10's eval).
- Range tables for plug-ins (§6 Q13: plug-ins stay raw-only).

### Rationale

The validator is the hard rule of ADR-002, so it's built and tested on its own, against fixtures that don't depend on F5.

### Risk

MEDIUM: unit parsing of `display` strings is guesswork until checked against a real snapshot (F7). Anything it can't parse is reported unchecked, never rejected.

### Complexity

MEDIUM.

---

## Phase 4: Daemon and MCP server over HTTP

### Goals

- `mixcompanion serve` exposes the four tools and the `advice_rules` prompt over streamable HTTP on `127.0.0.1` (REQ-1, REQ-8, Decisions 1, 8, 10).
- The scripted MCP client test and MCP Inspector both pass.

### Approach

- `uv add mcp`, plus `THIRD_PARTY.md` rows for it and any new transitive package that `tools/check_third_party.py` asks for.
- **`mixcompanion/mcp_server/server.py`:** a FastMCP server built around one `Service`. Each tool:
  - takes the generated input model's fields, and exposes the `schemas/mcp/v0` input and output schemas to the client, overriding what FastMCP would infer if they differ (Decision 10)
  - runs the service call in a worker thread (`anyio.to_thread`), since the measures are CPU-bound
  - returns structured content (`model_dump(mode="json")`, with the same rules as `report_json`) plus a short text summary
  - turns `ServiceError` into a tool error with its message
- Tool descriptions say what each tool does, and `analyze_files` and `validate_suggestions` repeat the rule: validate every suggestion and show only accepted ones.
- **`advice_rules` prompt:** the text lives in `mcp_server/prompts/advice_rules.md`, so it can be reviewed and, in F10, evaluated. It covers: cite finding IDs; state the goal-to-feature mapping and send it as `goal_targets`; call `validate_suggestions` before showing anything; show only accepted suggestions; on a rejection, fix or drop the suggestion and validate again; never claim to have heard the audio; and say when a range wasn't checked.
- **Daemon:** `mixcompanion serve [--port N] [--home PATH]` runs uvicorn on `127.0.0.1` only. On start it writes `home/daemon.json` (port, pid, version) and removes it on a clean stop. If the lock names a live process that answers on its port, `serve` exits with a clear message. A stale lock is replaced. A `/health` route returns the version, for the shim.
- **Scripted client test** (`analyzer/tests/mcp/test_http.py`): starts the daemon on a free port in a subprocess with a temp home, connects with the SDK's streamable HTTP client, lists tools and prompts, calls all four tools on the golden audio and the F6 fixture snapshot, validates every output against its schema with `jsonschema`, and checks that an unknown report id gives a tool error, not a crash. To test the validator through MCP with findings, the test puts the Phase 1 fixture report into the temp home before starting the daemon.
- **Inspector:** `tools/inspect_mcp.sh` starts the daemon, runs `npx @modelcontextprotocol/inspector --cli` with `tools/list` and one `tools/call` per tool, and checks the exit codes. It runs locally. CI gets a job step only if `npx` is on the runner (it is on the Linux one, since the companion needs Node).

### Testing

- The scripted client test above.
- The Inspector script, run locally, with its output recorded in the phase outcome.
- Lock file: a second `serve` on the same home exits non-zero, and a stale lock is replaced.
- The server binds only to `127.0.0.1` (checked from the socket's address).

### Success Criteria

- [x] `mixcompanion serve` serves the four tools and the prompt over HTTP on `127.0.0.1`.
- [x] The scripted HTTP client test passes, with every output validating against its schema.
- [x] `tools/inspect_mcp.sh` passes locally.
- [x] The `mcp` dependency has its `THIRD_PARTY.md` rows and the checker passes.

### Explicitly Deferred

- The stdio shim (Phase 5).
- Probe and device listeners in the daemon (F7, F8).

### Rationale

HTTP is the daemon's own transport, so it's built and tested first. The shim in Phase 5 then only has to forward to something that already works.

### Risk

MEDIUM: FastMCP may infer its own schemas from function signatures. If it can't take the contract schemas as they are, the adapter registers tools through the SDK's low-level server instead, and that change is recorded here.

### Complexity

MEDIUM.

### Changes During Implementation

Found on 2026-12-14, while writing the RED tests. Approved by the developer with the GREEN review on 2026-12-14:

- **SDK version:** `mcp` is 2.3.0. FastMCP is now `MCPServer`, and it still builds tool schemas from function signatures. The server uses the SDK's low-level `Server` instead, the fallback this phase's Risk allows. The low-level server doesn't check tool arguments, so each tool checks them against its generated input model and returns a tool error when they don't fit.
- **Bundled schemas:** the 2.x client checks every result against the tool's output schema and refuses a `$ref` that doesn't resolve inside it. The contracts `$ref` across files, so `mixcompanion.contracts.bundle` makes each one self-contained.
  - Definitions from another file are named `<title>.<name>`, since mix-report and snapshot both define `Track`.
  - `tools/codegen.sh` writes the bundled files to `contracts/generated/bundled/`, where the drift check covers them, and the server serves them from there.
- **Dependencies:** `uvicorn`, `starlette` and `anyio` are imported directly, so they're direct dependencies with their own `THIRD_PARTY.md` rows, next to `mcp`. Imports use `mcp.types`, so `mcp-types` isn't a direct dependency.
- **Daemon signals:** uvicorn raises SIGTERM or SIGINT again after its graceful shutdown. The daemon turns that into a normal exit, so the lock is removed and a clean stop exits 0.
- **Coverage:** `[tool.coverage.run] patch = ["subprocess"]` measures the daemon the HTTP tests run in a subprocess.
- **Inspector:** v1 is deprecated (end of life 2027-01-01), so `tools/inspect_mcp.sh` pins 2.19.0. Its schema portability check warns about `type: ["number", "null"]` in the mix report. That's valid JSON Schema, which Claude accepts, so the contract stays as is. The CI `contracts` job, which has Node, runs the script.

---

## Phase 5: Stdio shim

### Goals

- `mixcompanion mcp` lets Claude Desktop, and any stdio client, use the daemon (REQ-2, Decision 1).

### Approach

- **Check first:** confirm from the current Claude Desktop and Claude Code docs how each adds a local MCP server (stdio command, local HTTP URL, or both). Record the answer in Decision 1. If Desktop takes a local HTTP URL, the shim is still built (Claude Code users and older clients need it) but the docs lead with HTTP.
- **`mixcompanion/mcp_server/shim.py`:** reads `home/daemon.json` and checks `/health`. If no daemon answers, it starts `mixcompanion serve` detached (its output going to `home/daemon.log`) and waits up to 10 s for `/health`. It then runs a stdio MCP server that forwards `tools/list`, `tools/call`, `prompts/list` and `prompts/get` to the daemon through the SDK's HTTP client session. Tool schemas, results and errors pass through unchanged. Before forwarding `analyze_files` or `set_reference`, it makes their path fields absolute against its own working folder (Decision 7). If the shim can't reach the daemon, it returns a tool error that says how to start it.
- A version mismatch between the shim and the daemon (from `/health`) logs a warning to stderr and continues.

### Testing

- Scripted client test over stdio (`analyzer/tests/mcp/test_stdio.py`): the SDK's stdio client launches `mixcompanion mcp` with a temp home. The same four tool calls and the prompt are checked as in Phase 4, and the outputs are compared to the HTTP results.
- The shim starts a daemon when none is running, and a second shim reuses it (one `daemon.json`, one process).
- A port taken by something that isn't the daemon gives a clear error, not a hang.
- A relative path sent through the shim resolves against the shim's working folder.

### Success Criteria

- [x] Claude Desktop's and Claude Code's current transport support is recorded in Decision 1.
- [x] The scripted stdio client test passes, and its results match the HTTP test's.
- [x] The shim starts, reuses and fails cleanly as tested.

### Explicitly Deferred

- Stopping the daemon when the last client leaves (it keeps running, which F7 and F8 need).
- An installer or a login item for the daemon (F12).

### Rationale

The shim is what makes the service reachable from Claude Desktop without giving up the long-running process that F7 and F8 need.

### Risk

MEDIUM: proxying through the SDK's client and server classes may not pass structured content or errors through unchanged. The stdio test compares outputs to the HTTP test's to catch that.

### Complexity

MEDIUM.

### Changes During Implementation

Approved by the developer with the RED and GREEN reviews on 2026-12-14 and 2026-12-15:

- **Lazy start and retry:** the shim finds or starts the daemon on the first request, not at launch, so the client's handshake is never held up. Each request gets its own short HTTP session. If connecting fails, the shim looks again, starting a daemon if none answers, and retries once, so a daemon that stopped is started again.
- **No daemon:** the tools and the prompt are still listed from the shim's own copy of the package (`tool_list()` and `prompt_list()`, now module-level in `server.py`), so the model can call a tool and show the user the error. Getting the prompt is an MCP error.
- **Paths:** `~` is expanded as well as relative paths made absolute (Decision 7).
- **`--port`:** only used to start a daemon. A running one is found by its lock, on any port. When two shims start daemons at once, the one whose daemon exits uses the one that won the lock.
- **Zombies:** the shim is the parent of a daemon it starts, so a background thread waits on it. A daemon that stops while the shim runs is reaped.
- **Coverage:** the `omit` pattern is anchored (`*/src/mixcompanion/contracts/generated/*`). The relative one stopped matching in a subprocess started in another folder.
- **Test helpers:** the daemon start helpers moved from `test_http.py` to `tests/mcp/support.py`, and `Conversation` also records the full tool listing and the prompt.

---

## Phase 6: Docs, final check and advice conversation

### Goals

- The docs in goals.md Documentation Requirements exist, every goals.md Success Criterion holds, and the developer has held one advice conversation.

### Approach

- Write `docs/mcp.md` (running the daemon, Claude Code and Claude Desktop configuration, the tools, the prompt, the reason and note codes, the range rule, and the store). Add the `docs/contracts/README.md` rows for MCP 0.2.0 and mix report 0.3.0. Add the `serve` and `mcp` commands to the analyzer README. Add dated F6 answers to `docs/IMPLEMENTATION.md` §6 Q6, Q8, Q9 and Q13, and a dated F6 note in §3. Link `docs/mcp.md` from `docs/README.md`.
- Run `check-md` on every changed Markdown file.
- Run the full local check list: analyzer pytest with coverage, ruff, pyright, `tests/contracts/run.sh`, `tools/codegen.sh --check`, `tools/check_third_party.py`, `tools/inspect_mcp.sh`, and the companion's build and tests.
- **Developer step (about 20 minutes, no Live):** add the shim to Claude Desktop (or Claude Code), use the `advice_rules` prompt, and ask for advice on a set of golden or exported stems with the F6 fixture snapshot. If F5 hasn't merged, use the fixture report loaded into the store instead. Record whether the model validated before presenting, and what it showed. A model that skips validation is a finding for §6 Q7 and F10, not a failure of F6, since enforcement in v1 is cooperative.

### Dependencies

- Phases 1–5. The developer's time for the conversation.

### Testing

- The full local check list above.

### Success Criteria

- [x] The docs are written and `check-md` passes on them.
- [x] Every goals.md Success Criterion holds when checked locally.
- [x] The developer's advice conversation is recorded in this phase's outcome. (Developer time.)

### Explicitly Deferred

- A green CI run (F1 Decision 15).
- An advice-quality baseline (F10).

### Outcome (2026-12-16)

- **Docs.** `docs/mcp.md` is new. `docs/contracts/README.md`, `docs/README.md`, the analyzer README and `docs/IMPLEMENTATION.md` (§3 F6, §6 Q6, Q7, Q8, Q9 and Q13) are updated. `check-md` passes on all of them.
- **Local checks, after the F5 merge:**
  - Analyzer: pytest 1325 passed, 1 skipped, 5 xfailed (F5's masking cases), coverage 99.42% against the 98.80% baseline. ruff, ruff format and pyright strict are clean.
  - Contracts and tools: `tests/contracts/run.sh` (Python, TypeScript, C++), `tools/codegen.sh --check`, `tools/check_third_party.py` and `tools/inspect_mcp.sh` pass.
  - Companion: build, typecheck, lint, the ES5 check and 236 tests pass.
- **Claude Code over HTTP.** `claude mcp add --transport http mixcompanion-http http://127.0.0.1:47801/mcp` connected. The URL needs no shim.
- **Claude Desktop isn't tried by hand.** The developer has no Claude Desktop install. Its config in `docs/mcp.md` follows its docs (Decision 1), and the shim it launches is the one Claude Code ran.
- **Advice conversation (Claude Code, through the shim):**
  - **Setup.** Claude Code launched `mixcompanion mcp`, which showed 4 tools and 1 prompt. The developer ran the `advice_rules` prompt (`/mcp__mixcompanion__advice_rules`) and asked about report `0f6a1b2c-…` (the F6 fixture loaded into the store): "the low end feels muddy and the drums don't punch through".
  - **Behaviour.** The model fetched the report and read the goal as measurable targets. It noted the mud target was already in `goal_targets` and asked the developer to confirm the punch targets. It called `validate_suggestions` with all three suggestions before showing any, and all three were accepted: Bass EQ Eight `1 Gain A` to −4 dB (`f1`), Kick mixer volume +2 dB (`f3`), and Drum Bus Glue Compressor `Threshold` to −8 dB (`f5`, `f2`). It showed only those three, each citing its findings, and reported the `range_unchecked` note on the Kick fader. It never claimed to have heard the mix, and it flagged the placeholder status and the Bass capture's dropped frames.
  - **Finding for F7 (§6 Q7).** No MCP tool shows the model the snapshot's devices and parameters. The model got them by reading `analyzer/tests/fixtures/f6/snapshot.json` from the repo, which only worked because Claude Code ran inside it. In Claude Desktop it would have to guess names and learn them from rejections. F7's `snapshot` tool should also serve a stored report's snapshot.
  - **Finding for F10.** On the unchecked fader range, the model added "+2 dB is well within the fader's travel", a claim the validator didn't check.
  - **Fixture data.** The model also noticed the fixture's illustrative values disagree: the Drum Bus summary copies the Kick's, and `f5`'s value isn't the summary's strength. That isn't a defect.

### Changes After the PR Opened (2026-12-17)

- **Windows deferred.** PR #7's Windows CI job failed in pyright on `signal.SIGKILL` in `test_stdio.py`. Checking why showed the daemon is POSIX-only: `os.kill(pid, 0)` terminates the process on Windows, and `start_new_session` doesn't detach there. By the developer's choice, `serve` and `mcp` now exit 1 on Windows with an error (`cli.DAEMON_SUPPORTED`), the daemon and shim tests skip there, and `docs/IMPLEMENTATION.md` §3 F6 records the fix, due before F12.

---

## Risk Mitigation

### Parallel mix report bump from F5

F5 will probably change findings or move band energies to `detail`, and bump the mix report while F6 does.

#### Mitigation

F6 lands its bump in Phase 1, and F6's change to the mix report is one optional field. Whichever branch merges second rebases, takes the next minor version, merges the schema JSON by hand (both are additive) and reruns `tools/codegen.sh`. It never hand-merges `generated/`. If F5 merges before Phase 1 starts, F6 rebases first.

#### F5 merge on 2026-12-16

F5 merged first (`9c52bfe`), and F6 merged `main` in (`e5be715`) rather than rebasing its 32 commits:

- **Versions.** F5 keeps mix report 0.3.0 (third-octave and region energies in `detail`, empty `summary.band_energies` by default). F6's `goal_targets` moved to 0.4.0, and the F6 fixtures and analyzer write 0.4.0.
- **`build_report`.** F5's signature (`gains_db`, `reference: ReferenceSummary`, `masking`) plus F6's `goal_targets`. F6's own `meta.reference` wiring is gone: F5's reference relation fills it.
- **The mix.** F5's rule, by the developer's choice: goals.md Decision 5 has the dated change. `report.mix.mix_audio` gives the service the same mix the report uses.
- **`set_reference`.** Built with F5's `set_reference_output`. A `section` is measured with the new `measure_reference_audio`.
- **Default report.** `report.build.summary_report` turns a stored full report into the default one (empty summary band energies, first 12 findings), so `analyze_files` matches `mixcompanion analyze` again.
- **Masking** stays off (`build_report`'s default). F5b owns it.

### Claude Desktop transport

Desktop's support for local servers may have changed since the docs were written.

#### Mitigation

Phase 5 checks first. The daemon (Phase 4) works whatever the answer, since Claude Code takes HTTP. Only the shim depends on it.

### FastMCP schema handling

FastMCP builds tool schemas from Python signatures, which may not match `schemas/mcp/v0` exactly (formats, `$ref`s, `additionalProperties`).

#### Mitigation

Tests compare the schemas the server exposes with the contract files. If FastMCP can't use them as they are, Phase 4 falls back to the SDK's low-level server, with the contract schemas registered directly.

### Empty findings until F5

With F5 unmerged, live reports have no findings, so the advice loop has nothing to cite.

#### Mitigation

The validator and the MCP tests use the Phase 1 fixture report. Phase 6's conversation uses it too if F5 hasn't merged, and records that it did.

## Decision Points

### After Phase 1

- If F5 has bumped the mix report in the meantime, rebase and renumber before Phase 2.

### After Phase 4

- If FastMCP couldn't use the contract schemas, record the switch to the low-level server here before Phase 5 builds on it.

### At the start of Phase 5

- If Claude Desktop no longer starts stdio servers, or now reaches local HTTP directly, update Decision 1 and decide whether the shim is still the main path.

## Notes

- The validator (Phase 3) only needs Phase 1, so Phases 2 and 3 can run in either order.
- Nothing in F6 talks to Live, so every phase but the last runs unattended.
