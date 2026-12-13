# F3 Probe Raw-Mode Capture Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-09

---

## Quick Summary

F3 makes the probe stream time-stamped audio over loopback TCP to a capture receiver in the analyzer, which writes one WAV per probe, all aligned on song position. It also settles probe-to-track identity, latency compensation and the transport choice.

## Executive Summary

Every measurement after F3 compares tracks over the same window: masking, relative level, reference deltas. That only works if audio from several probes lines up to the sample. Nobody knows yet whether Live's play head gives each probe a position that allows this, and that is the project's biggest technical risk. F3 is the spike that answers it. It is placed early so the ADR-003 fallback, a Max for Live `plugin~` probe, is still cheap if the answer is no.

F3 is usable on its own: press play in Live, run one command, and get each probed track's loop as a WAV without exporting stems.

**Spec:** the goal, "Touches" and "Done when" of [F3 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f3-probe-raw-mode-capture-risk-spike), the protocol in §4.2 and [`PROTOCOL.md`](../../../../schemas/probe-protocol/v0/PROTOCOL.md), the probe and capture-alignment rows of §5, and §6 questions 1, 2, 4 and 5. On any conflict, `docs/IMPLEMENTATION.md` wins.

## Risk and Complexity Assessment

**Overall Risk:** HIGH

- **Live's play head may not line up.** It's unknown whether Live reports a play-head position that lines up across tracks, both in general and with latency-adding devices before a probe. If it doesn't, and nothing can correct it, the fallback is a Max for Live probe.
- **Track identity may not be readable.** A probe can't learn its track. The candidate fix, a read-only parameter that the Live API can read, depends on Live showing that parameter without Configure Mode, in both VST3 and AU. That hasn't been checked.
- **Some checks can't run in CI.** The in-Live checks are manual, and only on macOS (Decision 9).

**Overall Complexity:** HIGH

- **A lock-free capture path.** The probe needs a lock-free SPSC ring, a sender thread, a socket client that reconnects, and state saved with the plug-in, all without touching the audio thread's real-time rules.
- **A new receiver.** The analyzer needs an asyncio server that handles many probes, detects gaps and loop wraps, and writes aligned WAVs.
- **A new harness host.** It needs a scripted play head and has to run end to end in CI on two operating systems.

## Objectives

1. Meet the F3 "Done when" in §3, with Windows in Live deferred (Decision 9).
2. Settle §6 questions 1, 2 and 4, and set the F3 part of question 5, recording each answer in `docs/IMPLEMENTATION.md`.
3. Decide early whether to go ahead with the JUCE probe or fall back to `plugin~`, based on measured offsets in Live rather than assumptions.

## Requirements

### Functional Requirements

- **REQ-1: Ring buffer.**
  - A lock-free single-producer, single-consumer ring copies each block's samples and play-head stamp off the audio thread.
  - It is sized in `prepareToPlay` for the sample rate and the maximum block size, so `processBlock` never allocates.
  - When the ring is full, the block is dropped and counted, never waited on.
- **REQ-2: Pass-through.**
  - `processBlock` stays bit-exact. Capture only reads the buffer.
  - When the probe is disarmed, the audio thread does no more than check one atomic flag.
- **REQ-3: Sender thread.**
  - It drains the ring into audio frames using `Protocol.h`, one frame per host block.
  - It connects to the analyzer as a TCP client on `127.0.0.1` (Decision 1).
  - It sends `handshake` first, then answers `arm`, `disarm` and `ping`.
  - It sends a `heartbeat` with the drop counter about once a second while armed.
  - It reconnects with backoff when the analyzer isn't running.
- **REQ-4: Instance identity.**
  - Each probe makes a `probe_instance_id` UUID when it's first created and saves it in the plug-in state, so it survives a reload.
  - A duplicated probe gets a new UUID (Decision 3).
- **REQ-5: Track identity (§6 Q1).**
  - The probe exposes a read-only identity parameter derived from its instance ID (Decision 3).
  - In Live 11 on macOS, the parameter must be readable through the Live API without Configure Mode, in both VST3 and AU.
  - The check uses a throwaway Max for Live patch. The real mapping is the companion's `probe_map` in F7.
