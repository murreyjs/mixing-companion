# F6 MCP Server, Offline Mode and Validator Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-13

---

## Quick Summary

F6 puts the analyzer behind an MCP server so Claude Code and Claude Desktop can ask for a report on a set of stems. It adds four tools (`analyze_files`, `get_report`, `set_reference`, `validate_suggestions`), a report store, a validator that checks every suggestion against the report and the snapshot, and a prompt with the advice rules. It also settles the service's process model (§6 Q6): a long-running daemon, with a thin stdio shim for clients that start servers over stdio.

## Executive Summary

F6 gives the project its first advice loop. Until now the analyzer was a CLI. After F6 a model can analyze files, read the report, propose changes, and have each one checked before showing it. ADR-002 requires every suggestion to cite a finding and pass the validator, and F6 is where that rule is enforced. In v1 the enforcement is cooperative (§6 Q7): a tool plus a prompt that tells the model to show only validated suggestions.

F6 also builds the service skeleton that later features plug into. F7 adds the device's WebSocket link and the `snapshot` tool. F8 adds `listen`. F9 adds `remeasure`, which re-runs a stored report's inputs. So the process model and the report store are decided here, even though F6 itself only needs offline mode.

**Spec:** the goal, "Touches" and "Done when" of [F6 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f6-mcp-server-offline-mode-and-validator), the MCP tool table in §4.4, the "Validator" row of §5, and §6 Q6, Q7, Q8, Q9 and Q13. ADR-002 (with its Dec 1 note) defines what the validator rejects. This file doesn't repeat those. On any conflict, `docs/IMPLEMENTATION.md` wins.

**Usable:** the first real advice loop, with a hand-written or fixture snapshot. Findings come from F5, so until F5 merges the loop runs against fixture reports (see Dependencies).

## Risk and Complexity Assessment

**Overall Risk:** MEDIUM

- **Process model.** Claude Desktop starts local MCP servers over stdio, but probes (F3) and the companion device (F7) need a service that stays up between chats. Decision 1 resolves this with a daemon plus a stdio shim. The shim is new code that proxies MCP, and it must work in Claude Desktop, which CI can't test.
- **F5 isn't merged, or started.** With no findings, the validator can only be tested against fixture reports, and the live advice loop has nothing to cite. F5 may also bump the mix report schema while F6 does, so the two branches would both regenerate code (see Dependencies).
- **Parameter ranges (§6 Q13).** Live reports a raw `min`/`max` for each parameter, and for plug-ins these are often 0 to 1 whatever the real range is. The range check has to say when it can't check a value rather than guess.

**Overall Complexity:** MEDIUM

- Four tools, a validator, a store, a prompt, two schema bumps, and two entry points (daemon and shim). Each part is small. The proxy and the end-to-end tests over two transports carry most of the detail.

## Objectives

1. Meet the F6 "Done when" in §3.
2. Settle §6 Q6 (process model), Q8 (goal-to-feature mapping), Q9 (reference input, for v1) and Q13 (when the range check applies), so F7–F10 build on fixed answers.
3. Keep the store and the tool interfaces ready for F7's `snapshot`, F8's `listen` and F9's `remeasure`, without building those tools.

## Requirements

### Functional Requirements

