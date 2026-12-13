# F3 Probe Raw-Mode Capture Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-09

---

## Overview

The plan builds the capture path from both ends, then answers the risk question in Live as early as possible.

- **Phases 1–2 (probe):** the probe's real-time side (ring buffer, identity), then its sender thread and socket.
- **Phase 3 (analyzer):** the receiver, the aligner, the WAV writer and the capture CLI. These are tested against a Python fake probe, so they're proven before Live is involved.
- **Phase 4 (in Live):** the go/no-go spike. It covers click alignment, latency compensation, the identity parameter and bandwidth.
- **Phase 5:** the harness host and its CI test.
- **Phase 6:** documentation and the `docs/IMPLEMENTATION.md` updates.

The spec is F3 in `docs/IMPLEMENTATION.md` §3. The choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. Catch2 tests come before probe code, and pytest tests come before analyzer code. Contract changes start with fixtures, as in F2. Phase 4 is measurement, not code: its "tests" are the alignment script's results against the Decision 6 tolerance.

### Overall Assessment

- **Complexity:** HIGH.
  - Lock-free real-time code, two threads and a socket in the probe.
  - An async multi-client server and a sample-accurate aligner in the analyzer.
  - A new harness host running in CI on two operating systems.
- **Risk:** HIGH. Everything depends on Live's play head lining up (Phase 4). The phases before Phase 4 are kept as small as they can be while still letting that test run.

## Phase 1: Ring buffer and capture on the audio thread

### Goals

- A lock-free SPSC ring carries each block's stamp and samples off the audio thread (REQ-1).
- `processBlock` stays bit-exact, and costs one atomic load when the probe is disarmed (REQ-2).
- Each probe has a saved instance UUID and a read-only "Probe ID" parameter (REQ-4, Decision 3).
- clang-tidy is on for the probe.

### Approach

- **`probe/src/CaptureRing.h`.** It has no JUCE dependency, like `Protocol.h`, so the tests don't need the plug-in build.
  - **The ring:** a byte ring with acquire/release indices.
  - **Slot layout:** each slot is a fixed `BlockStamp` header followed by `frames × channels` interleaved `f32`.
  - **Sizing:** `prepare(sampleRate, maxBlock, channels)` allocates at least 2 s of audio (Decision 4), off the audio thread.
  - **API:** `tryPush` returns false and bumps an atomic drop counter when the ring is full. `tryPop` copies one block out.
- **In `PluginProcessor`:**
  - It reads the play head with `getPlayHead()->getPosition()` and fills a `BlockStamp`.
  - The sequence number counts blocks since arm.
  - `isPlaying` is stored as it comes. When the play head reports no time, the block is still counted but marked not playing.
  - It pushes the stamp and samples only when `armed_` is set.
- **Probe ID:**
  - **UUID:** `probe_instance_id` is made in the constructor and replaced by `setStateInformation` when the plug-in has saved state.
  - **Parameter:** "Probe ID" is an `AudioParameterInt` from 0 to 2^20 − 1 with automation off. It's set from the UUID's last 20 bits.
  - **Host writes:** the probe ignores them by resetting the value from the sender thread, never from the audio thread.
- **clang-tidy:**
  - **Configuration:** a `.clang-tidy` at `probe/` with `bugprone-*`, `concurrency-*`, `cppcoreguidelines-*` (minus the style checks), `performance-*` and `readability-*`. The readability checks that clash with clang-format or JUCE's macros are turned off.
  - **Where it runs:** on `probe/src` and the tests, through `tools/check-tidy.sh`.
  - **Which job:** a CI job is added in Phase 5, together with the other new CI work.

### Testing

- **Catch2 ring tests in `probe/tests/`:**
  - empty pop
  - push then pop round trip
  - wrap across the end of the buffer
  - full ring drops the block and counts it
  - variable block sizes up to the maximum
  - `prepare` with a larger maximum
  - a two-thread stress test: 10^6 blocks, with the sequence numbers checked to be unbroken apart from counted drops
- **Allocation test:** a global `operator new` counting hook in a test-only target. It asserts that `processBlock` makes zero allocations when armed and when disarmed.
- **Pass-through:** `PassThroughTest` is extended so the probe passes audio bit-exact while armed.
- **Identity:** state save and restore keeps the UUID, and the Probe ID parameter matches the UUID's last 20 bits.

