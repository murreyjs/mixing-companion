# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-09

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **Last commit before this handoff:** `ddc3a7c` (doc: consume handoff).
- **Phase 1 RED:** committed as `79fb740`.
- **Push state:** nothing on this branch has been pushed since `fb6798f`.

## Current Status

- **Goals and plan:** approved and committed.
- **Phase 1 GREEN:** implemented, and every check passes, but **the developer hasn't approved it yet, and it is not committed** (see Stash/Pending Edits).
- **What GREEN contains:**
  - `CaptureRing.h`: a lock-free SPSC byte ring. Each record is a raw `BlockStamp` followed by planar samples. Pops interleave on the consumer side.
  - The processor's arm and disarm, play-head stamping and sequence numbering.
  - The instance UUID, its saved state, and the "Probe ID" parameter (`probe_id`, 0 to 0xFFFFF, not automatable).
  - clang-tidy: `probe/.clang-tidy`, `probe/tests/.clang-tidy` and `tools/check-tidy.sh`.

## Tests State

| Check | Result |
| --- | --- |
| `ProbeCoreTests` (ring) | 13/13 pass, including the 10^6-block two-thread stress test |
| `ProbeTests` (processor) | 19/19 pass, including zero allocations armed and disarmed |
| `ProbeFrameContract`, `tests/contracts/run.sh` | pass |
| pluginval at strictness 5 | VST3 and AU pass; auval passes; universal binaries confirmed |
| Build warnings, clang-format, clang-tidy | 0 warnings; 12 files formatted; 7 files clean |

To rerun clang-tidy, use `FETCHCONTENT_BASE_DIR=$PWD/probe/build/_deps tools/check-tidy.sh`. It configures `build/tidy` as a single-architecture build, because clang-tidy can't read the universal build's two `-arch` flags.

## Stash/Pending Edits

The Phase 1 GREEN changes are uncommitted in the working tree on the developer's Mac. They're left out of this commit until the developer approves them.

- **Modified:**
  - `probe/src/CaptureRing.h`
  - `probe/src/PluginProcessor.{h,cpp}`
  - `probe/tests/AllocationCounter.{h,cpp}`
  - `probe/tests/IdentityTest.cpp`
  - `probe/tests/ProcessorCaptureTest.cpp`
  - `probe/tests/core/CaptureRingTest.cpp`
  - `probe/tests/contracts/ProbeFrameTest.cpp`
- **New:**
  - `probe/.clang-tidy`
  - `probe/tests/.clang-tidy`
  - `tools/check-tidy.sh`
- **Test edits in GREEN were for clang-tidy only.** They switch to `std::bit_cast` comparisons, make `ScopedAllocationCount` count from where it starts, and tidy casts. No assertion was weakened.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 1`.
2. Get the developer's approval for GREEN. Then commit it as `fix(probe): implement capture ring, armed capture and probe identity to pass tests (TDD GREEN)`, with clang-tidy in the same commit.
3. Present the Phase 1 success criteria in `plan.md` with the evidence above. Check the boxes only after the developer confirms them.
4. Start Phase 2 (sender thread, socket, contract additions) with `/leap-dev Phase 2`. It must also:
   - keep the sender from popping while `prepareToPlay` re-prepares the ring
   - snap the Probe ID parameter back when a host writes to it
   - make `instanceId_` safe to read from the sender thread
5. Before pushing, `ci.yml` needs a clang-tidy job. The plan puts it in Phase 5, but it can come earlier.
