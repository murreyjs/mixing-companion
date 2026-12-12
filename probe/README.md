# MC Probe

JUCE 8 plug-in that sits on a Live track and, from F3, streams its audio to the analyzer (`docs/IMPLEMENTATION.md` §2, ADR-003). In F1 it is an empty pass-through: `processBlock` leaves the buffer untouched, so audio passes bit-exact.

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

## Click test set (F3 in-Live spike)

The F3 alignment runs use a small Live 11 set. It isn't committed. Rebuild it as follows.

1. **Install the plug-ins.** Build the probe, then copy both formats where Live looks for them, and rescan plug-ins in Live's preferences:

   ```sh
   cp -R "probe/build/MCProbe_artefacts/Release/VST3/MC Probe.vst3" ~/Library/Audio/Plug-Ins/VST3/
   cp -R "probe/build/MCProbe_artefacts/Release/AU/MC Probe.component" ~/Library/Audio/Plug-Ins/Components/
   ```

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
6. **Note which probe is which.** Each probe's Probe ID parameter shows its tag. `capture.json` lists the same `probe_tag` for each WAV.

To capture and measure, run from `analyzer/`:

```sh
uv run mixcompanion-capture --out ../captures/<run>
uv run ../tools/measure_alignment.py ../captures/<run>/capture.json --a <id> --b <id>
```

`captures/` is ignored by git.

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