- REQ-1: **Daemon.** `mixcompanion serve` runs the MCP server over streamable HTTP, bound to `127.0.0.1` only, on port 47801 by default (Decision 1). It's the one long-running process that later features add the probe server (F3's capture) and the device link (F7) to. A lock file in the data folder records its port and process id, so only one daemon runs per user.
- REQ-2: **Stdio shim.** `mixcompanion mcp` is the stdio MCP server for Claude Desktop (and any stdio client). It connects to the daemon over HTTP, starting the daemon first if none is running, and forwards tool lists, tool calls and prompts to it (Decision 1). Claude Code can use either the shim or the daemon's HTTP URL.
- REQ-3: **`analyze_files`.** Measures the given files into a mix report, reusing F4's `read_set`, `session/offline.py` (synthetic snapshot or `snapshot_path` matching) and `build_report`. It stores the report and returns its summary. The daemon takes absolute paths only; the shim makes relative ones absolute first (Decision 7). Input gains the optional `master_path`, `tempo` and `goal_targets` (Decision 4). Audio and snapshot errors come back as MCP tool errors with the F4 message, not as a crash.
- REQ-4: **`get_report`.** Returns a stored report by id: `summary` (the default, without per-track `detail`) or `full`. An unknown id is a tool error.
- REQ-5: **`set_reference`.** Measures a reference file (optionally a section of it) and returns its summary as in the schema: integrated loudness, loudness-match gain, crest, width and band energies. It becomes the session's current reference, and later reports record it in `meta.reference` (Decision 5).
- REQ-6: **`validate_suggestions`.** Checks each suggestion against the stored report and the snapshot it was measured with, and returns `accepted` or `rejected` with reasons per suggestion, in input order. It rejects (Decision 3):
  - `uncited`: no finding IDs
  - `unknown_finding`: an ID that isn't in the report
  - `unknown_track`: a track name that isn't in the snapshot
  - `wrong_track`: the device isn't on the named track but is on another one
  - `device_not_found`: the device isn't on any track
  - `parameter_not_found`: the parameter isn't on that device
  - `out_of_range`: a structured value outside the parameter's range, where the range is known
  - It also rejects a suggestion whose cited findings are all about other tracks. This uses the existing `wrong_track` code with a message that says so.