- **REQ-6: Capture receiver.** `mixcompanion.capture` provides an asyncio TCP server that:
  - accepts any number of probes
  - checks each frame and message against the F2 contracts
  - arms and disarms probes
  - records sequence gaps, drops and heartbeats per probe
- **REQ-7: Alignment and WAV output.**
  - The receiver places every frame by its `time_in_samples`.
  - It finds the song range that every armed probe covered and writes one float32 WAV per probe over exactly that range, named by probe instance ID.
  - It fills gaps with silence and reports them.
  - It refuses a capture when the probes' sample rates differ.
  - A JSON sidecar records, per probe:
    - start sample, length and sample rate
    - gaps and drops
    - latency offset applied
    - tempo range
- **REQ-8: Transport changes.**
  - **Loop wrap:** detected when `time_in_samples` goes backwards while playing. The receiver ends the pass there.
  - **Tempo changes:** they don't move sample positions, so they don't break alignment.
  - **Block-size changes:** variable block sizes, and a new `prepareToPlay` with a different maximum, are handled without dropping audio.
  - **Pre-roll and stopped transport:** samples with `is_playing = 0` are left out.
- **REQ-9: Latency compensation (§6 Q2).**
  - Measure in Live whether a latency-adding device before one probe shifts its captured audio against a probe with nothing before it.
  - If it does, apply a per-probe offset before alignment and record where the offset comes from (Decision 5).
- **REQ-10: Capture CLI.**
  - A command (for example `uv run mixcompanion-capture --out <dir>`) waits for probes, arms them once the transport plays, records one loop pass (or `--seconds N` when the loop is off), disarms them, and writes the WAVs and the sidecar.
  - It doesn't control Live's transport. That comes in F8.
- **REQ-11: Harness host.**
  - A JUCE console app in `probe/harness/` runs the probe's processor with a scripted fake play head and a generated test signal. The script covers loop wraps, a tempo change and block-size changes.
  - It streams to the real receiver over TCP.
  - An end-to-end test checks the received audio against the input bit for bit, and checks the probe's output against its input bit for bit.

### Non-Functional Requirements

