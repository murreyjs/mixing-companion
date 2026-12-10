# F3 Probe Raw-Mode Capture Handoff

**Date:** 2026-12-09

---

## Active Branch & Last Commit

- **Branch:** `murreyjs/f3-probe-raw-capture`.
- **Last commit before this handoff:** `5e4ad3f` (Phase 2 TDD RED).
- **Phase 1:** done. GREEN is `81f702c`, and the criteria were ticked in `4aa6cfe`.
- **Push state:** nothing on this branch has been pushed since `fb6798f`.

## Current Status

- **Phase 2 RED:** approved and committed as `5e4ad3f`.
- **Phase 2 GREEN:** implemented, and every check passes, but **the developer hasn't approved it yet, and it is not committed** (see Stash/Pending Edits).
- **What GREEN contains:**
  - **Contracts 0.2.0:** `handshake.probe_tag`, plus a new `reassign-id.schema.json` added to `analyzer-message`. The types are regenerated, and the `PROTOCOL.md` message list is updated.
  - **`probe/src/AudioFrameWriter.h`:** encodes ring blocks as audio frames.
  - **`CaptureRing::isEmpty()`.**
  - **`probe/src/ProbeMessages.cpp`:** the handshake, pong and heartbeat builders and a strict control parser.
  - **`probe/src/Sender.{h,cpp}`:** the sender thread. It reads `MC_PROBE_PORT` (default 47800; 0 means never connect), reconnects with backoff, disarms on any disconnect, and puts the Probe ID parameter back after host writes.
  - **`configureSocket`:** sets `SO_NOSIGPIPE` on macOS and a 2 s send timeout, because JUCE sets neither.
  - **Processor:**
    - `streamLock_` guards the ring re-prepare.
    - `prepareToPlay` waits up to 500 ms for the sender to flush the ring.
    - `identityLock_` guards `instanceId_`.
    - The sender is stopped first in the destructor.
- **Test edits in GREEN.** No assertion was weakened.
  - **`AudioFrameWriterTest`:** fixed dangling `Block::pointers` from copied blocks. `Block` is now move-only.
  - **The arm-and-stream allocation check:** buffers are built before the counting scope opens.
  - **New deterministic test:** checks the socket options with `getsockopt`. It fails without `SO_NOSIGPIPE`. This replaced a racy end-to-end version that passed even without the fix.

## Tests State

| Check | Result |
| --- | --- |
| `ctest` | 3/3 suites pass, 5 runs in a row |
| `ProbeTests` by tag | identity 6, capture 10, pass-through 3, messages 9, sender 16: all pass |
| `ProbeCoreTests` | 18/18 pass |
| `tests/contracts/run.sh` | passes: drift checks, Python (385), TypeScript, C++ |
| Analyzer | ruff, format and pyright clean; 386 tests pass, 98% coverage |
| pluginval at strictness 5 | VST3 and AU pass |
| Build warnings, clang-format, clang-tidy | 0 warnings; 21 files formatted; 12 files clean |

To rerun clang-tidy, use `FETCHCONTENT_BASE_DIR=$PWD/probe/build/_deps tools/check-tidy.sh`.

## Stash/Pending Edits

The Phase 2 GREEN changes are uncommitted in the working tree on the developer's Mac. They're left out of this commit until the developer approves them.

- **Modified:**
  - `probe/CMakeLists.txt`
  - `probe/src/AudioFrameWriter.h`
  - `probe/src/CaptureRing.h`
  - `probe/src/PluginProcessor.{h,cpp}`
  - `probe/src/ProbeMessages.{h,cpp}`
  - `probe/tests/SenderTest.cpp`
  - `probe/tests/core/AudioFrameWriterTest.cpp`
  - `schemas/probe-protocol/v0/PROTOCOL.md`
  - `schemas/probe-protocol/v0/{analyzer-message,handshake}.schema.json`
  - the generated files under `analyzer/src/mixcompanion/contracts/generated/` and `companion/src/contracts/generated/`
- **New:**
  - `probe/src/Sender.{h,cpp}`
  - `schemas/probe-protocol/v0/reassign-id.schema.json`
  - `analyzer/.../generated/probe_protocol/v0/reassign_id_schema.py`
  - `companion/.../generated/probe-protocol/v0/reassign-id.schema.d.ts`

## Open Risks

- **Windows is untested.** The Windows socket code (`winsock2.h`, `SO_SNDTIMEO` in `Sender.cpp` and `SenderTest.cpp`) hasn't been compiled. CI's Windows job will be its first build.
- **Probe ID is written from the sender thread,** as the plan says. Watch how Live reacts in Phase 4.
- **`juce::JSON` leniency:** it ignores text after the root object, and a nonce beyond 64 bits wraps. Both are documented in `ProbeMessages.h`.

## Next Actions

1. Run `/leap-resume`, then `/leap-dev Phase 2`.
2. Get the developer's approval for GREEN. Then commit it as `fix(probe): implement sender thread, socket and contract additions to pass tests (TDD GREEN)`.
3. Present the three Phase 2 success criteria in `plan.md` with the evidence above. Check the boxes only after the developer confirms them.
4. Start Phase 3 (capture receiver, aligner and CLI in `analyzer/`) with `/leap-dev Phase 3`. The receiver should send `reassign_id` to the second probe that connects with a UUID already in use.
5. Before pushing, `ci.yml` needs a clang-tidy job. The plan puts it in Phase 5, but it can come earlier. Pushing will also give the Windows build its first run.
