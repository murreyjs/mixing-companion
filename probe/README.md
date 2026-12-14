# MC Probe

JUCE 8 plug-in that sits on a Live track and streams that track's audio to the analyzer (`docs/IMPLEMENTATION.md` §2, ADR-003). Since F3 it captures raw audio: while the analyzer has it armed, it sends every host block with its play-head stamp. `processBlock` never changes the buffer, so audio passes through bit-exact.

- Formats: VST3 on macOS and Windows, AU on macOS. macOS builds are universal (arm64 and x86_64).
- JUCE 8.0.17-security, fetched by CMake `FetchContent` and pinned by hash. To reuse the download across build folders, pass `-DFETCHCONTENT_BASE_DIR=<cache-dir>`.
- Identity (don't change once a Live set uses the probe): product `MC Probe`, manufacturer `Mixing Companion` (`Mxcp`), plug-in code `Mcpb`, bundle ID `com.mixingcompanion.probe`.

## Build and test

Needs CMake 3.22+ and Xcode (macOS) or Visual Studio 2022 (Windows). Run from the repo root:

```sh
cmake -S probe -B probe/build -DCMAKE_BUILD_TYPE=Release
cmake --build probe/build --config Release
ctest --test-dir probe/build -C Release --output-on-failure   # pass-through and contract tests
tools/check-format.sh                                          # clang-format check (--fix to apply)
```

Built plug-ins land in `probe/build/MCProbe_artefacts/Release/{VST3,AU}/`.

ctest runs three suites:

- `ProbeCore`: the capture ring and the message layer, with no JUCE dependency.
- `ProbeProcessor`: pass-through, allocation, identity, the sender over loopback, and the harness script and play head.
- `ProbeFrameContract`: the contract tests described below.

`tools/check-tidy.sh` runs clang-tidy on `src/`, `harness/` and the tests. It needs the build folder's `compile_commands.json`.

## Install

Build the probe, copy it where Live looks for plug-ins, and rescan plug-ins in Live's preferences. VST3 is the format to use. The AU builds and passes `auval`, but Live 11 hasn't loaded it yet (F3 deferred the in-Live AU check to F12).

```sh
cp -R "probe/build/MCProbe_artefacts/Release/VST3/MC Probe.vst3" ~/Library/Audio/Plug-Ins/VST3/
```

Put one MC Probe last in the device chain of each track you want to capture. It has no editor, and pass-through doesn't depend on the analyzer running.

## How capture works

Three parts move a block from Live to the analyzer (F3 goals REQ-1 to REQ-5):

1. **The audio thread (`PluginProcessor`).** `processBlock` leaves the buffer alone. When the probe is disarmed it checks one atomic flag and returns. When armed, it stamps the block and pushes the stamp and samples into the capture ring. The stamp holds a sequence number, `time_in_samples`, `ppq_position`, tempo, `is_playing` and the frame count. It never allocates, locks or does I/O.
2. **The capture ring (`CaptureRing.h`).** A lock-free single-producer, single-consumer ring.
   - `prepareToPlay` sizes it for at least 2 seconds at the current sample rate and channel count.
   - When a block doesn't fit, it is dropped and counted, never waited on. The block keeps its sequence number, so the receiver sees the gap.
3. **The sender thread (`Sender.cpp`).** The ring's only consumer.
   - It connects to the analyzer as a TCP client on `127.0.0.1` (JUCE sets `TCP_NODELAY`) and sends the handshake: the instance UUID, its 20-bit `probe_tag`, the sample rate and channel count.
   - It obeys `arm`, `disarm`, `ping` and `reassign_id`.
   - While armed, it sends one audio frame per host block (`AudioFrameWriter.h`, framed by `Protocol.h`) and a heartbeat with the drop count about once a second.
   - If the connection drops, it disarms and reconnects with backoff, from 0.25 s doubling to 2 s.

The analyzer listens and probes connect, so probes can be added or reloaded at any time. The wire format is in [PROTOCOL.md](../schemas/probe-protocol/v0/PROTOCOL.md).

**Port.** The default is 47800. Set `MC_PROBE_PORT` in the host's environment to use another one, and pass the same port to the analyzer with `--port`. `MC_PROBE_PORT=0` turns the sender off.

**Identity.** Each instance saves a UUID with the plug-in state. A duplicated probe arrives with its source's UUID. The analyzer spots the clash and sends `reassign_id`, and the probe makes a new UUID. The probe also exposes the tag as a "Probe ID" parameter, which the companion device reads through the Live API to match probes to tracks (§6 Q1, F7). From 0.1.1 the parameter is automatable, because Live 11 hides plug-in parameters that aren't. Automating it does nothing: the probe puts the value back whenever a host writes it.

## Click test set (F3 in-Live spike)

The F3 alignment runs use a small Live 11 set. It isn't committed. Rebuild it as follows.

1. **Install the probe.** Follow [Install](#install).

2. **Make the click clip.** This writes 8 seconds of single-sample clicks at 48 kHz: one every 0.5 s, with a louder one every 2 s. The peaks stay below 0 dBFS so the compressor in step 5 doesn't act on them.

   ```sh
   uv run --with numpy --with soundfile python - <<'EOF'
   import numpy as np, soundfile as sf
   rate = 48000
   click = np.zeros(rate * 8, dtype=np.float32)
   click[:: rate // 2] = 0.25
   click[:: rate * 2] = 0.5
   sf.write("click-48k.wav", click, rate, subtype="FLOAT")
   EOF
   ```

3. **Set Live up.** Turn on Options > Delay Compensation. Set the tempo to 120 BPM, and loop bars 1–5 (4 bars, 8 s at 120 BPM).
4. **Add the two plain tracks.** Make audio tracks A and B. Put the clip on both at bar 1 with Warp off, and set monitoring to Off. Put an MC Probe last in each chain.
5. **Add the latency track.** Make track C the same way, and put Compressor before its probe. Expand the device to reach Lookahead and set it to 10 ms. Set Threshold to 0 dB, Makeup to 0 dB and Dry/Wet to 100%.
6. **Note which probe is which.** Live doesn't show the Probe ID parameter, so read the probes from `capture.json` after the first capture. Track C is the probe that is late by the Lookahead (480 samples at 48 kHz). Probes keep their UUIDs across captures and reloads of the set.

To capture and measure, run from `analyzer/`:

```sh
uv run mixcompanion-capture --out ../captures/<run> --offset <C id>=480
uv run ../tools/measure_alignment.py ../captures/<run>/capture.json --a <id> --b <id>
```

Live doesn't move a probe's play head for latency before it on the track, so track C needs `--offset`. Leave it out to see the raw 480-sample offset. `captures/` is ignored by git. The Phase 4 runs and their results are in [`phase-4-results.md`](../kb/feature/murreyjs/f3-probe-raw-capture/phase-4-results.md).

## Harness host and end-to-end test

Live can't run in CI, so `harness/` builds `ProbeHarness`, a console host that hosts the probe's processor directly, with no plug-in format (pluginval covers the format layer):

```sh
ProbeHarness --script PLAY.json --signal SIGNAL.wav [--timeout SECONDS]
```

- **The play head.** `ScriptedPlayHead` reads a JSON play script: a sample rate, a maximum block size, an optional loop, and segments. Each segment gives its length, tempo and cycle of block sizes, and can re-prepare with a new maximum. Blocks never cross the loop point. `time_in_samples` is `exact`, or `live`, which derives it from the beat position at the current tempo the way Live 11 does.
- **A run.** The harness waits until the analyzer arms its probe, plays the script once in real time, and feeds each block the stereo signal at its song position. It checks every block's output against its input bit for bit, then waits for disarm.

`tests/e2e/capture.sh` runs the whole capture path, from the repo root. For each script in `tests/e2e/scripts/`, it starts `mixcompanion-capture` on an ephemeral port and two harnesses with their own probes. It then checks that both WAVs equal the seeded signal bit for bit over the captured range.

```sh
cmake --build probe/build --config Release --target ProbeHarness
tests/e2e/capture.sh                 # every script; --harness PATH picks the binary
```

- `loop-live.json`: loop mode at 48 kHz with Live-like positions. The captured pass covers block sizes 64, 480, 512 and 1024, a re-prepare with a new maximum, and a tempo change from 120 to 97 BPM.
- `span-exact.json`: `--seconds 2` at 44.1 kHz with exact positions.

CI runs it in the `probe` job on macOS and Windows, after ctest.

## Contract tests

`tests/contracts/` holds Catch2 tests that decode every probe frame fixture with `src/Protocol.h` (see [docs/contracts](../docs/contracts/README.md)). They don't need JUCE. `-DPROBE_BUILD_PLUGIN=OFF` builds only these tests and skips the JUCE download, so they build quickly on any OS:

```sh
cmake -S probe -B build/contracts -DPROBE_BUILD_PLUGIN=OFF
cmake --build build/contracts
ctest --test-dir build/contracts --output-on-failure
```

The default (`ON`) builds the plug-in and runs these tests as well. `tests/contracts/run.sh` at the repo root runs this build together with the Python and TypeScript contract tests.

## Plug-in validation

`tools/fetch-pluginval.sh` downloads pinned pluginval and prints its path. F1 requires strictness level 5:

```sh
PV=$(tools/fetch-pluginval.sh)
"$PV" --strictness-level 5 --validate-in-process --skip-gui-tests \
  "probe/build/MCProbe_artefacts/Release/VST3/MC Probe.vst3"
```

macOS only opens AUs that are installed, so copy the component first:

```sh
cp -R "probe/build/MCProbe_artefacts/Release/AU/MC Probe.component" ~/Library/Audio/Plug-Ins/Components/
auval -v aufx Mcpb Mxcp
"$PV" --strictness-level 5 --validate-in-process --skip-gui-tests \
  ~/Library/Audio/Plug-Ins/Components/"MC Probe.component"
```
