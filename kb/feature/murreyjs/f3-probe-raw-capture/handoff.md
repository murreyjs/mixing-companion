# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-10

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **HEAD before this handoff:** `9d15b94` (the `check-tidy.sh` fix).
- **Push state:** nothing on this branch has been pushed since `fb6798f`.

## Current Status

- **Phase 1:** done.
- **Phase 2:** done.
  - GREEN is committed as `80e0ccd`.
  - The criteria are ticked in `7d05f18`, after the developer confirmed them.
- **`tools/check-tidy.sh` fix (`9d15b94`):**
  - The script reuses only the `<name>-src` folders from `FETCHCONTENT_BASE_DIR`.
  - It keeps its own `*-build` folders under `build/tidy/_deps`.
  - Before the fix, pointing it at `probe/build/_deps` shared `catch2-build` and broke the next `probe/build` build.
- **Installed AU:** `~/Library/Audio/Plug-Ins/Components/MC Probe.component` has been replaced with the fresh Phase 2 build.
- **Phase 3:** not started.

## Tests State

All of these were run this session on the Phase 2 GREEN code.

| Check | Result |
| --- | --- |
| `ctest` | 3/3 suites pass, 5 runs in a row |
| `ProbeTests` | 44/44 cases pass |
| `ProbeCoreTests` | 18/18 cases pass |
| `tests/contracts/run.sh` | passes |
| Analyzer | ruff, format and pyright clean; 386 tests pass, 99% coverage |
| clang-format | 21 files formatted |
| clang-tidy | 12 files clean |
| `check_third_party.py` | passes |
| pluginval at strictness 5 | VST3 and AU pass |

To rerun clang-tidy, use `FETCHCONTENT_BASE_DIR=$PWD/probe/build/_deps tools/check-tidy.sh`. This command is safe now.

## Stash/Pending Edits

None. The working tree is clean.

## Open Risks

- **Windows is untested.** The Windows socket code in `Sender.cpp` and `SenderTest.cpp` hasn't been compiled.
- **Probe ID is written from the sender thread.** Watch how Live reacts in Phase 4.
- **`juce::JSON` leniency:**
  - It ignores text after the root object.
  - A nonce longer than 64 bits wraps around.
  - Both are documented in `ProbeMessages.h`.
- **`tests/contracts/run.sh` has the same weakness `check-tidy.sh` had.** It passes `FETCHCONTENT_BASE_DIR` straight through. Don't point it at another build's `_deps`.
- **`check-tidy.sh` checks still missing:**
  - It hasn't been run without `FETCHCONTENT_BASE_DIR`.
  - It hasn't been run through `shellcheck`, which isn't installed.

## Next Actions

1. Run `/leap-resume`.
2. Start Phase 3 (capture receiver, aligner and CLI in `analyzer/`) with `/leap-dev Phase 3`. Write failing tests first. The receiver should send `reassign_id` to the second probe that connects with a UUID already in use.
3. Before pushing, add a clang-tidy job to `ci.yml`. The plan puts it in Phase 5, but it can come earlier. Pushing will also run the Windows build for the first time.
