# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-12

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **HEAD before this handoff:** `2b60d57` (Phase 4 criteria ticked).
- **Push state:** nothing on this branch has been pushed since `fb6798f`.

## Current Status

- **Phases 1–4:** done, and their criteria are ticked. The Phase 4 decision is Go.
- **Phase 4 results:** recorded in `phase-4-results.md`.
  - Every run is +0.0 samples once track C has its latency offset. That covers buffers of 64, 256, 512 and 1024, 44.1 and 48 kHz, tempo ramps down and up, and a buffer change while playing.
  - 8 stereo probes at a 128-sample buffer for 60 s gave 0 drops and 0 gaps.
  - **Latency:** Live doesn't compensate at the probe. The Live API's `latency_in_samples` gives the exact offset (480 for a 10 ms Compressor lookahead).
  - **Identity:** Live 11 hides the non-automatable Probe ID from the device panel and the LOM. Making it automatable is the next option, as an F7 follow-up.
  - **AU:** the AU in-Live checks are deferred to F12. macOS never registered the component, and the developer uses VST3.
- **Tempo fix during Phase 4:** Live 11 derives `time_in_samples` from the beat position at the current tempo, so it jumps on every tempo change.
  - The aligner now places blocks end to end, and re-anchors only at sequence breaks.
  - Loop wraps come from `ppq_position`, in both `align.py` and `session.wraps`.
  - Commits: `bdb2501` (RED), `195bce9` (GREEN). goals.md Decision 7 has a dated update.
- **Other commits:** `bf8e5d7` and `436fe1d` (`probe/README.md` click test set), plus results commits up to `b5fb305`.
- **Phase 5:** not started.

## Tests State

| Check | Result |
| --- | --- |
| Analyzer pytest | 467 pass, 3 runs in a row, 98% coverage. `align.py` and `session.py` are at 99%. |
| `tools/tests` (CI command) | 30 pass |
| ruff, format, pyright strict | clean |
| Probe ctest | 3 of 3 pass (rebuilt 2026-12-10) |

## Stash/Pending Edits

None. The working tree is clean.

## Local Machine State

- **VST3:** `~/Library/Audio/Plug-Ins/VST3/MC Probe.vst3`, ad-hoc signed.
- **AU:** `/Library/Audio/Plug-Ins/Components/MC Probe.component`, ad-hoc signed and not registered by macOS.
- **Captures:** `captures/` is git-ignored. It holds the click clip, runs r1–r6, and `bw`.

## Next Actions

1. Run `/leap-resume`, then start Phase 5 with `/leap-dev Phase 5`. Phase 5 is the harness host and CI.
2. Harness play head:
   - It must send a `ppq_position` that only goes back at a loop wrap, because wraps are now detected from it.
   - Consider a script option that reports `time_in_samples` the way Live 11 does (beat position at the current tempo). The e2e test would then cover the Phase 4 finding.
3. `--seconds` mode still uses host sample positions to decide when N seconds have passed. With an exact harness play head that's fine. Revisit only if the Live-like mode is added to the e2e run.
4. Add the `clang-tidy` CI job (Phase 5) before the first push. The first push also compiles the socket code on Windows for the first time.
5. Phase 6 docs should carry the Phase 4 answers into `docs/IMPLEMENTATION.md` §6:
   - Q1: identity is hidden in Live 11; next, make it automatable.
   - Q2: latency comes from the LOM `latency_in_samples`.
   - Q4: TCP is fine at 8 probes.
   - The tempo behaviour.
   - The Windows and AU deferrals.