- **Real-time safety.** The audio thread does no allocation, locks, syscalls or logging. Catch2 tests run the capture path under an allocation-counting hook, and a code review checks the rest.
- **Bandwidth.** A set of at least 8 stereo probes at 48 kHz (about 3 MB/s) streams with no drops on the developer's Mac at a 128-sample buffer.
- **Idle cost.** Disarmed probes send nothing but the handshake and pings. The sender thread sleeps rather than spins.
- **Static analysis.** clang-tidy comes in now that the probe has real code (F1 Decision 10). Its rules focus on correctness, with no style rules that conflict with clang-format.
- **Licenses.** Every new dependency gets a `THIRD_PARTY.md` row. The receiver is expected to need `soundfile` and `numpy`.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`. The receiver, the aligner and the WAV writer are covered by unit tests, and the aligner also has property tests (hypothesis).
- Catch2 tests for the ring buffer: wrap, full (drop and count), empty, variable block sizes, and a two-thread stress test.
- Catch2 tests for frame building from ring contents: the output decodes back to the input with `Protocol.h`.
- Python tests for the receiver:
  - handshake order and out-of-order messages
  - invalid frames, which drop the connection and are logged
  - sequence gaps
  - loop-wrap splitting
  - mismatched sample rates
  - several probes with staggered starts
- The harness host end-to-end test runs in CI on macOS and Windows (§5 "Probe" gate).
- **Click alignment in Live, on macOS only and manual.** This is the §5 "Capture alignment" gate:
  - two probes on two tracks fed the same click
  - buffer sizes 64, 256 and 1024 at 48 kHz, plus 44.1 kHz at one buffer size
  - one run with a latency-adding device before one probe
  - offsets measured by cross-correlation with a script in `tools/`, with the results recorded in the completion summary

### Documentation Requirements

- Structured comments on the probe's capture classes and the receiver's public API.
- `probe/README.md` and a capture section in the analyzer docs explain how to:
  - install the probe
  - run the receiver
  - capture a loop
  - read the sidecar
- `PROTOCOL.md` gets a dated note for the transport choice (Decision 1) and any minor-version message change.
- `docs/IMPLEMENTATION.md` gets dated updates for:
  - the answers to §6 Q1, Q2 and Q4, and the F3 part of Q5
  - the deferred Windows check in Live, under F3 in §3 (Decision 9)

## Success Criteria

- [x] Two probes fed the same click in Live 11 on macOS line up within the Decision 6 tolerance at every buffer size tested, including with a latency-adding device before one of them.
- [x] Capture survives loop wrap, tempo changes and buffer-size changes, both in the harness host test and in Live.
- [x] The harness host end-to-end test passes in CI on macOS and Windows: what the receiver gets is bit-exact, and pass-through is bit-exact.
- [x] Probe-to-track identity is shown to work in Live 11 on macOS, in VST3 and AU, or the failure is recorded with the next option.
- [x] Ring buffer, framing and receiver tests pass, and coverage meets the Level 1 baseline.
- [x] pluginval at strictness 5, `tests/contracts/run.sh` and `tools/check_third_party.py` still pass.
- [x] The §6 answers and the Windows deferral are recorded in `docs/IMPLEMENTATION.md`.
- [x] The Decisions below hold, or any change is recorded here.

## Decisions

The developer has Live 11 Suite on macOS only, and left the alignment tolerance to the agent's judgement on 2026-12-09.

1. **Transport (§6 Q4): loopback TCP on `127.0.0.1`.**
   - The default port is 47800, and both ends can be configured to use another one.
   - TCP works the same on macOS and Windows. A 16-track stereo set is about 6 MB/s, far below what loopback can carry.
   - Shared memory and pipes are not used unless the bandwidth test (NFR) fails.
   - `TCP_NODELAY` is set on both ends.
2. **Who connects:** the analyzer listens and the probes connect as clients. That way probes can be added or reloaded at any time, and there is a single port to configure.
3. **Identity parameter (§6 Q1):**
   - **The parameter:** the probe exposes a non-automatable "Probe ID" parameter. Its value encodes a 20-bit tag taken from the instance UUID.
     - A float parameter can't hold a whole UUID, and a 20-bit value survives float storage exactly.
     - The handshake carries the full UUID. A minor version adds the tag to the handshake.
   - **Tag collisions:** the receiver reports two probes with the same tag. With 20 probes the chance of a collision is about 0.02%.
   - **Duplicated probes:** a duplicated probe brings its source's saved state, including the UUID. The receiver spots the clash when both connect with the same UUID. The second probe to connect is told to make a new UUID, through a new `reassign_id` control message added as a minor version.
   - **If Live hides the parameter:** if Live doesn't show it without Configure Mode, the next option to try is the parameter's display string, then the plug-in's name.
4. **Ring and frames:**
   - **Ring size:** the ring holds at least 2 seconds of audio at the current sample rate and channel count.
   - **What a slot holds:** each block's header (sequence, `time_in_samples`, `ppq_position`, tempo, `is_playing`, frame count) and its samples.
   - **Frames:** the sender sends one frame per host block (no batching in F3).
5. **Latency compensation (§6 Q2): measure first, then choose.**
   - **Measure.** The first in-Live phase measures the offset with a latency-adding device before one probe.
   - **If Live already compensates:** if the offset is 0 within tolerance, Live's play head is already compensated, and nothing more is needed.
   - **If it doesn't:** if the offset equals the upstream device latency, the receiver applies a per-probe offset. The source for that offset is the first of these that works:
     1. the Live API's device latency, read by F7
     2. a calibration impulse
     3. a manual offset
   - **Recording the result:** F3 records which source works and implements the offset input. The automatic source waits for F7 if it needs the Live API.
6. **Alignment tolerance: ±1 sample.**
   - In Live: ±1 sample, at 44.1 and 48 kHz and at every buffer size tested, after any Decision 5 compensation.
   - In the harness host: 0 samples, since there the play head is exact by construction.
   - **Why ±1 sample:** masking and stereo measures compare signals at the phase level, and one sample (about 21 µs at 48 kHz) is below what those measures can resolve at mix frequencies. Any error that's a whole block, or the size of a latency, shows up clearly against this bound.
   - **Fallback trigger:** if Live can't meet ±1 sample, even with compensation, F3 stops and the developer chooses between a wider tolerance and the `plugin~` fallback.
7. **Window rules (F3 part of §6 Q5):**
   - **Overlap:** a capture covers only the song range common to every armed probe.
   - **Minimum length:** captures shorter than 1 second are refused.
   - **Tempo:** there's no tempo-based rule in F3. Bar-based sections, and how a section shorter than a bar is handled, wait for F8.
   - **Updated 2026-12-11 (Phase 4):** Live 11's `time_in_samples` does depend on tempo. Live derives it from the beat position at the current tempo, so it jumps whenever the tempo changes, even though the audio has no break (see `phase-4-results.md`).
     - **Placement:** the aligner anchors each probe's pass at the host position of its first block. From there it places blocks end to end. It re-anchors on the host position only after a stop or a sequence gap, and only lost frames become gaps.
     - **Wraps:** a loop wrap is detected when `ppq_position` goes backwards, not `time_in_samples`, since a tempo increase also moves `time_in_samples` backwards.
     - **Limits:** under a tempo change, a capture's song positions are counted samples from the anchor, not Live's beat-derived positions. The developer almost always works at a constant tempo, so mapping bars to samples under tempo changes waits for F8.
8. **WAV format:** 32-bit float WAVs at the probe's sample rate with the probe's channel count, written with `soundfile`. Float keeps the captured samples bit-exact for the end-to-end test.
9. **Windows in Live: deferred.** The developer has Live 11 Suite on macOS only.
   - **What Windows still gets:** the Windows build, pluginval and the harness host test run in CI.
   - **What's deferred:** the in-Live checks on Windows (click alignment and identity) wait until a Windows Live install is available, and before F12 at the latest.
   - **Where it's recorded:** a dated update under F3 in §3.
10. **Harness host design:**
    - **What it links:** the harness links the probe's JUCE shared-code target directly, not a built VST3. This tests the processor and the sender without a plug-in format host. pluginval already covers the format layer.
    - **The play head:** it is a scripted `AudioPlayHead` that reads a small JSON script of segments. Each segment gives its block sizes, tempo and loop points.
11. **Where the tools go:**
    - **Click test:** the cross-correlation offset script is `tools/measure_alignment.py`. It runs on WAVs the capture CLI wrote, so it can be rerun on recorded captures.
    - **Test Live set:** the click set is kept out of the repo, and the steps to rebuild it are in the docs.

## Open Questions

None.

## Constraints

- **Hard rules in `CLAUDE.md`:**
  - The audio thread does no allocation, locks or I/O.
  - Pass-through is bit-exact.
  - Nothing is ever written to the Live set.
  - `schemas/` is the source of truth, and generated code is never hand-edited.
- **Contracts:** F2's contracts may change only by minor-version additions, regenerated with the codegen command.
- **Earlier decisions:** F1 Decisions 3–6 still hold. JUCE stays pinned, the probe identity stays fixed, macOS builds stay universal, and pluginval runs at strictness 5.
- **CI:** CI builds use `--parallel` with a number, never bare (from the PR #3 fix).
- **Submodule:** `leap/` isn't edited.

## Assumptions

- JUCE's `AudioPlayHead::getPosition()` in Live 11 reports `timeInSamples`, `ppqPosition`, `bpm` and `isPlaying` on every block.
- Loopback TCP isn't blocked by macOS's firewall for a process listening on `127.0.0.1` only.
- The developer can build a short Live 11 test set (click on two tracks and a latency-adding device) for the manual checks.

## Out of Scope

- **Companion device work.** That includes `probe_map`, LOM reading and transport control (F7–F8). F3's identity check uses a throwaway patch.
- **Measurements and reports.** No measurements or report fields beyond the capture sidecar. That's F4 and later.
- **Fader and pan.** Applying the fader and pan from the snapshot (§6 Q3).
- **Feature mode and feature frames.** That's F11.
- **Frame batching and shared memory**, unless the bandwidth NFR fails.
- **Windows in Live** (Decision 9).
- **Signing and notarization.** That's F12.
