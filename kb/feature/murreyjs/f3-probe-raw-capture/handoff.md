# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-10

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **HEAD before this handoff:** `73d76c4` (Phase 3 criteria ticked).
- **Push state:** nothing on this branch has been pushed since `fb6798f`.

## Current Status

- **Phases 1–3:** done, and their criteria are ticked.
- **Phase 3 commits:**
  - `418247e`: RED tests and `analyzer/tests/capture/fake_probe.py`.
  - `31cce13`: GREEN. Adds `stream`, `session`, `align`, `server`, `writer`, `wav` and `cli` under `analyzer/src/mixcompanion/capture/`, plus `tools/measure_alignment.py`.
  - `e6d7a67`: the CLI's plain `--help` description.
  - `73d76c4`: the developer approved the criteria, and they're ticked.
- **Also in GREEN:**
  - `THIRD_PARTY.md` rows for numpy, soundfile and hypothesis.
  - `ci.yml` runs `tools/tests` with `--with numpy --with soundfile`.
  - The `mixcompanion-capture` console script in `analyzer/pyproject.toml`.
- **Phase 4:** not started.

## Tests State

| Check | Result |
| --- | --- |
| Analyzer pytest | 462 pass, 5 runs in a row, 98% coverage. Capture modules are at 95–100%. |
| `tools/tests` (CI command) | 30 pass |
| ruff, format, pyright strict | clean |
| `check_third_party.py` | passes |

The probe side wasn't touched in this session. Its Phase 2 results in the previous handoff still hold.

## Stash/Pending Edits

None. The working tree is clean.

## Interfaces Phase 4 Relies On

- **Capture:** run from `analyzer/`.
  - `uv run mixcompanion-capture --out <dir>` records one loop pass, from the first wrap to the next.
  - `--seconds N` records N seconds instead, for when the loop is off.
  - `--probes N` waits for N probes. Without it, the command waits until no new probe has connected for 2 s.
  - `--offset <uuid>=<samples>` is already implemented. A positive value means that probe is late, and alignment shifts it earlier.
- **Output:** one float32 `<uuid>.wav` per probe, plus `capture.json`. The sidecar format is documented in `capture/writer.py`.
- **Measurement:** `uv run tools/measure_alignment.py <dir>/capture.json [--a ID] [--b ID] [--tolerance 1]`.
  - It exits 0 for PASS, 1 for FAIL and 2 for an input error.
  - A positive offset means probe B is late against probe A.

## Open Risks

- **Windows:** the socket code is still uncompiled on Windows. The first push runs it in CI.
- **Probe ID thread:** it's written from the sender thread. Watch how Live reacts in Phase 4.
- **`tests/contracts/run.sh`:** it passes `FETCHCONTENT_BASE_DIR` straight through. Don't point it at another build's `_deps`.
- **libsndfile:** soundfile's wheels bundle it under LGPL-2.1. This matters again for distribution in F12.
- **Loop-mode pass choice:** the aligner takes each probe's first complete pass. That assumes every probe is armed before the first wrap, which the CLI makes true by arming all probes at once.

## Next Actions

1. Run `/leap-resume`.
2. Start Phase 4 (the in-Live spike) with `/leap-dev Phase 4`. It's manual: the developer runs Live 11, and the agent runs the capture and measurement commands.
   - First, write the test-set steps in `probe/README.md`: two click tracks, a third behind Glue Compressor with Lookahead, a 4-bar loop.
   - Write a run checklist in `phase-4-results.md`. It covers buffer sizes 64, 256 and 1024 at 48 kHz, 256 at 44.1 kHz, tempo automation, a buffer-size change while running, the latency track, identity in VST3 and AU, and 8 stereo probes at 128 for 60 s.
   - The plan's "add a manual `--offset` option" step is already done. Only the LOM latency check remains, if Live doesn't compensate.
3. Before pushing, add a clang-tidy job to `ci.yml`. The plan puts it in Phase 5, but it can come earlier.
