# F7 Companion Session Snapshot Handoff

**Author:** Joseph Murrey<br>
**Date:** 2026-12-14

---

## Active Branch and Last Commit

- **Branch:** `murreyjs/f7-companion-session-snapshot`, not pushed yet (no upstream).
- **Worktree:** `/Users/josephmurrey/repositories/mixing-companion-1`. Open the next session there.
- **Last commit before this handoff:** `225567f` (consumed the previous handoff). Last code commit: `42e6303` (Phase 2 GREEN).

## Current Status

- **Phases 1 and 2 are done.** Phase 2's second box (pluginval and harness) waits for AU pluginval in CI on the first push. VST3 pluginval and the harness test passed locally. See the commits `8ed5a36` to `42e6303`.
- **Phase 3 has started, but nothing is written yet.** The developer is ready to run the Live checks. The agent was about to write the spike files when the session paused.
- **Spike design, agreed in outline with the developer:**
  - `tests/live/spikes/spike.js`: throwaway ES5 `[js]` with one message per check: `identity` (find "Probe ID", print `value`, `min`, `max`, `is_quantized`, `str_for_value` and the Decision 2 decoded tag), `latency` (`latency_in_samples` on every device, into rack chains) and `latency_observe`, `formats` (`api.info` for each `PluginDevice` and `AuPluginDevice`), `routing` (routing, mixer, sends, master mute and solo, kind fields), `env` (`JSON`, `Task`, `LiveAPI`, Max and Live versions), `sizes` and `soak N KB` (JSON strings with quotes, commas, braces and non-ASCII through `[node.script]` and back, checked for equality and timed), `walk` (time a read of every parameter's value and `str_for_value`), and `observe_all`, `observe_report` and `observe_stop` (a value observer on every parameter, with the count, registration time and callbacks per second).
  - A `build` message uses patcher scripting to create the message boxes and a `[node.script spike-node.js @autostart 1]`, and wires it to the `[js]`.
  - `tests/live/spikes/spike-node.js`: echoes `echo` messages back and appends `log` lines to `tests/live/spikes/out/spike.log`, so the agent reads results directly instead of the developer copying the Max console.
  - `tests/live/spikes/README.md`: the steps. Gitignore `tests/live/spikes/*.amxd`, `out/` and the copied `companion.js`.
  - `phase-3-results.md`: a skeleton with one section per check.
- **Live steps planned:**
  1. Install the 0.1.1 VST3 from `probe/build/MCProbe_artefacts/Release/VST3/` into `~/Library/Audio/Plug-Ins/VST3/`, then rescan in Live. Use fresh probe instances.
  2. Build a small set: two tracks with MC Probe, one after a Compressor with 10 ms Lookahead; a Compressor inside an Audio Effect Rack, followed by a probe; a VST2 and a VST3 plug-in (ideally the same plug-in in both formats); a return with sends; a group; and a MIDI track.
  3. Create a Max Audio Effect on the master track and save it as `tests/live/spikes/spike.amxd` before adding `[js spike.js]`, so the folder is on Max's search path. Copy `companion/dist/lom/companion.js` beside it for check 5.
  4. Run the checks. For check 1, the agent runs `uv run mixcompanion-capture --out ../captures/f7-p3 --seconds 2` from `analyzer/` and compares the handshake `probe_tag` with the decoded tag. For check 6, the developer reads Live's memory in Activity Monitor before and after `soak 100 100` and `soak 100 1000`.
  5. Build the large set: one audio track with a looping clip, EQ Eight, Compressor, Saturator, Auto Filter and Utility, plus arrangement automation on a couple of parameters. Duplicate it to 32 tracks (160 devices), then run `walk` and `observe_all`, and play for 60 s with the master muted. Record Live's CPU meter with and without observers.

## Tests State

- All green at `42e6303`. Contracts pass in Python, TypeScript and C++. The analyzer has 860 passed and 1 skipped (98.80% coverage). The companion has 236 passed and 1 skipped. The probe passes ctest 3 of 3, e2e capture, and VST3 pluginval. Format, lint and type checks are clean.

## Pending Edits

- None. No stashes. `probe/build/` and `companion/dist/` are local build output (ignored).

## Next Actions

1. Run `/leap-resume`.
2. Write the spike files and the `phase-3-results.md` skeleton as designed above, and commit them.
3. Walk the developer through the Live steps one at a time, reading `tests/live/spikes/out/spike.log` after each check.
4. Record the results in `phase-3-results.md`, and take each Decision point (2, 5, 6, 7 and 8) to the developer.
5. Ask before pushing the branch. Once CI's AU pluginval passes, check Phase 2's second box.

## The Agent Needs You

**Phase 3 is a session in Live 11 with you.** The agent writes the spike first, which takes about 10 minutes and needs nothing from you. After that, the agent guides you through the steps above. Have Live 11 open, a VST2 and a VST3 plug-in at hand, and time to build a 32-track test set.
