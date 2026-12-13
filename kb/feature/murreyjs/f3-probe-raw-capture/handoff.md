# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-13

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **HEAD before this handoff:** `4dcbd66` (Phase 5 criteria ticked).
- **Push state:** pushed up to `81559d9`. `4dcbd66` and this handoff are local until the next push.

## Current Status

- **Phases 1–5:** done, and their criteria are ticked in `plan.md`. Phase 6 hasn't started.
- **Phase 5 commits:**
  - `69a49d2` RED: harness script and play-head Catch2 tests, the e2e driver and scripts.
  - `a3da278` GREEN: harness host, `ScriptedPlayHead`, CI e2e step and `clang-tidy` job.
  - `f76b40e` and `81559d9`: problems the first macOS, Windows and Linux CI runs found in Phase 1–3 code.
- **Harness (`probe/harness/`):**
  - `ProbeHarness` compiles the probe sources directly, as `ProbeTests` does.
  - Each instance waits until armed, then plays its script once in real time, feeding the signal by song position. It checks pass-through bit for bit, then waits for disarm.
  - The script has one loop for the whole script. Blocks never cross a loop point. `time_in_samples` is `exact` or `live` (Live 11's beat-derived value).
- **E2E (`tests/e2e/`):** `capture.sh` runs `capture_e2e.py` under the analyzer's uv project. It runs two harnesses against the real `mixcompanion-capture` on an ephemeral port, and checks the WAVs bit for bit against the seeded signal.
  - `loop-live`: loop mode, 48 kHz, Live-like time. The captured pass covers blocks of 64, 480, 512 and 1024, a re-prepare, and 120 to 97 BPM.
  - `span-exact`: `--seconds 2`, 44.1 kHz, exact time.
  - A mutation check (host-position placement) makes `loop-live` fail, so the test catches regressions.
- **CI:**
  - The e2e test is a step in the `probe` job on macOS and Windows, so it reuses the JUCE build. There is no separate `capture-e2e` job.
  - The new `clang-tidy` job runs on macOS. The ruff steps also cover `tests/e2e`.
- **CI fixes to Phase 1–3 code:**
  - `NOMINMAX` for the probe targets (`<winsock2.h>` macros broke MSVC).
  - The Probe ID restore test records the write with a listener (it raced the sender).
  - `check-tidy.sh` passes `-D_LIBCPP_DISABLE_DEPRECATION_WARNINGS`. The Xcode 26 SDK and upstream clang-tidy flag nlohmann's `char_traits<unsigned char>`.
  - `CaptureRingTest` uses exact whole-number samples (GCC 15 was 1 ULP off on the old float sum).
  - `fetch-pluginval.sh` falls back to Windows `tar.exe` when Git Bash has no `unzip`.

## Tests State

| Check | Result |
| --- | --- |
| CI run 49014329437 on `81559d9` | all 10 jobs green (analyzer ×3, companion, contracts, clang-tidy, clang-format, third-party, probe macOS and Windows) |
| Probe ctest | 3 of 3 pass. `ProbeTests` has 55 cases, 11 of them harness. |
| `tests/e2e/capture.sh` | both scenarios pass, locally and in CI on macOS and Windows |
| clang-tidy | 17 files clean |
| Analyzer pytest | 467 pass (unchanged this session) |
| `tools/tests`, contracts run | pass |

## Stash/Pending Edits

None. The working tree is clean.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 6` (documentation and wrap-up, a TDD exception).
2. `probe/README.md`: the capture architecture (ring, sender, threads), the port, installing, the Phase 4 click test set, and the harness and e2e run.
3. The analyzer docs get a capture section: running the CLI, the sidecar fields and `measure_alignment.py`.
4. `PROTOCOL.md`: a dated transport note (loopback TCP, port 47800, `TCP_NODELAY`, the analyzer listens) and the minor-version additions (`probe_tag`, `reassign_id`).
5. `docs/IMPLEMENTATION.md`, as dated updates:
   - Q1: identity is hidden in Live 11. The next option is to make it automatable, owned by F7.
   - Q2: the latency offset comes from the Live API's `latency_in_samples`.
   - Q4: TCP is fine at 8 probes.
   - The F3 part of Q5, including Live 11's tempo-dependent `time_in_samples`.
   - The Windows-in-Live deferral (Decision 9) and the AU deferral to F12.
   - The status line moves to "F3 done, F4 next".
6. Record the Phase 5 deviations from `plan.md`:
   - the e2e test is a step in the `probe` job
   - one script-level loop
   - harnesses play from arm
   - two scenarios
7. Optional: rename the local `playHead` at `probe/src/PluginProcessor.cpp:90`, which triggers MSVC C4458.
8. Run every check locally, push, and confirm CI is green. Then run `/leap-finish`.