### Success Criteria

- [x] Ring, allocation, pass-through and identity tests pass.
- [x] The probe builds on macOS (VST3 and AU) and passes pluginval at strictness 5 locally.
- [x] clang-tidy runs clean on `probe/src` and the tests.

### Explicitly Deferred

- The sender thread and socket, and making `armed_` respond to anything (Phase 2).
- The clang-tidy CI job (Phase 5).

**Rationale:** the real-time rules are the probe's hardest constraint. Testing the ring and the audio-thread path alone keeps threading bugs out of the socket work.

**Complexity:** HIGH. Lock-free memory ordering and getting the allocation hook right.

---

## Phase 2: Sender thread, socket and contract additions

### Goals

- The probe connects to the analyzer, sends `handshake`, obeys `arm`, `disarm` and `ping`, and streams audio frames and heartbeats (REQ-3).
- The contracts gain the identity tag and `reassign_id` (Decision 3).

### Approach

- **Contracts first, as a minor version.**
  - **Handshake:** gets an optional `probe_tag` (an integer from 0 to 2^20 − 1).
  - **Analyzer messages:** get `reassign_id`.
  - **Order:** fixtures are written first, then codegen, then `tests/contracts/run.sh`.
- **`probe/src/Sender.{h,cpp}`:**
  - **The thread:** a `juce::Thread`.
  - **The socket:** a `juce::StreamingSocket` to `127.0.0.1:<port>`. The port is 47800 by default and can be overridden by the `MC_PROBE_PORT` environment variable for tests.
  - **Reconnect:** backoff from 0.25 s to 2 s.
  - **Reading:** it reads with a short timeout and parses JSON control messages with `juce::JSON`.
  - **Arming:** `arm` and `disarm` set `armed_` and reset the sequence number and drop counter.
  - **Sending:** it drains the ring into `Protocol.h` audio frames, and sends a `heartbeat` with the drop counter every second while armed.
  - **Shutdown:** it stops and joins cleanly in the processor's destructor.
- **`reassign_id`:** makes a new UUID and tag, updates the parameter, and sends a fresh `handshake`.
- **Small units for testing:** the handshake builder and the control-message parser are separate functions, so they can be unit-tested without a socket.

### Dependencies

- Phase 1.

### Testing

- **Contracts:** new valid and invalid fixtures pass in Python, TypeScript and C++, and the codegen drift check passes.
- **Catch2:**
  - the handshake JSON validates against the schema's fixture shape
  - the control parser accepts `arm`, `disarm`, `ping` and `reassign_id`, and rejects anything else
  - the frame builder output decodes to the ring contents with `Protocol.h`
- **Catch2 socket test:**
  - an in-test loopback server on an ephemeral port receives the handshake, sends `arm`, and receives frames whose samples match what was pushed
  - disconnecting and reconnecting gives a fresh handshake

### Success Criteria

- [x] Contract additions pass `tests/contracts/run.sh` and the drift check.
- [x] Sender unit and loopback socket tests pass.
- [x] Pass-through and allocation tests still pass with the sender running.

### Explicitly Deferred

- Any Python consumer of the stream (Phase 3).

**Rationale:** with the probe end complete and tested against a C++ loopback server, Phase 3 can build the receiver against a real wire format.

**Complexity:** HIGH. Thread lifetime inside a plug-in that hosts create and destroy freely.

---

## Phase 3: Capture receiver, aligner and CLI

### Goals

- `mixcompanion.capture` is an asyncio server that handshakes, arms and records many probes (REQ-6).
- An aligner writes aligned float32 WAVs and a sidecar, handling gaps, loop wraps, tempo and block sizes (REQ-7, REQ-8, Decisions 7 and 8).
- `mixcompanion-capture` CLI (REQ-10), plus `tools/measure_alignment.py` for Phase 4.

### Approach

