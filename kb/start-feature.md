# Start a Feature

**Purpose:** Run `/leap-start` for one feature from `docs/IMPLEMENTATION.md` §3, unattended, up to the committed `goals.md` and `plan.md`.<br>
**Usage:** "Read `kb/start-feature.md` and apply it to F4." Add a base branch if the feature stacks on an unmerged one: "…apply it to F9 on top of `murreyjs/f6-...`".

---

## 1. Inputs

- **Feature:** the `F<n>` the user named. Its title, goal, "Touches" and "Done when" come from `docs/IMPLEMENTATION.md` §3.
- **Feature name:** `f<n>-<short-kebab-title>`, for example `f4-per-track-measures`. Keep it to three or four words, like the earlier features under `kb/feature/murreyjs/`.
- **Username:** `murreyjs`.
- **Base branch:** `main`, unless the user named another one.

## 2. Preflight: stop if any of these fail

1. **Worktree.** The session must run in a sibling worktree (`../mixing-companion-<n>`), not the main checkout, with a clean tree. `git worktree list` shows them. If this isn't one, stop and name an idle worktree (clean, at detached HEAD) for the user to open a session in. If none is idle, suggest `git worktree add --detach ../mixing-companion-<next> main` followed by `tools/setup-leap.sh --pinned` in it.
2. **LEAP present.** `leap/` is populated and `.claude/commands/leap-start.md` exists. If not, run `tools/setup-leap.sh --pinned`.
3. **Base is current.** `git fetch origin`, then check out the base at its latest commit (detached is fine; leap-start creates the branch).
4. **Hard dependencies are merged.** Look up the feature in [Appendix A](#appendix-a-dependency-map). Every hard dependency must be merged into the base branch: check `git log --oneline <base>` and `kb/feature/murreyjs/*/completion-summary.md`. If one isn't, stop and say which, and what part of this feature could still be planned without it.
5. **Gates.** If Appendix A lists a gate for this feature (a decision to make before starting), the goals must resolve it as a Decision. If it can't be resolved from the docs, stop and ask.

## 3. Run leap-start with standing approval

Invoke `/leap-start` with `feature_name` and `username` from §1.

**Standing approval.** The user approves both leap-start gates in advance. Don't stop for review after `goals.md` or `plan.md`. At each gate, run the self-check in §5, fix what it finds, then make the commit the skill names (goals first, then plan, as separate commits). Stop after the plan commit and print leap-start's "Planning Milestone Achieved" output. Don't start leap-dev and don't write implementation code.

## 4. Research before drafting

- Read `CLAUDE.md` and all of `docs/IMPLEMENTATION.md`: §3 for this feature, §4 for contracts, §5 for testing, §6 for open questions and their dated answers.
- Read the ADRs this feature touches and every schema it produces or consumes under `schemas/`.
- Read the `goals.md` and `plan.md` of the most recent completed feature under `kb/feature/murreyjs/`, and match their structure, tone and level of detail: numbered Decisions, `REQ-n` requirements, and phases with Goals, Approach, Testing, Success Criteria and Explicitly Deferred.
- Find what earlier features left for this one: grep `kb/feature/murreyjs/` and `docs/` for `F<n>` (completion summaries, "Explicitly Deferred", "Future Work", dated updates).
- Read the code this feature builds on, so the plan uses the real APIs, not only what the docs say.
- Apply this feature's notes from [Appendix B](#appendix-b-per-feature-notes).

## 4a. Decisions

Don't ask the user questions. Where the docs leave a choice open, take the option that best fits them and record it as a numbered Decision in `goals.md` with its reasoning, marked *(agent's judgement, pending developer review)*.

- A choice that changes a schema is planned as a minor-version bump, with fixtures first and then `tools/codegen.sh`, as F2 and F3 did. Plan to land schema changes early in the feature, since parallel branches that regenerate the same code conflict.
- Stop and ask only for a real blocker: a `CLAUDE.md` hard rule would break, a hard dependency is missing, or a gate in Appendix A can't be resolved from the docs.

## 5. Self-check at each gate

- [ ] Every "Done when" item for the feature in §3 maps to a requirement and a success criterion, or is explicitly deferred with a reason and a target feature.
- [ ] Nothing contradicts `CLAUDE.md`'s hard rules, and on any conflict the later doc wins (IMPLEMENTATION, then ADR, then PRD).
- [ ] Every dependency on another feature or an open §6 question is named, with what happens if it stays unresolved.
- [ ] Each Appendix B note for this feature is either addressed or explicitly deferred.
- [ ] Phases that need the developer's time in Live are marked, and the plan says which phases can run without it.
- [ ] No success checkbox is checked.
- [ ] `uvx --from ./leap/check-md check-md <file>` passes.

## 6. Final report

After the plan commit, give the user:

1. The agent's-judgement Decisions, one line each, so they can overrule any before `/leap-dev`.
2. Any dependency or risk found that this file doesn't mention. Suggest adding it to the appendices.
3. The branch name and worktree path.