- REQ-7: **Unchecked ranges are reported.** When a suggestion's value can't be checked (no structured value, or a range Live doesn't report usefully), the result says so in a note rather than silently passing (Decision 3, §6 Q13).
- REQ-8: **Advice prompt.** An MCP prompt, `advice_rules`, carries the advice rules: cite finding IDs, call `validate_suggestions` before showing any suggestion and show only accepted ones, and show the goal-to-feature mapping assumed (as `goal_targets` when the report has them). Tool descriptions repeat the one rule that matters most: validate before presenting.
- REQ-9: **Report store.** Every report is stored with its inputs: paths, master path, snapshot (the object itself, not just its path), section, reference, goal and `goal_targets`. That lets F9's `remeasure` re-run an offline report and lets the validator check against the exact snapshot the report used (Decision 6).
- REQ-10: **Schema changes**, as minor bumps with fixtures first and then `tools/codegen.sh`, landed in Phase 1:
  - MCP tools 0.1.0 → 0.2.0: `validate_suggestions` input gains an optional structured `value` and lets `finding_ids` be empty, and output gains `notes`. `analyze_files` input gains `master_path`, `tempo` and `goal_targets` (Decisions 2, 3, 4).
  - Mix report 0.2.0 → 0.3.0: `meta.goal_targets`, optional (Decision 4).

### Non-Functional Requirements

- **Never writes to the Live set.** F6 has no device link at all. Nothing in F6 sends a command to Live (ADR-001, ADR-004).
- **The LLM never sees audio.** Tools return reports and summaries only, never samples or file contents (ADR-002).
- **Localhost only.** The daemon binds to `127.0.0.1` and refuses connections from elsewhere. It has no authentication in v1, which is acceptable for a local, single-user tool. F12 revisits it.
- **Report size.** `get_report(detail=summary)` returns the same summary `mixcompanion analyze` prints. The few-KB budget belongs to F5 and isn't made worse here.
- **Deterministic validator.** The same report, snapshot and suggestions always give the same results.
- New dependencies get `THIRD_PARTY.md` rows. pyright strict and ruff pass on all new code.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`. The validator has 100% branch coverage (§5: "100% of cases").
- **Validator, table-driven** (§5): one case per reason code, plus valid suggestions, several reasons on one suggestion, a mixed batch, the "Mixer" pseudo-device (Decision 3), and each range rule (known range, unknown range, relative change, quantized parameter). The cases run against fixture reports with findings and a fixture snapshot with devices, so they don't wait for F5.
- **Scripted MCP client test:** an MCP SDK client lists the tools and prompt, and calls each of the four tools end to end over both transports: HTTP straight to the daemon, and stdio through the shim. Audio comes from the F4 golden set. Every tool output validates against its `schemas/mcp/v0` output schema.
- **MCP Inspector:** a script runs the Inspector's CLI mode against the daemon and calls each tool. It runs locally. CI runs it if Node is available on the runner.
- **Store:** reports and their inputs survive a daemon restart, and an unknown id is an error.
- **Process model:** the shim starts a daemon when none is running, reuses a running one, and fails clearly when the port is taken by something else.
- Contract tests (`tests/contracts/run.sh`) and the codegen drift check pass after both schema bumps.

### Documentation Requirements

- `docs/mcp.md` (new): how to run the daemon and connect Claude Code and Claude Desktop (config snippets), the four tools, the prompt, the validator's reason codes and range rule, and where the store lives.
- `docs/contracts/README.md`: the MCP 0.2.0 and mix report 0.3.0 rows.
- `docs/IMPLEMENTATION.md`: dated F6 answers under §6 Q6, Q8, Q9 and Q13, and a dated F6 note in §3.
- Analyzer README: the `serve` and `mcp` commands.

## Success Criteria

- [ ] `analyze_files`, `get_report`, `set_reference` and `validate_suggestions` work from MCP Inspector and from the scripted MCP client test, over HTTP and through the stdio shim.
- [ ] The validator's table-driven tests pass, covering uncited suggestions, unknown finding IDs, unknown tracks, devices not on the named track, parameters not on the device, and out-of-range values where the range is known, at 100% branch coverage of the validator.
- [ ] The `advice_rules` prompt is served and tells the model to show only validated suggestions. The tool descriptions say the same.
- [ ] Reports and their inputs survive a daemon restart.
- [ ] `tests/contracts/run.sh` and the codegen drift check pass after the MCP 0.2.0 and mix report 0.3.0 bumps.
- [ ] analyzer pytest (coverage at or above the baseline), ruff, pyright and `tools/check_third_party.py` pass, and the companion's build and tests still pass with the regenerated types.
- [ ] The developer has had one advice conversation in Claude Code or Claude Desktop over a fixture snapshot, through the shim, with only validated suggestions shown. (Developer time; no Live needed.)
- [ ] The Decisions below hold, or any change is recorded here.

## Decisions

The developer pre-approved this feature's planning gates on 2026-12-13 and left open choices to the agent. The developer approved every decision below on 2026-12-14.

1. **Process model (§6 Q6, Appendix A gate):** one daemon, `mixcompanion serve`, runs the MCP server over streamable HTTP on `127.0.0.1:47801`. Later it also hosts the probe server (port 47800, F3) and the device WebSocket (F7), so they share the snapshot and report store in one process. A stdio shim, `mixcompanion mcp`, is what Claude Desktop launches. It connects to the daemon, or starts it in the background if none answers, and proxies MCP over the official SDK's client and server classes. Claude Code can point at the HTTP URL directly. Not chosen: a stdio-only server, which would die with each chat and so can't hold probe connections (this would block F7 and F8). Also not chosen: letting Desktop launch the daemon as its stdio server, since two clients (Desktop and Claude Code) would then each start one. Claude Desktop's current support for local stdio servers is checked in Phase 5, before the shim is built. If Desktop can reach a local HTTP server directly by then, the shim stays as a fallback only. *(agent's judgement; approved by the developer on 2026-12-14)*
   - Phase 5 check (docs read on 2026-12-14): Claude Desktop runs local MCP servers only as processes over stdio, from `mcpServers` in `claude_desktop_config.json` or as a `.mcpb` desktop extension. Its custom connectors are remote only: Anthropic's cloud connects to them, so they need a public HTTPS URL on port 443 and can't reach `127.0.0.1`. Desktop needs the shim. Claude Code takes either a stdio command (`claude mcp add --transport stdio <name> -- <command>`) or an HTTP URL (`claude mcp add --transport http <name> <url>`, or `"type": "http"` in `.mcp.json`). The HTTP URL needs no shim. Its docs show no localhost example, so Phase 6 checks it by hand. Sources: [modelcontextprotocol.io local servers](https://modelcontextprotocol.io/docs/develop/connect-local-servers), [Claude Desktop local servers](https://support.claude.com/en/articles/10949351-getting-started-with-local-mcp-servers-on-claude-desktop), [custom connectors](https://support.claude.com/en/articles/11175166-getting-started-with-custom-connectors-using-remote-mcp), [Claude Code MCP](https://code.claude.com/docs/en/mcp).
2. **Structured suggestion value (Appendix A gate, Appendix B):** each suggestion gets an optional `value`: `{amount: number, unit: string, relative: boolean}`. `relative: true` means "change by", `false` means "set to". `change` stays as free text for the user. F10's simulated apply reads `value`. The field is optional so a suggestion without a number (such as "bypass the device") stays valid, and its range is reported unchecked (Decision 3). *(agent's judgement; approved by the developer on 2026-12-14)*
3. **Validator rules (§6 Q13, ADR-002):**
   - Names match the snapshot case-sensitively first, then case-insensitively, as F4's file-to-track matching does. More than one match is `unknown_track` or `device_not_found`, with a message naming the candidates.
   - The device name "Mixer" refers to the track's mixer (volume and pan), so level and pan moves can be validated against a synthetic snapshot, which has no devices.
   - **Range check:** only when `value.unit` is `"raw"` (the scale of the snapshot's `value`, `min` and `max`), or the device is built-in and the unit matches the unit at the end of the parameter's `display` string and `min`/`max` are in that unit. For a relative change the check uses `current + amount`. Quantized parameters must land on a whole step. In every other case, the range isn't checked and the result gets a `range_unchecked` note. Plug-in parameters with a 0 to 1 range accept only `raw` values, as ADR-004 warns.
   - **Uncited:** `finding_ids` may now be empty in the input schema (it had `minItems: 1`), so one uncited suggestion comes back as `rejected: uncited` rather than failing the whole call at input validation. Loosening a constraint is a minor change for producers. The two invalid fixtures that tested it move to `valid`.
   - All reasons for one suggestion are reported, not just the first.
   - Phase 3 additions (approved by the developer on 2026-12-14):
     - A `range_unchecked` note is added only when the track, the device and any named parameter were all found. An unknown track or a missing device gets its reason and no note.
     - "`min`/`max` are in that unit" means the number in the parameter's `display` equals its raw `value`, within the display's rounding. EQ gain (`0.0 dB`, value 0) passes. Mixer volume (`-4.1 dB`, value 0.7) doesn't, so it's unchecked unless the value is raw.
     - On the Mixer, `Volume` and `Pan` work as short names for the track's volume and pan.
   - *(agent's judgement; approved by the developer on 2026-12-14)*
4. **Goal-to-feature mapping (§6 Q8, Appendix B):** it goes in the request and the report. `analyze_files` (and later `listen`) takes an optional `goal_targets[]`, each `{measure, track?, band_hz?, direction: increase|decrease|match_reference|target, target_value?, unit?, note?}`. The report stores it in `meta.goal_targets`. F6 stores it and shows it but doesn't score against it: F9 and F10 do. The model still proposes the mapping in chat (ADR-002) and the prompt asks it to send what the user agreed to. *(agent's judgement; approved by the developer on 2026-12-14)*
5. **Reference input (§6 Q9, for F6):** a file path only. A probed reference track in Live is left for after F8. The reference is measured with the F4 measures on its own (whole file, or `section` in seconds). The loudness-match gain is the mix's integrated loudness minus the reference's. "The mix" is the `master` track of the latest report in the session, or the loudness of the summed tracks if it has no master. If no report exists yet, the gain is 0 and the output says the match is pending. Every later report records the reference path and its gain against that report in `meta.reference`. Reference-delta findings are F5's. *(agent's judgement; approved by the developer on 2026-12-14)* Phase 2 change (approved by the developer on 2026-12-14): "the summed tracks" means the tracks routed to Master, so a track feeding a bus that's also given isn't counted twice; if none is routed to Master, all non-master tracks are summed. The 0.2.0 `set_reference` output has no field for "pending", so with no report the gain is just 0; Phase 4 says so in the tool's text content. F5 merge change (the developer's choice on 2026-12-16): "the mix" is F5's (F5 Decision 1), the master track or else every track summed whatever its routing, so `set_reference`'s gain equals the `meta.reference` gain of the next report on the same files. It replaces the routed-to-Master sum above. A track that feeds a bus that's also given is counted twice; real routing comes with F7 and F8. `set_reference` builds its output with F5's `set_reference_output`, rounded like the report, and `meta.reference` comes from F5's reference relation.
6. **Report store:** reports live in memory and on disk, under `$MIXCOMPANION_HOME/reports/<report_id>/` (`report.json` with full detail, `inputs.json` and `snapshot.json`). `MIXCOMPANION_HOME` defaults to `~/.mixcompanion`, so the folder is the same for the daemon and the shim. Nothing is deleted automatically in v1. No new dependency for user folders. *(agent's judgement; approved by the developer on 2026-12-14)* Phase 2 change (approved by the developer on 2026-12-14): a fourth file, `mix.json`, holds the mix's integrated loudness, measured while the audio is loaded, so `set_reference` can match against the latest report after a restart. The stored inputs leave out `detail`, since `analyze_files` always stores full detail.
7. **Paths:** the daemon is shared by every client, so it has no useful working folder and refuses relative paths with a clear error. The shim makes the path fields of `analyze_files` and `set_reference` (`paths`, `master_path`, `snapshot_path`, `path`) absolute against its own working folder before forwarding, so a relative path from a stdio client means what the user expects. Files are only read. The daemon never writes next to them. *(agent's judgement; approved by the developer on 2026-12-14)*
8. **Tools in F6:** only the four in "Done when". `snapshot` (F7), `listen` (F8) and `remeasure` (F9) aren't registered yet, so the model can't call a tool that can't work. Knowledge-base resources are F10's. *(agent's judgement; approved by the developer on 2026-12-14)*
9. **Dependencies:** `mcp` (the official MCP Python SDK, MIT) at runtime, for FastMCP, streamable HTTP, stdio and the client the shim uses. It brings in `starlette`, `uvicorn`, `httpx`, `anyio` and others, each of which gets a `THIRD_PARTY.md` row if the checker asks for it. `jsonschema` is already a dev dependency and is used to validate tool output in tests. MCP Inspector runs through `npx` in a test script and isn't added to any lock file. *(agent's judgement; approved by the developer on 2026-12-14)*
10. **Tool output:** each tool returns structured content that validates against its `schemas/mcp/v0` output schema, built from the generated pydantic models. Tool input is checked against the generated input models. The JSON Schemas exposed to the client come from `schemas/mcp/v0`, so the model sees the same contract the tests check. *(agent's judgement; approved by the developer on 2026-12-14)*

## Dependencies

- **F2 (merged):** the MCP tool schemas and the generated models.
- **F4 (merged):** `read_set`, `session/offline.py`, `build_report`, the measures and the golden audio. `analyze_files` and `set_reference` reuse them unchanged.
- **F5 (not started, soft):** findings. Without F5, every report has `findings: []`, so in a live chat every suggestion is rejected as uncited or unknown. F6 doesn't wait. The validator is tested against fixture reports that contain findings and a fixture snapshot with devices. Once F5 merges, the developer's advice conversation (last Success Criterion) gets real findings. If F5 hasn't merged when F6 is otherwise done, that criterion runs against a fixture report loaded into the store, and is recorded that way.
- **F5 schema conflict:** F5 will likely bump the mix report too (findings, report size). F6 lands its mix report bump in Phase 1 so whichever branch merges second rebases onto it and takes the next minor version. `generated/` conflicts are resolved by rerunning `tools/codegen.sh`, never by hand.
- **§6 Q7 (enforcement):** stays cooperative in v1. F6 doesn't build a client or show suggestions on the device.

## Open Questions

None that block F6. Passed on:

- **Authentication on the daemon (F12):** localhost-only with no token is enough for one user on one machine. A shared machine or a bundled installer may need a token.
- **Store cleanup:** nothing is deleted in v1. Revisit if the folder grows large.

## Constraints

- Hard rules in `CLAUDE.md`: the product never writes to the Live set, the LLM never sees raw audio, every suggestion cites a finding and passes the validator, `schemas/` is the source of truth and generated code isn't hand-edited, and every measurement keeps `status: placeholder`.
- `analyzer/` stays on Python 3.12+ with uv, pyright strict and ruff.
- `leap/` is a submodule and isn't edited.
- Developer time is needed for one phase (the Claude Desktop or Claude Code check), but not in Live.

## Assumptions

- The official `mcp` SDK supports streamable HTTP and stdio servers and an HTTP client on Python 3.12, and its tools can return structured content with an output schema.
- Claude Desktop still starts local MCP servers over stdio from its config file (checked in Phase 5).
- F4's offline functions can run inside an async server by calling them in a worker thread, since they're CPU-bound.

## Out of Scope

- `snapshot` (F7), `listen` (F8) and `remeasure` (F9) tools, the device link and the probe server in the daemon.
- Findings, masking and reference-delta findings (F5).
- Knowledge-base resources and teach mode (F10).
- Scoring against `goal_targets` (F9, F10).
- Packaging the daemon for other machines (F12).
- Any change to the probe, the companion device or the Live set.