- **Modules under `analyzer/src/mixcompanion/capture/`:**
  - `stream.py`: reads length-prefixed frames from an `asyncio.StreamReader` using `contracts/probe_frame.py`.
  - `session.py`: tracks one probe's state. It holds the handshake and checks message order, and it records sequence gaps, drops and blocks.
  - `server.py`: listens on `127.0.0.1:47800`, accepts any number of probes, detects UUID clashes and sends `reassign_id`, and arms or disarms probes on request.
  - `align.py`: pure functions, with no I/O.
    - **Per probe:** it orders blocks by `time_in_samples`, drops blocks where `is_playing` is 0, and splits passes where the time goes backwards.
    - **Across probes:** it takes the range of the first full pass that every armed probe covers, and applies the per-probe latency offsets (all 0 until Phase 4).
    - **Output:** per-probe arrays, with silence over gaps.
  - `writer.py`: writes WAVs with `soundfile` (32-bit float) and the JSON sidecar.
- **Loop-pass rule for the CLI:**
  1. Arm all probes.
  2. Wait for `is_playing`.
  3. Record from the first loop wrap to the next one, so the pass is complete.
  4. Disarm.
- **`--seconds N` mode:** records N seconds after playback starts, for when the loop is off.
- **`tools/measure_alignment.py`:**
  - **Input:** two WAVs and a sidecar.
  - **Method:** cross-correlation by FFT, refined to a sub-sample offset by parabolic peak interpolation.
  - **Output:** the offset in samples and whether it's within the Decision 6 tolerance.
- **Fake probe for tests:** `analyzer/tests/capture/fake_probe.py`, an asyncio client that uses the Python frame codec.
- **New dependencies:** `numpy`, `soundfile`, and `hypothesis` (dev). Each gets a `THIRD_PARTY.md` row.

### Dependencies

- Phase 2's contract additions. The Python side doesn't need the C++ probe.

### Testing

- **`align.py` unit tests:**
  - staggered starts
  - gaps
  - loop wrap
  - pre-roll (negative time)
  - stopped blocks
  - mismatched sample rates (refused)
  - captures under 1 s (refused)
  - block-size changes in the middle of a stream
- **`align.py` property tests (hypothesis):** for any block-size schedule and start offsets, two probes carrying the same signal give WAVs that are bit-identical over the common range.
- **Server tests with fake probes:**
  - handshake-first order is enforced
  - invalid frames drop the connection
  - a UUID clash triggers `reassign_id`
  - arm, disarm and heartbeat bookkeeping
- **CLI end to end against fake probes:** WAV contents are bit-exact, and the sidecar fields are correct.
- **`measure_alignment.py` checks:**
  - it finds known integer and fractional offsets in generated clicks to within 0.1 samples
  - it reports a failure past ±1 sample

### Success Criteria

- [x] Receiver, aligner, writer and CLI tests pass, with coverage at or above the Level 1 baseline (the analyzer stays near its current 98%).
- [x] `measure_alignment.py` tests pass.
- [x] ruff, pyright and `check_third_party.py` pass.

### Explicitly Deferred

- Automatic latency sources (Phase 4 decides; F7 may own them).
- Bar-based sections (F8).

**Rationale:** with the receiver complete before Phase 4, a bad result in Live can be pinned on Live, not on the receiver.

**Complexity:** MEDIUM. The aligner's edge cases (gaps, wraps, staggered starts) are where the bugs will be, so they get property tests.

---

## Phase 4: In-Live spike (go/no-go)

### Goals

- Measure alignment in Live 11 on macOS against ±1 sample (Decision 6).
- Answer latency compensation (§6 Q2, Decision 5).
- Check that the Live API can read the identity parameter (§6 Q1, REQ-5).
- Run the bandwidth check (NFR).

### Approach

- **Test set.** The developer builds it, following steps in `probe/README.md`. It isn't committed.
  - Two audio tracks play the same click clip, each with an MC Probe at the end of its chain.
  - A third copy has a latency-adding device before its probe. The candidate is Live's Glue Compressor with Lookahead, or a known-latency plug-in.
  - A loop of 4 bars.
- **Click alignment runs.** Each run uses `mixcompanion-capture` and then `measure_alignment.py`:
  - buffer sizes 64, 256 and 1024 at 48 kHz, and 256 at 44.1 kHz
  - a tempo change inside the loop (tempo automation)
  - a buffer-size change between captures with Live running
  - the latency-device track against the plain tracks
- **Latency (Decision 5).**
  - **If the latency track's offset is 0:** record that Live compensates.
  - **If it equals the device latency:** add a manual `--offset <probe>=<samples>` option to the CLI. Then check whether Live 11's LOM exposes device latency, using a throwaway Max patch with `live.object`.
