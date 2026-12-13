# F4 Per-Track Measurements Goals

**Author:** Joseph Murrey<br>
**Date:** 2026-12-11

---

## Quick Summary

F4 adds the five per-track placeholder measurements (loudness, crest factor, a 31-band spectrum, transients, and stereo width and correlation) to the analyzer. Each has golden tests and property tests. F4 also adds `mixcompanion analyze *.wav`, which prints a mix report that validates against the schema.

## Executive Summary

F4 is the first time the analyzer measures audio. Every later feature builds on it: F5 compares tracks and builds findings from these numbers, F6 serves the report over MCP, F9 re-measures, and F11 ports the measurements into the probe. Because the listening experiment is postponed, these are placeholders (`status: placeholder`), so the quality bar is golden numbers and invariants, not the ear. ADR-005 makes the Python versions and their goldens the spec for any native port, so each measurement is defined precisely enough to port.

**Spec:** the goal, "Touches" and "Done when" of [F4 in `docs/IMPLEMENTATION.md` §3](../../../../docs/IMPLEMENTATION.md#f4-per-track-measurements), the report contract in §4.1, and the "Measurements" row of §5. The measurement list is PRD "How it works" step 2. This file doesn't repeat those; on any conflict, `docs/IMPLEMENTATION.md` wins.

**Usable:** a report on captured or exported stems, with no Live session needed.

## Risk and Complexity Assessment

**Overall Risk:** MEDIUM

- Each measurement needs a definition exact enough to port and to have a golden answer. Loudness has a standard (ITU-R BS.1770); transient strength and width don't, so the placeholder definitions here are the agent's judgement.
- F3 (unmerged, on `murreyjs/f3-probe-raw-capture`) adds numpy, soundfile and hypothesis to `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md`. F4 adds the same ones, so whichever branch merges second has conflicts in those three files.
- Committed golden audio adds weight to the repo. It is kept small (Decision 9).

**Overall Complexity:** MEDIUM

- Five independent DSP modules, a report builder and a CLI. Each module is small, but loudness gating and the filter bank have many details.

## Objectives

1. Meet the F4 "Done when" in §3.
2. Define each measurement precisely enough that F11 can port it from its module, its docstring and its goldens alone.
3. Fix the two choices that F5, F6 and F11 build on: the band layout (Decision 2) and the offline track and snapshot convention (Decisions 11 and 12).

## Requirements

### Functional Requirements

- REQ-1: **Shared scaffolding.** `mixcompanion.measures` has a common interface: every measurement module declares a name and a version, takes one track's audio (float64, shape `(samples, channels)`) and its sample rate, and returns a typed result. A registry lists the five measurements and gives `meta.measure_versions` (all `status: placeholder`).
- REQ-2: **Audio input.** `mixcompanion.audio` reads WAV, AIFF and FLAC files (through `soundfile`) as float64, mono or stereo. It refuses files with more than two channels. It refuses a set of files whose sample rates differ (no resampling in F4).
- REQ-3: **Loudness** (`measures/loudness.py`): BS.1770-4 K-weighting and gating. It gives integrated loudness, momentary (400 ms) and short-term (3 s) loudness series, and the short-term maximum. Silence, or audio entirely below the absolute gate, gives `null` (Decision 3).
- REQ-4: **Crest factor and level** (`measures/crest.py`): sample peak in dBFS, RMS in dBFS, and crest factor (peak minus RMS) in dB (Decision 4).
- REQ-5: **Band energies** (`measures/bands.py`): energy per band in the 31-band layout of Decision 2, as a band list that F5 and F11 import rather than copy.
- REQ-6: **Transients** (`measures/transients.py`): onset count, onsets per second, and transient strength in dB (Decision 5).
- REQ-7: **Stereo** (`measures/stereo.py`): left-right correlation and width (Decision 6). Both are `null` for mono files and for silence.
- REQ-8: **Report builder** (`mixcompanion.report`): turns measured tracks plus a snapshot into a `MixReport` (the generated pydantic model). The report has an empty `findings` list (findings are F5), `capture.mode: offline`, the section of Decision 13, and `meta.snapshot_hash` of Decision 12. With `detail=full`, each track also gets its short-term loudness series in `detail`.
- REQ-9: **CLI.** `mixcompanion analyze FILE... [--snapshot PATH] [--master FILE] [--tempo BPM] [--goal TEXT] [--detail full] [--out PATH]` prints the report as JSON, or writes it to `--out` (Decision 14).
- REQ-10: **Offline snapshot convention.** Without `--snapshot`, the CLI builds a synthetic snapshot from the file names (Decision 11). With `--snapshot`, each file is matched to a snapshot track by name. `--snapshot-out PATH` writes the snapshot that was used, so F6's `analyze_files(snapshot_path?)` can reuse the same convention.
- REQ-11: **Schema change.** The mix report gets a minor version bump that adds the transient strength field (Decision 7), with fixtures first and then `tools/codegen.sh`, as in F2.

### Non-Functional Requirements

- Deterministic: the same files and arguments give the same report, apart from `report_id` and `created_at`.
- Each measurement module documents its definition (windows, filters, constants and units) in its docstring, and these docstrings are what F11 ports.
- Speed: analyzing a 16-track, 30-second, 48 kHz stereo set takes under 10 seconds on the developer's Mac. This isn't a gate (ADR-005: iteration speed matters more), but a regression above that is recorded. Recorded in Phase 4 (2026-12-12): band energies alone take about 1.07 s per 30-second stereo track, about 17 s for 16 tracks. Running the low bands at a reduced sample rate is the likely fix, left for later. Phase 7 (2026-12-13): the whole `analyze` run takes 18.2 s for that set (`MIXCOMPANION_TIMING=1`).
- Every new dependency has a `THIRD_PARTY.md` row. librosa isn't added (Decision 8).
- pyright strict and ruff pass on all new code.

### Testing Requirements

- Level 1 coverage baseline from `kb/leap-settings.md`. Every measurement module, the report builder and the CLI are covered by unit tests.
- **Golden tests** (§5): generated signals with known answers, stored in `tests/golden/` (Decision 9). Each golden case has an expected value and a tolerance per measure. At minimum:
  - a 1 kHz sine at a known level, for loudness, peak, RMS and crest
  - the EBU Tech 3341 loudness cases, generated in the test from their published description rather than stored (Decision 10)
  - pink noise for flat bands, and a sine at each of several band centers for band placement
  - synthetic drum hits with a set attack and sustain, for transient count and strength
  - identical L and R (correlation 1, width 0), inverted R (correlation −1, width 1), and independent noise (correlation near 0)
- **Property tests** (hypothesis), at least:
  - gain: a gain of g dB moves every dB value (loudness, peak, RMS, band energies) by exactly g, within float tolerance, and leaves crest, correlation, width, transient count and transient strength unchanged. Loudness is checked above the absolute gate.
  - polarity: flipping one channel flips the sign of correlation
  - channel swap: swapping L and R leaves every measurement unchanged
  - time shift: leading silence doesn't change peak or correlation of a stationary signal beyond tolerance. Crest isn't in this list: whole-file RMS drops when silence is added, so crest rises (Decision 4). Band energies are whole-file means too, so leading silence lowers every band by exactly `10·log10(new length / old length)`, and the property test checks that instead (changed in Phase 4, approved 2026-12-12).
  - silence and very short files give `null` (or zero counts), never an exception or a NaN
- The CLI's output validates against `schemas/mix-report/v0/mix-report.schema.json` with `jsonschema` (Draft 2020-12, format checking on), using the F2 contract test registry.

### Documentation Requirements

- `docs/measurements.md` (new): one section per measurement giving its definition, units, version and `null` cases, plus the band table and the offline convention. It links to the module docstrings, which are the detailed spec.
- `tests/golden/README.md`: how the golden audio is generated, its checksums, and how to regenerate it.
- `docs/contracts/README.md`: the mix report's new version, and the snapshot hash rule (Decision 12).
- Analyzer README: the `analyze` command.
- `docs/IMPLEMENTATION.md`: a dated F4 update in §2 for `docs/measurements.md`, and in §6 Q19 noting where each placeholder is defined.

## Success Criteria

- [x] Each of the five measurements matches its golden numbers within the stated tolerances.
- [x] The property tests listed under Testing Requirements pass.
- [x] `mixcompanion analyze tests/golden/audio/*.wav` prints a report that validates against the mix report schema, with every `measure_versions` entry at `status: placeholder`.
- [x] `tests/contracts/run.sh` and the codegen drift check pass after the schema bump.
- [x] analyzer pytest (coverage at or above the baseline), ruff, pyright and `tools/check_third_party.py` pass.
- [x] The Decisions below hold, or any change is recorded here.

## Decisions

The developer pre-approved this plan's gates and left open choices to the agent on 2026-12-11, then approved every decision below by 2026-12-13.

1. **Precision and channels:** measurements run on float64. Stereo measures (correlation, width) use two channels. The other measures combine channels as follows: loudness sums the K-weighted channel powers with weight 1.0 (BS.1770; no surround weights since there are at most two channels), and peak, RMS and band energies use all samples of all channels together (the mean square over channels). *(agent's judgement; approved by the developer on 2026-12-13)*
2. **Band layout:** the 31 ISO 266 third-octave bands from 20 Hz to 20 kHz. Centers are base-10 exact (`1000 · 10^(n/10)` for n = −17…13) and labeled with their nominal values, and the edges are `center · 10^(±1/20)`. A band whose upper edge is above Nyquist is cut at Nyquist, and a band whose lower edge is above Nyquist gets `energy_db: null`. Energies come from a 6th-order Butterworth band-pass filter bank (IEC 61260 class-style, second-order sections) as the mean square in dBFS. A filter bank, not an FFT, because it runs per block and so ports directly to the probe's feature mode (F11). F5's masking and reference delta and F11's feature frames use this layout. *(agent's judgement; approved by the developer on 2026-12-13)*
3. **Loudness:** the analyzer's own BS.1770-4 code (K-weighting, 400 ms blocks with 75% overlap, absolute gate −70 LUFS, relative gate −10 LU). Filter coefficients for sample rates other than 48 kHz come from the analog prototype through the bilinear transform. pyloudnorm is a test-only oracle, not a runtime dependency. Writing it out makes the code that F11 ports the same code the goldens check, and momentary and short-term loudness need the K-weighted signal anyway, which pyloudnorm doesn't expose. Short-term values come at a 100 ms hop. *(agent's judgement; approved by the developer on 2026-12-13)*
4. **Dynamics:** `peak_dbfs` is sample peak (no oversampling). RMS is the root mean square over the whole file. Both are relative to digital full scale, so a full-scale sine has a peak of 0 dBFS and an RMS of −3.01 dBFS (no AES17 +3 dB). Crest is peak minus RMS. True peak is out of scope. Because RMS covers the whole file, silence (such as a part that enters late) lowers RMS and raises crest. That is accepted while the measures are placeholders; F5 or the listening experiment may move to RMS over the active parts only. *(agent's judgement; the whole-file RMS consequence accepted by the developer on 2026-12-12)*
5. **Transients:** a fast and a slow envelope follower on the mono sum of the rectified channels, with no librosa. An onset is where the fast envelope rises above the slow one by a threshold, with a hold-off time so one hit counts once. Strength, following the PRD's example ("its first 10 ms are only about 4 dB above its sustain"), is the median over onsets of the energy ratio in dB between the first 10 ms after the onset and a sustain window after it. The exact time constants, threshold and windows are set in Phase 5 against the drum-hit goldens and recorded in the module docstring and `docs/measurements.md`. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Settled in Phase 5 (approved 2026-12-12):** the rectified input is the mean of the channels' absolute values. Both followers are linear one-poles, fast 1 ms and slow 15 ms, not the planned 1 ms attack and 10 ms release with a 50 ms slow follower. An attack-release follower can't run as a vectorized filter, and a 50 ms slow follower still holds a kick's tail and misses a quiet hat after it. The threshold is 10 dB, not 6 dB, because pink noise reaches about 8.7 dB. The −60 dBFS floor is checked anywhere in the 10 ms attack window, so a gain never moves an onset. The hold-off is 50 ms. The windows are 0–10 ms (attack) and 10–60 ms (sustain).
   - **Added in Phase 5 (approved 2026-12-12):** an onset counts only if its strength is at least 2 dB, so a level step (noise or a tone that starts and stays, even at the first sample) isn't a transient. An onset whose sustain window runs past the end of the file isn't counted at all, so very short files give 0. Strength is capped at 60 dB, for a hit with a silent sustain.
6. **Stereo:** correlation is `Σ L·R / √(Σ L² · Σ R²)`, with no mean removal (the phase-meter definition). Width is the side energy as a share of the total: `Σ S² / (Σ M² + Σ S²)` with `M = (L+R)/2` and `S = (L−R)/2`. So identical channels give width 0, inverted R gives 1, and equal-level independent noise gives 0.5. Both are computed over the whole file. Short-time correlation is left to F5 if masking needs it. Edge cases (Phase 6): mono, empty and silent files give `null` for both, one silent channel gives `null` correlation and width 0.5, and both values are clamped to their ranges against rounding. *(agent's judgement; approved by the developer on 2026-12-12)*
7. **Schema bump:** the mix report goes from 0.1.0 to 0.2.0 and adds an optional `transients.strength_db` (number or `null`). §4.1 lists "transient stats" and the PRD's example needs strength, which the schema doesn't have. The other summary fields already match F4's measures. Momentary loudness and RMS stay out of the summary to keep the report small, and the momentary series isn't added to `detail` until something needs it. Fixtures come first, then `tools/codegen.sh`, in the first phase, since a parallel branch that regenerates the same code would conflict. *(agent's judgement; approved by the developer on 2026-12-13)*
8. **Dependencies:** numpy and scipy (runtime, the DSP), soundfile (runtime, file input; F3 adds it too), hypothesis (dev, property tests; F3 adds it too), and pyloudnorm (dev, as the loudness oracle). No librosa: the envelope-based transient detector doesn't need it, and it would bring in numba and make a port harder. *(agent's judgement; approved by the developer on 2026-12-13)*
9. **Golden storage:** `tools/gen_golden.py` writes 32-bit float WAVs to `tests/golden/audio/` from a fixed seed, with `tests/golden/checksums.sha256`. The expected values with their tolerances go in `tests/golden/expected/<measure>.json`. Analytic cases (such as sine levels) store the analytic value. Regression cases (such as drum hits) store the Python output, which F11 must then match. Signals are short (mostly 4 s at 48 kHz), and the whole folder stays under 10 MB without Git LFS. A test checks that the generator reproduces the checksums. *(agent's judgement; approved by the developer on 2026-12-13)*
10. **EBU test signals:** IMPLEMENTATION §5 allows storing EBU Tech 3341/3342 signals only if their license allows it. The license question is avoided: the 3341 cases that are plain sines are generated in the test from the published description and not committed. 3342 (loudness range) isn't measured in F4. *(agent's judgement; approved by the developer on 2026-12-13)*
11. **Offline track convention:** without a snapshot, the CLI builds a synthetic snapshot with one `audio` track per file, in argument order. Each has index = position, name = file stem, `lom_id = −(index + 1)` (negative, so it can't collide with a real LOM id, which is positive), no devices, mixer at unity gain and center pan, and output to Master. `--master FILE` marks one file as the `master` track (index 0, `lom_id` −1000). With `--snapshot`, a file matches the track whose name equals its stem, case-sensitively first and then case-insensitively. A file that matches no track, or more than one, is an error. F6's `analyze_files` reuses this. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Settled in Phase 7 (approved 2026-12-13):** the master track is listed last, after the audio tracks, as in Live. With `--snapshot`, `--master` matches the snapshot's one `master` track whatever its name. Two files matching the same track is an error.
12. **Snapshot hash:** `sha256:` plus the hex SHA-256 of the snapshot's canonical JSON: keys sorted, no whitespace, UTF-8, and numbers in shortest round-trip form (the RFC 8785 rules for the values a snapshot holds). It is documented in `docs/contracts/README.md` so F6 and F7 hash a snapshot the same way. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Settled in Phase 7 (approved 2026-12-13):** a whole-number float is written as an integer (`120.0` as `120`, `-0.0` as `0`), as RFC 8785 does. The snapshot is dumped with `exclude_none` (its schema has no nullable fields), not `exclude_unset`, so a snapshot built in code and the same one read from a file hash the same.
13. **Section in offline mode:** start 0, end = the common length of the files in seconds. If lengths differ, all files are cut to the shortest and the CLI warns on stderr when more than 10 ms is cut (exported and captured stems are normally the same length). The tempo is the snapshot's `set.tempo`. A synthetic snapshot uses `--tempo`, default 120 BPM (Live's default), and beats are derived from seconds. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Settled in Phase 7 (approved 2026-12-13):** the warning fires only when more than 10 ms is cut, so exactly 10 ms doesn't warn.
14. **CLI shape:** one `mixcompanion` console script with an `analyze` subcommand (argparse, no new dependency), so later subcommands fit next to it. F3's `mixcompanion-capture` script stays separate. The report goes to stdout as indented JSON, warnings and errors go to stderr, and the exit status is non-zero on any error. *(agent's judgement; approved by the developer on 2026-12-13)*
   - **Settled in Phase 7 (approved 2026-12-13):** exit 1 when the files or snapshot can't be analyzed and 2 on a usage error. `--tempo` with `--snapshot` is a usage error, since the snapshot sets the tempo.

## Open Questions

None that block F4. Two are passed on:

- **Report size (F5):** 31 bands × 16 tracks in every summary is about 30 KB, above §4.1's "a few KB" budget. F5 owns the budget and may move band energies to `detail` (a breaking change, so a decision for F5).
- **Fader and pan (§6 Q3):** F4 measures each file as it is. Applying the snapshot's fader and pan is F5's (relations) and F8's (live) job.

## Constraints

- Hard rules in `CLAUDE.md`: every measurement carries `status: placeholder`, golden audio is generated from a fixed seed and no third-party audio is committed, the Python version and its goldens are the spec (ADR-005), and generated code isn't hand-edited.
- `analyzer/` stays on Python 3.12+ with uv, pyright strict and ruff.
- `leap/` is a submodule and isn't edited.
- No developer time in Live is needed for any phase.

## Assumptions

- F2's generated `MixReport` model can build and dump a valid report (`mode="json"`, `exclude_none` where the schema forbids nulls) without hand-written models.
- Float32 WAVs and float64 processing are enough for every golden tolerance (around 0.01 dB for analytic cases).
- F3's capture WAVs are ordinary float32 WAVs, so `analyze` reads them without knowing about F3. Their file stems are probe UUIDs, so track names in such a report are UUIDs until F8 maps probes to tracks.

## Out of Scope

- Findings, ranking, stable keys, masking and the reference delta (F5).
- The MCP server and `analyze_files` (F6), apart from the offline convention it reuses.
- Reading F3's `capture.json` sidecar to name tracks or fill `capture` meta (F8, with `probe_map`).
- Loudness range (EBU 3342), true peak, short-time correlation, and resampling.
- Native ports of any measurement (F11).
- Any change to the probe, the companion device or the Live set.
