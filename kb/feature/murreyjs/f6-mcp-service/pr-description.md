# F6 MCP Server, Offline Mode and Validator

**Branch:** `murreyjs/f6-mcp-service`<br>
**Base Branch:** `main`<br>
**Completion Summary:** [`kb/feature/murreyjs/f6-mcp-service/completion-summary.md`](completion-summary.md)

---

## Summary

F6 puts the analyzer behind an MCP server, so Claude Code and Claude Desktop can analyze stems, read the report and check each suggestion before showing it. It's the project's first advice loop, and it's where ADR-002's rule is enforced: every suggestion cites a finding and passes the validator. In v1 the enforcement is cooperative (§6 Q7), through a `validate_suggestions` tool, an `advice_rules` prompt and the tool descriptions. F6 also settles the process model (§6 Q6): one long-running daemon over HTTP on `127.0.0.1:47801`, which F7 and F8 will add the device link and probe server to, and a stdio shim for Claude Desktop.

## Key Changes

- **Contracts:** both bumps are additive. Fixtures came first, then `tools/codegen.sh`.
  - MCP tools 0.2.0: `validate_suggestions` takes an optional structured `value`, allows empty `finding_ids` (so one suggestion is rejected as `uncited` rather than failing the call), and returns `notes`. `analyze_files` takes `master_path`, `tempo` and `goal_targets`.
  - Mix report 0.4.0: optional `meta.goal_targets`. F5 kept 0.3.0.
- **Service (`analyzer/src/mixcompanion/service/`):** `analyze_files`, `get_report` and `set_reference` as plain functions over F4's and F5's code. `mixcompanion analyze` shares the same path. The store keeps each report with its inputs, snapshot and mix loudness under `$MIXCOMPANION_HOME/reports/<id>/`, so reports survive a restart and F9 can re-run them.
- **Validator (`validator/rules.py`):** `uncited`, `unknown_finding`, `unknown_track`, `wrong_track`, `device_not_found`, `parameter_not_found` and `out_of_range`, all reported per suggestion. The range is checked only when the units are known to agree. Otherwise the result gets a `range_unchecked` note.
- **MCP (`mcp_server/`):**
  - `server.py` uses the SDK's low-level `Server` (`mcp` 2.3.0) so it can serve the contract schemas as they are.
  - `daemon.py` is `mixcompanion serve`, with a lock file and `/health`.
  - `shim.py` is `mixcompanion mcp`. It starts the daemon on demand, retries once, and makes paths absolute.
- **Bundled schemas:** `contracts/bundle.py` inlines cross-file `$ref`s, because the 2.x client refuses them. `tools/codegen.sh` writes the bundled files and the drift check covers them.
- **Tooling:** `tools/inspect_mcp.sh` runs MCP Inspector 2.19.0 against the daemon, locally and in the CI `contracts` job. `mcp`, `uvicorn`, `starlette` and `anyio` have `THIRD_PARTY.md` rows.
- **Docs:** new `docs/mcp.md`. Updated the contracts, docs and analyzer READMEs, and `docs/IMPLEMENTATION.md` (§3 F6, §6 Q6, Q7, Q8, Q9 and Q13).

## Testing

- **Coverage:** 99.42% of lines and 97.4% of branches, 99.08% combined (floor 50%). `validator/rules.py` is at 100% line and branch, as §5 requires. Every F6 module has full line coverage. Two F6 branches are partial, and the other gaps are in F3's `capture/` and F2's `probe_frame.py`.
- **Test count:** 1,333 analyzer tests, 234 more than F5 finished with. 1,327 pass, 1 is skipped and 5 are F5's strict masking xfails. The companion passes 236 of 236.
  - the validator: a table with one case per reason code and each range rule, plus a property test that it never raises
  - a scripted MCP client calls all four tools and the prompt over HTTP and through the shim, and the two transports return the same results
  - process model: the shim starts, reuses and restarts the daemon, and fails clearly on a taken port. Reports survive a daemon restart.
- **Other checks that pass:**
  - ruff, ruff format and pyright (strict)
  - `tests/contracts/run.sh` (Python, TypeScript and C++), `tools/codegen.sh --check`, `tools/check_third_party.py` and `tools/inspect_mcp.sh`
  - `check-md` on all tracked Markdown files
- **By hand:** Claude Code connected over HTTP and through the shim. In one advice conversation on the F6 fixture report, the model validated all three suggestions before showing them, and showed each one with its citations. Claude Desktop wasn't tried, since the developer has no install.

## Breaking Changes

None. Both bumps are additive, and allowing empty `finding_ids` loosens a constraint.

## Review Focus

- **Validator range rule:** `validator/rules.py` and [goals.md](goals.md) Decision 3. When a range can't be trusted (Live's plug-in ranges are often 0 to 1), the validator should add a note, not accept or reject.
- **Process model:** [goals.md](goals.md) Decision 1 and `shim.py`'s lazy start, retry and reaping. F7 and F8 build on this daemon.
- **F5 merge:** F6 merged `main` in (`e5be715`) rather than rebasing. `goal_targets` moved to 0.4.0, and `set_reference` uses F5's mix rule and `set_reference_output` ([goals.md](goals.md) Decision 5, [plan.md](plan.md) "F5 merge on 2026-12-16").
- **Windows:** the daemon and shim are POSIX-only. `os.kill(pid, 0)` terminates the process on Windows. So `serve` and `mcp` exit 1 there with an error, their tests skip on Windows, and `docs/IMPLEMENTATION.md` §3 F6 records the fix, due before F12.
- **Known limitations:**
  - No tool shows the model the snapshot's devices. In the conversation the model read the fixture snapshot from the repo instead. F7's `snapshot` tool should cover this (§6 Q7).
  - The model added an unchecked claim about the fader's range. That's for F10's eval.
  - The daemon has no authentication. It's bound to localhost only, and F12 revisits it.

## How to Verify

1. Check out the branch: `git checkout murreyjs/f6-mcp-service`
2. Install: `(cd analyzer && uv sync)`
3. Run the tests: `(cd analyzer && uv run pytest)`, about 7 minutes. Expect 1,327 passed, 1 skipped and 5 strict xfails.
4. Check contracts: `tests/contracts/run.sh` and `tools/codegen.sh --check`, then `tools/inspect_mcp.sh` (needs Node).
5. Try it: add the shim to Claude Code as `docs/mcp.md` shows, run `/mcp__mixcompanion__advice_rules`, and ask for advice on a report.

---

**For full implementation details, test strategy and documentation:** see [`completion-summary.md`](completion-summary.md) in the feature directory.