- **Identity.**
  - Load the VST3 and the AU on a track, and check that "Probe ID" shows up as a parameter without Configure Mode.
  - Read its value with a throwaway Max for Live patch, using `live.path` and `live.object` on the track's device parameters.
  - If Live hides it, try the Decision 3 fallbacks in order.
- **Bandwidth.** 8 stereo probes at 48 kHz and a 128-sample buffer for 60 s. The sidecars must show zero drops and gaps.
- **Recording the results:** in `kb/feature/murreyjs/f3-probe-raw-capture/phase-4-results.md`. That covers the offsets per run, the latency finding, the identity finding and the bandwidth numbers.

### Dependencies

- Phases 1–3. The developer runs Live, and the agent drives the capture and measurement commands.

### Testing

- The alignment script's verdict per run is the test. Each verdict is recorded in the results file.

### Success Criteria

- [x] Every run is within ±1 sample (after compensation, if any), or the fallback decision point below is taken.
- [x] The latency answer and its offset source are recorded. The offset option is implemented if one is needed.
- [x] The identity answer is recorded for VST3 and AU. (AU deferred to F12; see phase-4-results.md.)
- [x] The bandwidth check shows zero drops.

### Explicitly Deferred

- The Windows in-Live checks (Decision 9).
- The real `probe_map` in the companion device (F7).

**Rationale:** this is the question F3 exists to answer. Running it before the harness and documentation work means a no-go costs as little as possible.

**Risk:** HIGH. Live's play-head behaviour is unknown. See Decision Points.

---

## Phase 5: Harness host and CI

### Goals

- `probe/harness/` is a JUCE console host with a scripted play head, streaming to the real receiver (REQ-11, Decision 10).
- The end-to-end test runs in CI on macOS and Windows. The clang-tidy job is added.

### Approach

- **The harness app:**
  - **Target:** a `juce_add_console_app` target linking the probe's shared-code target.
  - **Play head:** `ScriptedPlayHead` reads a JSON script made of segments. Each segment has block sizes, tempo, and a loop start and end in samples.
  - **Input:** a generated test signal (a fixed seed, written to WAV by `tools/`).
  - **Run:** it runs `processBlock` in real-time-paced steps, since the sender thread must keep up, as it would in a host. It also checks that the output buffer equals the input.
- **The script covers:**
  - two loop wraps
  - a tempo change from 120 to 97 BPM
  - block sizes changing between 64, 480, 512 and 1024
  - a `prepareToPlay` with a new maximum
- **End-to-end runner:** `tests/e2e/capture.sh` (with PowerShell-friendly Python as the driver). It:
  1. starts the receiver on an ephemeral port
  2. runs two harness instances, each with its own probe, on the same script
  3. runs the capture CLI in `--seconds` mode
  4. checks that the WAVs equal the input over the captured range bit for bit, and that the two probes' offset is 0
- **CI:**
  - a new `capture-e2e` job on macOS and Windows that builds the harness with `--parallel 4`
  - a `clang-tidy` job on macOS

### Dependencies

- Phases 1–3. It doesn't depend on Phase 4, so it can start if Phase 4 is waiting on the developer's Live time.

### Testing

- The end-to-end test, run locally on macOS and then in CI.
- Harness script parsing gets Catch2 unit tests.

### Success Criteria

- [x] The end-to-end test passes locally and in CI on macOS and Windows.
- [x] The clang-tidy CI job passes.
- [x] All existing CI jobs stay green.

### Explicitly Deferred

- Hosting the built VST3 or AU in the harness. pluginval covers the format layer (Decision 10).

### Deviations (recorded 2026-12-13)

What Phase 5 shipped differs from the Approach above in four ways:

- **CI:** the end-to-end test is a step in the existing `probe` job on macOS and Windows, not a separate `capture-e2e` job. It reuses that job's JUCE build instead of compiling JUCE a second time.
- **One loop per script:** the play script has a single loop for the whole script rather than loop points per segment. Blocks never cross the loop point. One loop matches how Live loops and keeps the expected pass unambiguous.
- **Harnesses play from arm:** each harness waits until the analyzer arms its probe, plays the script once in real time, then waits for disarm. That keeps the two harnesses and the receiver in step without a shared clock.
- **Two scenarios instead of one script:**
  - `loop-live` covers the loop wraps, the tempo change, the block-size changes and the re-prepare, with Live-like `time_in_samples`.
  - `span-exact` covers `--seconds` mode at 44.1 kHz with exact positions.
  - The two loop wraps happen in `loop-live`: the first starts the captured pass and the second ends it.