---

## Appendix A: Dependency map

Written 2026-12-11. **Hard** means the feature can't meet its "Done when" without it. **Soft** means it's only meaningful with it.

| Feature | Hard dependencies | Soft | Gates before starting |
| --- | --- | --- | --- |
| F4 | F2 | none | none |
| F5 | F4 | none | none |
| F6 | F2, F4 (for `analyze_files` and `set_reference`) | F5: with no findings there's nothing to cite | §6 Q6 process model; structured value in `validate-suggestions` |
| F7 | F2. `probe_map` needs the F3 Phase 4 identity result. The MCP `snapshot` tool needs the F6 server. | none | ADR-007 revisit (TypeScript 5.9 pin or Babel/SWC; `[js]` or `[v8]`) |
| F8 | F3, F4, F6, F7 | F5 | §6 Q5 section rules |
| F9 | F5 (stable keys), F6 (report store) | F8, for the in-Live half of "Done when" | none |
| F10 | F5 (fault suite), F6 (validator, prompt), F9 delta core | none (fixture snapshot is enough) | Claude API key and eval budget; §6 Q18 knowledge-base licenses |
| F11 | F3, F4 goldens, F8 pipeline | none | ADR-005 trigger |
| F12 | everything | none | §6 Q14–17 |

Parallel lanes: F4 → F5 → F9 → F10 (DSP), F6 (service), F7 → F8 device side (device), F3 Phase 5 then F11 (probe). Critical path: F4 → F5 → F6 → F8 → F9 in Live. The developer's time in Live is one shared resource for F3 Phase 4, F7, F8, F9 and the Windows checks.

## Appendix B: Per-feature notes

Things the §3 text doesn't make obvious, found while mapping dependencies.

### F4

- Choose the ~30-band layout first. F5 (masking, reference delta) and F11 (feature frames) reuse it.
- A report has to validate against the schema, which needs an integer `track_ref.lom_id` and `meta.snapshot_hash`. Define the offline convention (a synthetic snapshot built from file names) here. F6's `analyze_files(snapshot_path?)` reuses it.
- The five measurements are independent modules under `measures/`. Plan shared scaffolding first, then one phase or sub-phase per measurement.

### F5

- Freeze the finding `key` format. F9 matches deltas on it.
- Relations take an optional gain per track (fader and pan, §6 Q3), unused offline and wired from the snapshot in F8.
- Ship a fixture snapshot with devices on the fault-suite tracks. F6's validator tests and F10's eval use it.
- The fault and clean-mix generators don't depend on F4 code.

### F6

- Decide §6 Q6 (process model) first. The device and probes need a long-running daemon, so a stdio-only server would block F7 and F8. Daemon plus stdio shim, or an equivalent.
- `validate-suggestions-input`'s `change` is free text, so the out-of-range check needs a minor bump adding a structured value and unit. F10's simulated apply needs it too.
- The report store keeps each report's inputs (paths, section, reference, goal), so F9 can re-measure offline reports.
- Decide §6 Q8 (`goal_targets` in the request and report). F9 and F10 score against it.
- The validator and server skeleton can be built against fixture reports before F4 is wired in.

### F7

- Revisit ADR-007 before any code.
- F7 owns the WebSocket link, not F8: a client that runs on Node 16.6 in `src/link/`, the server and snapshot store in `analyzer/.../session/`, and patch application. The Cycling '74 PSA on Node in Live 11 is about security and npm packages refusing Node 16, not stability. Localhost-only use is low risk.
- `probe_map` follows the F3 Phase 4 identity result (VST3, AU, fallbacks).
- If Phase 4 found that Live doesn't compensate latency and the Live API exposes device latency, the snapshot schema needs a latency field (minor bump).
- The device-side transport handlers and the command allowlist (play, stop, set loop) can be built here to shorten F8.

### F8

- The loop-pass logic lives in `capture/cli.py` (`capture()`). Move it into the library so the daemon can drive `CaptureServer`.
- Bar-based sections and §6 Q5 rules are decided here (deferred from F3).
- Wire fader and pan from the snapshot into F5's relations.

### F9

- Build the delta core offline first (`remeasure` accepts `analyze_files` report ids). The in-Live gate waits for F8.
- "Unrelated findings within noise" needs capture-to-capture repeatability measured live, since offline runs are deterministic.

### F10

- Uses the F5 fixture snapshot. Doesn't need F7 or F8.
- Simulated apply needs F6's structured suggestion value.
- Knowledge-base notes are content and can be written at any time.

### F11

- Ports of individual measurements are independent of each other. The Python goldens are the spec (ADR-005).

### F12

- Long-lead items to start early: Apple Developer account, Windows signing certificate, a Python bundling spike (§6 Q15, which may bring F11 forward).
- CI must be green, and the Windows-in-Live checks from F3 Decision 9 must be done, before F12 closes.
