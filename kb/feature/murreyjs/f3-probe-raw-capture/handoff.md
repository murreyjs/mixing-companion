# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-09

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **Last commit before this handoff:** `735da9e` (plan committed).
- **Not yet pushed:** the handoff consumption (`2c888d6`), the goals (`272c00d`), the plan (`735da9e`) and this handoff commit.

## Current Status

- **Goals and plan:** approved and committed. The developer has Live 11 Suite on macOS only, so Windows in Live is deferred (goals.md Decision 9). The alignment tolerance is ±1 sample (Decision 6).
- **Phase 1 (ring buffer and audio-thread capture):** the TDD RED tests are written and fail as expected, but **the developer hasn't approved them yet, and they are not committed** (see Stash/Pending Edits).
- **How RED is set up:** the new API exists only as stubs, marked `// TDD RED stubs`, so the tests compile and fail on their assertions:
  - `probe/src/CaptureRing.h`: inline stub bodies at the bottom of the file
  - `ProbeAudioProcessor`: `setArmed`, `isArmed`, `captureRing`, `getInstanceId`, `probeTagFor`, `kProbeTagMax`

## Tests State

| Program | Result |
| --- | --- |
| `ProbeCoreTests` (new, no JUCE, ring) | 13 cases: 3 pass, 10 fail (RED) |
| `ProbeTests` (now Catch2: pass-through, capture, identity) | 19 cases: 5 pass, 14 fail (RED) |
| `ProbeContractTests` | pass (92 assertions) |
| Build warnings, `tools/check-format.sh` | 0 warnings; clang-format clean |

- **Contract run:** `tests/contracts/run.sh` builds `ProbeCoreTests` too, so it fails until GREEN.
- **Running the test programs:**
  - **Configure and build:** `cmake -S probe -B probe/build -DCMAKE_BUILD_TYPE=Release` and `cmake --build probe/build --config Release --parallel 8 --target ProbeCoreTests ProbeTests`.
  - **Run:** `probe/build/ProbeCoreTests`, and the `ProbeTests` binary under `probe/build/ProbeTests_artefacts/`.

## Stash/Pending Edits

These Phase 1 RED changes are uncommitted in the working tree on the developer's Mac. They're left out of the handoff commit because the developer hasn't reviewed them yet.

- **Modified:**
  - `probe/CMakeLists.txt`:
    - Catch2 and nlohmann/json are now declared before the JUCE targets
    - `probe_strict_warnings()` is shared by the JUCE-free test targets
    - `ProbeTests` uses Catch2, and `ProbeCoreTests` is new
    - `-Wno-float-equal` applies to the test sources only
  - `probe/src/PluginProcessor.{h,cpp}`: the API stubs
  - `probe/tests/PassThroughTest.cpp`: moved to Catch2, with an armed case added
- **New:**
  - `probe/src/CaptureRing.h`
  - `probe/tests/core/CaptureRingTest.cpp`
  - `probe/tests/AllocationCounter.{h,cpp}`
  - `probe/tests/TestHelpers.h`
  - `probe/tests/ProcessorCaptureTest.cpp`
  - `probe/tests/IdentityTest.cpp`

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 1`.
2. Ask the developer to approve the RED tests. Then commit them as `test(probe): add failing test cases for capture ring, armed capture and probe identity (TDD RED)`.
3. **GREEN for `CaptureRing`.** Replace the stubs in `CaptureRing.h`:
   - a byte ring with monotonic `uint64` head and tail indices (release/acquire)
   - each record is the raw `BlockStamp`, then planar channel data, with wrap-aware copies
   - `tryPop` interleaves through a consumer-owned scratch buffer of `maxBlockFrames` floats
   - capacity is the record size at `maxBlock` × max(4, ceil(2 s × rate / maxBlock))
   - invalid blocks (0 frames, too many frames, wrong channel count) are rejected and counted as drops
4. **GREEN for the processor.** The decisions so far:
   - **Arming:** `armed_` and a `resetPending_` flag are atomics. `setArmed(true)` resets the ring's drop count and sets the flag. The audio thread exchanges the flag and resets the sequence to 0 when it was set.
   - **Disarmed cost:** one atomic load.
   - **Empty blocks:** skipped before stamping, and not numbered.
   - **Numbering:** an armed block takes a sequence number even when it's dropped, so the gap shows.
   - **No position:** a block with no play-head position is pushed with `isPlaying = false` and zero times.
   - **Ring sizing:** `prepareToPlay` sizes the ring from the input channel count.
   - **UUID:** made in the constructor. State is a `ValueTree` with `instance_id` and `state_version`.
   - **Probe ID parameter:** an `AudioParameterInt` with ID `probe_id`, named "Probe ID", from 0 to 2^20−1, with automation off. It's updated on restore.
   - **Tag:** `probeTagFor` takes the low nibble of raw byte 13, then bytes 14 and 15.
5. **clang-tidy (still to do in Phase 1).** It isn't installed locally. Try the PyPI `clang-tidy` wheel through `uvx`, pinned like clang-format in `tools/check-format.sh`. Then:
   - add `probe/.clang-tidy`
   - add `tools/check-tidy.sh`, which needs `CMAKE_EXPORT_COMPILE_COMMANDS=ON` (the build uses Unix Makefiles)
6. **Before GREEN review:** run pluginval at strictness 5 locally (VST3 and AU), following `probe/README.md`. Then present the work for the GREEN commit.
7. **Hand-off between phases:** Phase 2 must stop the sender thread from popping while `prepareToPlay` re-prepares the ring. It must also make the Probe ID parameter ignore host writes, by resetting it from the sender thread.