**Rationale:** Live can't run in CI. The harness is how CI catches regressions in the capture path from F3 onward.

**Complexity:** MEDIUM. Running two harness processes, the receiver and a check across two operating systems in CI.

---

## Phase 6: Documentation and wrap-up

### Goals

- The docs and `docs/IMPLEMENTATION.md` updates listed under Documentation Requirements in goals.md.

### Approach

- **`probe/README.md`:** the capture architecture (ring, sender, threads), the port, how to install, and how to build the Phase 4 test set.
- **`analyzer/` docs:** running the capture CLI, the sidecar fields and `measure_alignment.py`.
- **`PROTOCOL.md`:** a dated transport note (loopback TCP, port, `TCP_NODELAY`, who connects) and the minor-version message additions.
- **`docs/IMPLEMENTATION.md`:**
  - dated answers to §6 Q1, Q2 and Q4, and the F3 part of Q5
  - a dated Windows-in-Live deferral under F3
  - the README "Status" line moved to "F3 done, F4 next"

### Dependencies

- Phases 4 and 5. The docs record their results.

### Testing

- The markdown linter (`check-md`) passes on every changed doc.
- A full local run of every check: analyzer, companion, contracts, probe and pluginval.

### Success Criteria

- [x] Every doc listed in goals.md is updated, and the linter passes.
- [x] The goals.md success criteria are ready for review at `leap-finish`.

### Explicitly Deferred

- Future enhancements listed in goals.md's Out of Scope.

**Rationale:** the docs record what Phase 4 found. That is F3's main output for later features.

---

## Risk Mitigation

### Live's play head doesn't line up

The capture rests on Live giving each probe a play-head position that lines up across tracks.

#### Mitigation

- **Measure it early:** Phase 4 runs as soon as the chain exists.
- **Keep the measurement trustworthy:** the receiver is proven bit-exact against fake probes first, so an offset can't come from F3's own code.
- **Fall back if needed:** see the decision point after Phase 4.

### The probe thread misbehaves inside Live

The sender thread or socket could stall, crash or leak when Live creates, destroys or duplicates probes.

#### Mitigation

- The Phase 2 lifetime tests cover these cases.
- Phase 4 includes adding, removing and duplicating probes while Live is running.
- Any crash is a blocker that gets fixed before the alignment runs.

### The harness is slow or flaky in CI

The harness job could be slow, or fail for reasons unrelated to the code.

#### Mitigation

- Builds use a bounded `--parallel`.
- The receiver uses ephemeral ports.
- The script is short, about 10 s of audio.
- When macOS runners aren't available, a re-run decides. That is a capacity problem, not a code failure (see the PR #3 handoff).

## Decision Points

### After Phase 2

- Continue if the C++ loopback test streams bit-exact frames.
- Reassess the TCP choice (Decision 1) only if the socket test shows timing problems.

### After Phase 4

- **Go:** every run is within ±1 sample, with or without a per-probe offset. Continue to Phase 5.
- **Stop and ask the developer** if offsets go past ±1 sample in a way the latency offset doesn't explain. This includes offsets that vary with buffer size, jitter between captures, or a play head that drifts. The options are:
  - a wider tolerance, recorded in goals.md
  - the `plugin~` fallback (ADR-003), which would replan F3
- **Identity fails:** if no Decision 3 fallback works, record it and continue. Identity then becomes a §6 Q1 follow-up owned by F7 rather than a blocker for capture.

### After Phase 5

- Continue to Phase 6 when CI is green on both operating systems, re-running for macOS runner capacity if needed.

## Notes

- The F2 contracts this builds on are `probe/src/Protocol.h`, `analyzer/src/mixcompanion/contracts/probe_frame.py` and `schemas/probe-protocol/v0/PROTOCOL.md`.
- Phase 4 needs the developer's time in Live. Phase 5 doesn't depend on it, so it can run alongside.
