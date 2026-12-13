# F4 Per-Track Measurements Implementation Plan

**Author:** Joseph Murrey<br>
**Date:** 2026-12-11

---

## Overview

Phase 1 adds the dependencies, the mix report schema bump and the shared scaffolding: audio input, the measurement interface and registry, and the golden and property test harness. Phases 2 to 6 add one measurement each, starting with the simplest (crest factor and level), which proves the harness. Phase 7 builds the report, the offline snapshot convention and the CLI. Phase 8 writes the docs and runs the full check. The spec is F4 in `docs/IMPLEMENTATION.md` §3; the choices are the Decisions in [goals.md](goals.md).

**Development Approach:** TDD. For each measurement, the golden cases and property tests are written first and fail, then the module is written. Analytic goldens (where the answer comes from maths) are written before any code. Regression goldens (where the Python output becomes the spec, such as drum-hit strength) are frozen only after the analytic and property tests for that measure pass.

**Time in Live:** none. Every phase runs offline on generated audio.

### Overall Assessment

- **Complexity:** MEDIUM. Phase 1 and Phase 3 (loudness) carry most of the detail. The other measurements are small.
- **Risk:** MEDIUM. Transient strength has no standard definition, and merge conflicts with F3's dependency changes are likely (see Risk Mitigation).

## Phase 1: Dependencies, schema bump and scaffolding

### Goals

- The mix report schema is at 0.2.0 with `transients.strength_db`, and the generated code is regenerated (goals.md Decision 7, REQ-11).
- The analyzer can read audio files and has a measurement interface, a registry and a golden test harness that the later phases plug into.

### Approach

- **Schema first**, landed early so parallel branches don't regenerate the same code at the same time:
  - Fixtures first. Update the full valid mix-report fixture to include `strength_db`, and add a valid case with `strength_db: null`. Add an invalid case where `strength_db` is a string, with its `cases.json` pointer.
  - Then the schema: add `strength_db` to `TransientStats` (optional, number or null, described as "Median attack-to-sustain ratio in dB (docs/measurements.md)"). Set `schema_version` to 0.2.0 in the examples and fixtures where it's the version the analyzer writes.
  - Then `tools/codegen.sh`, and `tools/codegen.sh --check` and `tests/contracts/run.sh` pass.
- **Dependencies** (Decision 8): `uv add numpy scipy soundfile` and `uv add --dev hypothesis pyloudnorm`. Add a `THIRD_PARTY.md` row for each and check that `tools/check_third_party.py` passes. If F3 has merged by then, rebase first and keep its versions.
- **Audio input** (`mixcompanion/audio.py`): `read_audio(path) -> Audio` (a frozen dataclass with `samples: NDArray[float64]` of shape `(n, channels)`, `sample_rate: int` and `path`). It refuses more than two channels and empty files. `read_set(paths)` checks the sample rates match and cuts all files to the shortest, returning how much it cut from each (Decision 13).
- **Measurement interface** (`mixcompanion/measures/base.py`): a `Measurement` protocol with `name: str`, `version: str` and `measure(audio: Audio) -> Result`, where each result is a frozen dataclass. `measures/__init__.py` holds the registry (an ordered tuple of the five measurements) and `measure_versions()`, which gives the `meta.measure_versions` map with `status: "placeholder"` for each.
- **Golden harness:**
  - `tools/gen_golden.py` holds a case table (name, generator, seed, duration, channels) and writes `tests/golden/audio/<case>.wav` (float32, 48 kHz) and `tests/golden/checksums.sha256`. It uses `numpy.random.Generator(PCG64(seed))`. Phase 1 adds the generator functions every later phase needs: sine, pink noise, white noise, silence, impulse and drum hit (attack, sustain and decay set by parameters), plus the stereo variants.
  - `tests/golden/expected/<measure>.json` maps each case to its expected fields, each with a `value` and a `tolerance`, and a `source` of `analytic` or `regression`.
  - `analyzer/tests/golden/conftest.py` loads the WAVs and the expected files, and parametrizes one test per case and field.
  - A test reruns the generator into a temp folder and compares the checksums with the committed file.
- **Property-test helpers** (`analyzer/tests/properties/strategies.py`): hypothesis strategies for short stereo signals (noise and sine mixtures, bounded length and level) and for gains, plus the helper `assert_db_shift(before, after, gain)` that handles `None`.

### Testing

- The schema fixtures pass in Python and TS through `tests/contracts/run.sh`, and the invalid one fails at its pointer.
- Unit tests for `read_audio` and `read_set`: mono, stereo, more than two channels refused, different sample rates refused, and length trimming.
- The generator checksum test.
- Existing checks still pass: analyzer pytest, ruff and pyright, and the companion's build and tests (it uses the regenerated TS types).

### Success Criteria

- [x] The mix report is at 0.2.0 with fixtures, and the codegen drift check and `tests/contracts/run.sh` pass.
- [x] The new dependencies are installed and have `THIRD_PARTY.md` rows, and the checker passes.
- [x] `read_audio`, `read_set`, the registry and the golden harness exist and have tests.
- [x] The golden generator reproduces its checksums.

### Explicitly Deferred

- Any measurement (Phases 2–6).
- The report builder and CLI (Phase 7).

### Rationale

The schema change touches generated code in two languages, so it goes in first. Setting up the golden harness once means Phases 2–6 only add cases and modules.

### Risk

MEDIUM: the dependency conflict with F3 (see Risk Mitigation).

---

## Phase 2: Crest factor and level

### Goals

- `measures/crest.py` gives `peak_dbfs`, `rms_dbfs` and `crest_db` (REQ-4, Decision 4).

### Approach

- Peak is `20·log10(max |x|)` over all channels. RMS is `10·log10(mean(x²))` over all samples of all channels (Decision 1). Crest is peak minus RMS. All three are `None` for digital silence.
- Version 0.1.0.

### Dependencies

- Phase 1.

### Testing

- Goldens, all analytic:
  - 1 kHz sines at 0 and −20 dBFS peak give RMS 3.01 dB below the peak and a crest of 3.01 dB (the existing cases cover what a −6 dBFS sine would)
  - a full-scale square wave (new case `square_1k_0dbfs`) gives a crest of 0 dB
  - an impulse in silence gives the analytic peak and RMS for its length
  - silence gives `None`
- Properties: the gain shift on peak and RMS, crest unchanged by gain, channel swap, and leading silence leaves the peak unchanged.

### Success Criteria

- [x] Crest goldens pass within 0.01 dB.
- [x] Crest property tests pass.

### Explicitly Deferred

- True peak (out of scope for F4).

### Rationale

The simplest measurement goes first, so it tests the Phase 1 harness end to end.

### Risk

LOW.

### Complexity

LOW.

---

## Phase 3: Loudness

### Goals

- `measures/loudness.py` gives integrated loudness, momentary and short-term series, and the short-term maximum (REQ-3, Decision 3).

### Approach

- **K-weighting:** two biquads (the high shelf and the RLB high-pass). At 48 kHz, use the BS.1770-4 coefficients. At other rates, derive them from the analog prototype through the bilinear transform, as pyloudnorm and libebur128 do. Filters run with `scipy.signal.sosfilt` from zero state.
- **Blocks:** mean square per channel over 400 ms blocks at a 100 ms hop. Channels are summed with weight 1.0. Loudness is `−0.691 + 10·log10(Σ)`.
- **Integrated:** the absolute gate at −70 LUFS, then the relative gate at −10 LU below the loudness of the blocks that passed it. It's `None` if no block passes, including files shorter than 400 ms.
- **Momentary series:** the 400 ms block loudness at a 100 ms hop. **Short-term series:** 3 s windows at a 100 ms hop. `short_term_lufs_max` is the series maximum, or `None` when the file is shorter than 3 s or every value is below −70 LUFS. Silent blocks give `None` in the series, never `-inf`.
- Version 0.1.0.

### Dependencies

- Phase 1.

### Testing

- Goldens (analytic): a stereo 1 kHz sine at −23 dBFS gives −23.0 LUFS integrated within 0.1 LU. The EBU Tech 3341 cases that are plain sines are generated in the test (Decision 10): the constant-level cases and the level steps that test gating. A 997 Hz sine at 44.1 kHz checks the derived coefficients.
- Oracle: on random noise and sine mixtures, integrated loudness matches pyloudnorm within 0.05 LU at 44.1, 48 and 96 kHz.
- Properties: gain shift on integrated, momentary and short-term values (above the absolute gate), channel swap, silence and short files give `None`.

### Success Criteria

- [x] Loudness goldens and the EBU 3341 cases pass within 0.1 LU.
- [x] Integrated loudness matches pyloudnorm within 0.05 LU at three sample rates.
- [x] Loudness property tests pass.

### Explicitly Deferred

- Loudness range (EBU 3342).

### Rationale

Loudness has a standard, so it's checked against the standard's test cases and an independent library.

### Risk

MEDIUM: off-by-one block boundaries and gate edge cases. The pyloudnorm oracle catches most of them.

### Complexity

MEDIUM.

---

## Phase 4: Band energies

### Goals

- `measures/bands.py` gives the 31-band energies of Decision 2, and exports the band table (`BANDS`, with nominal center and edges) for F5 and F11 (REQ-5).

### Approach

- The band table comes from `n = −17…13`, centers `1000·10^(n/10)`, edges `center·10^(±1/20)`, labeled by ISO 266 nominal centers (20, 25, 31.5, … 20000).
- Each band has a 6th-order Butterworth band-pass filter (`scipy.signal.butter(3, [lo, hi], "bandpass", output="sos", fs=rate)`). Filters are designed once per sample rate and cached. The upper edge is cut to 0.999·Nyquist. A band entirely above Nyquist gets `None`.
- The energy is `10·log10(mean(y²))` over all channels, in dBFS (so a full-scale sine at a band center reads about −3.01 dB). It's `None` for silence in that band below 1e-20.
- The report gets `low_hz` and `high_hz` as the real edges rounded to 0.1 Hz.
- Version 0.1.0.

### Dependencies

- Phase 1.

### Testing

- Goldens (analytic): a sine at each of several band centers (63 Hz, 1 kHz, 8 kHz) reads −3.01 dB in its band within 0.5 dB and at least 30 dB lower two bands away. Pink noise gives a flat spectrum (each band within ±1 dB of the mean across 25 Hz to 16 kHz). White noise rises about 1 dB per band.
- Regression goldens: the full 31-band output for pink noise and for a drum-hit case.
- Properties: gain shift per band, channel swap, at 44.1 kHz every band has a value (the 20 kHz band is cut at Nyquist), at 32 kHz the bands whose lower edge is above 16 kHz are `None`, and the band count is always 31.

### Success Criteria

- [x] Band goldens pass within the stated tolerances.
- [x] Band property tests pass.
- [x] `BANDS` is importable and documented as the shared layout.

### Explicitly Deferred

- Per-block band energies over time (F5 masking or F11 feature frames, whichever comes first).

### Rationale

A filter bank gives the same numbers per block or per file, which is what the probe's feature mode needs.

### Risk

MEDIUM: low bands at high sample rates need numerically stable SOS filters. Checked with the 20 Hz and 25 Hz band goldens at 96 kHz.

### Complexity

LOW to MEDIUM.

---

## Phase 5: Transients

### Goals

- `measures/transients.py` gives onset count, onsets per second and `strength_db` (REQ-6, Decision 5).

### Approach

- **Detector:** the mono sum of the absolute values of the channels feeds two one-pole envelope followers, a fast one (around 1 ms attack, 10 ms release) and a slow one (around 50 ms attack and release). An onset is where `fast / slow` rises above a threshold (around 6 dB) and the fast envelope is above an absolute floor (around −60 dBFS), with a hold-off of around 50 ms.
- **Strength:** for each onset, `10·log10(E_attack / E_sustain)`, where `E_attack` is the mean square from 0 to 10 ms after the onset and `E_sustain` is the mean square from 10 to 60 ms. Onsets whose sustain window runs past the end of the file are skipped. `strength_db` is the median, or `None` when there are no onsets.
- **Tuning:** the time constants, threshold and windows above are starting values. They're tuned against the drum-hit goldens, then fixed in the docstring and `docs/measurements.md`. Any change to them after this phase bumps the measure version.
- Version 0.1.0.

### Dependencies

- Phase 1. The drum-hit generator from Phase 1.

### Testing

- Goldens:
  - Analytic count: 8 drum hits at 120 BPM in 4 s give a count of 8 and a rate of 2.0 per second. Two hits closer together than the hold-off count once.
  - Analytic ordering: hits with a set attack-to-sustain ratio (4 dB and 11 dB, as in the PRD's example) give a strength within 1 dB of the set ratio, with the 11 dB case reading higher.
  - Regression: count and strength for a mixed drum pattern with noise.
  - Silence and steady noise give count 0 and `None`.
- Properties: gain invariance of count and strength (above the absolute floor), channel swap, and a softer attack (lower set ratio) never gives a higher strength.

### Success Criteria

- [x] Transient goldens pass within the stated tolerances.
- [x] Transient property tests pass.
- [x] The final constants are recorded in the module docstring.

### Explicitly Deferred

- Per-onset detail in the report (only count, rate and strength are in the summary).

### Rationale

No standard exists, so the definition follows the PRD's example and is pinned by the goldens.

### Risk

MEDIUM: an envelope detector can double-count or miss hits. The hold-off and the count goldens bound it. If the PRD-style ratio can't be held within 1 dB on synthetic hits, the tolerance is widened and recorded here.

Outcome (2026-12-12): the ratio holds to within 0.0001 dB on the flat-hit goldens, so the 1 dB tolerance stands. The constants moved from their starting values; goals.md Decision 5 records how and why.

### Complexity

MEDIUM.

---

## Phase 6: Stereo

### Goals

- `measures/stereo.py` gives `correlation` and `width` (REQ-7, Decision 6).

### Approach

- `correlation = Σ L·R / √(Σ L² · Σ R²)`, clamped to [−1, 1] against rounding. `width = Σ S² / (Σ M² + Σ S²)`, with `M = (L+R)/2` and `S = (L−R)/2`.
- Mono files and silence give `None` for both. If one channel is silent, correlation is `None` and width is 0.5.
- Version 0.1.0.

### Dependencies

- Phase 1.

### Testing

- Goldens (analytic): identical channels give correlation 1 and width 0. Inverted R gives −1 and 1. Equal-level independent noise gives correlation within ±0.02 of 0 and width within ±0.01 of 0.5. A 90° phase-shifted sine gives correlation 0.
- Properties: polarity flip of one channel flips correlation's sign and maps width w to 1 − w, channel swap leaves both unchanged, gain applied to both channels leaves both unchanged, and values stay within [−1, 1] and [0, 1].

### Success Criteria

- [x] Stereo goldens pass.
- [x] Stereo property tests pass.

### Explicitly Deferred

- Short-time correlation and per-band width (F5 if needed).

### Risk

LOW.

Outcome (2026-12-12): the analytic goldens hold to 1e-9, and independent white noise gives correlation 0.0004 and width 0.4998. The 90° sine case is built in the unit test rather than as a golden WAV, to keep the golden folder under its cap. `pink_noise_stereo_m20dbfs` isn't a stereo golden: its correlation is about 0.04, outside ±0.02, because low frequencies dominate pink noise.

### Complexity

LOW.

---

## Phase 7: Report builder, offline snapshot and CLI

### Goals

- `mixcompanion analyze FILE...` prints a valid 0.2.0 mix report (REQ-8, REQ-9, REQ-10).

### Approach

- **Synthetic snapshot** (`mixcompanion/session/offline.py`, Decision 11): builds a `Snapshot` (the generated model) from file paths, with `lom_id = −(index + 1)`, the name from the file stem, kind `audio`, or `master` for `--master` (index 0, `lom_id` −1000). The mixer has volume at Live's unity value (0.85, display "0.0 dB", range 0 to 1), pan 0 ("C", range −1 to 1), not muted or soloed, no sends and no devices. The set has the `--tempo` tempo, 4/4, and the loop off over the section.
- **Matching a real snapshot:** each file matches the track whose name equals its stem, case-sensitively first and then case-insensitively. No match or two matches is an error that lists the snapshot's track names.
- **Snapshot hash** (`mixcompanion/session/hashing.py`, Decision 12): canonical JSON (sorted keys, compact separators, `ensure_ascii=False`, `allow_nan=False`) of the snapshot dumped with `mode="json"` and `exclude_unset=True`, hashed with SHA-256.
- **Builder** (`mixcompanion/report/build.py`): `build_report(tracks, snapshot, *, goal, detail, clock, new_id)` runs every registered measurement on every track and fills `TrackSummary`. `clock` and `new_id` are injected so tests are deterministic. It sets `meta.measure_versions` from the registry, `capture = {mode: offline, probes: []}` and the section of Decision 13. Findings stay empty. With `detail=full`, it adds the short-term series (100 ms hop).
- **CLI** (`mixcompanion/cli.py`, Decision 14): argparse, with the `analyze` subcommand and the options of REQ-9 plus `--snapshot-out`. It's registered as the `mixcompanion` script in `pyproject.toml`. It dumps with `mode="json"` and `exclude_none` only where the schema forbids null.

### Dependencies

- Phases 1–6.

### Testing

- Unit tests: synthetic snapshot fields, `--master`, matching (exact, case-insensitive, missing, ambiguous), stable hashing (the same snapshot gives the same hash, and a one-field change gives a different one), and the section with trimming and the warning.
- The synthetic snapshot validates against `snapshot.schema.json`.
- CLI tests (through `main(argv)` and once as a subprocess): the report on the golden audio validates against `mix-report.schema.json` with the F2 test registry. Every `measure_versions` entry is `placeholder`. `--out`, `--detail full`, `--snapshot` and `--snapshot-out` work. Error exit codes for a missing file, mismatched sample rates and an unmatched snapshot track.
- A timing check on a generated 16-track, 30 s set prints its time (not a gate, see goals.md Non-Functional Requirements).

### Success Criteria

- [x] `mixcompanion analyze tests/golden/audio/*.wav` prints a report that validates against the schema.
- [x] The offline snapshot and matching behave as in goals.md Decision 11, and the snapshot validates.
- [x] CLI tests pass, including the error cases.

### Explicitly Deferred

- Findings (F5), the report store and MCP (F6), and reading F3's `capture.json` (F8).

### Rationale

The report is built only after every measure exists, so its summary has no placeholder gaps.

### Risk

LOW to MEDIUM: the generated model's handling of nullable and optional fields when dumping (see Risk Mitigation).

Outcome (2026-12-13): `report_json` dumps with `exclude_unset`, which drops the optional fields the schema doesn't allow as null and keeps measured nulls, so no per-field `exclude_none` list was needed. The snapshot schema has no nullable fields, so snapshots dump and hash with `exclude_none`. The golden report validates, but at 18 tracks it's 82 KB (F5's report size question), and the 16-track, 30 s timing check takes 18.2 s, about 17 s of it band energies (recorded in goals.md). The timing check runs only with `MIXCOMPANION_TIMING=1`. The JSON Schema registry moved to `tests/schemas.py`, shared by the F2 contract test and the report tests.

### Complexity

MEDIUM.

---

## Phase 8: Docs and final check

### Goals

- The docs in goals.md Documentation Requirements exist, and every goals.md Success Criterion holds when checked locally.

### Approach

- Write `docs/measurements.md`, update `tests/golden/README.md`, `docs/contracts/README.md` (version 0.2.0 and the hash rule), the analyzer README, and add the dated F4 updates to `docs/IMPLEMENTATION.md` §2 and §6 Q19.
- Run `check-md` on every changed Markdown file.
- Run the full local check list: analyzer pytest with coverage, ruff, pyright, `tests/contracts/run.sh`, `tools/codegen.sh --check`, `tools/check_third_party.py`, and the companion build and tests.

### Dependencies

- Phases 1–7.

### Testing

- The full local check list above.

### Success Criteria

- [x] The docs are written and `check-md` passes on them.
- [x] Every goals.md Success Criterion holds when checked locally.

Outcome (2026-12-13): every check on the local list passes (analyzer 755 passed and 1 skipped at 99.69% coverage, contracts in Python, TypeScript and C++, codegen and golden drift, third-party, and the companion's 215 tests). `docs/README.md` also links `measurements.md`. check-md found seven older errors in `docs/IMPLEMENTATION.md`. To fix them, its standalone bold labels in §6 and §7 became `###` headings, and two list items got blank lines, with no text changed. The developer approved goals.md Decisions 7 and 11 to 14.

### Explicitly Deferred

- A green CI run (F1 Decision 15).

---

## Risk Mitigation

### Dependency conflicts with F3

F3 (unmerged) changes `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md` with numpy, soundfile and hypothesis.

#### Mitigation

Before Phase 1, check whether F3 has merged and rebase onto it if so. Otherwise add the same packages with versions at or above F3's, so the merge keeps the higher bound. Resolve `uv.lock` by rerunning `uv lock`, never by hand-merging it. Both branches only add `THIRD_PARTY.md` rows, so its conflicts are additive.

### Generated model and nulls

The generated `MixReport` model may dump `None` for optional fields the schema doesn't allow to be null (such as `detail` and `goal`), or may not dump required nullable fields.

#### Mitigation

Dump with `exclude_none=False` and remove the optional keys that are unset, or use `exclude_unset=True` and set every required field explicitly. Tests validate the CLI's output against the schema, never against the model, so a mismatch fails.

### Placeholder definitions drift

Tuning a measurement after its regression goldens are frozen silently changes the spec F11 ports.

#### Mitigation

Each regression golden file records the measure version it was made with. A test fails if a module's version differs from its golden file's version, so a definition change has to bump the version and regenerate the goldens on purpose.

## Decision Points

### After Phase 1

- Continue if the 0.2.0 schema regenerates cleanly and the golden harness runs a placeholder case.
- If F3 merged during Phase 1, rebase before Phase 2 so the measurement code sits on F3's dependency versions.

### After Phase 5

- If the transient strength definition can't meet its goldens within 1 dB, record the widened tolerance or the changed definition in goals.md Decision 5 before Phase 7 freezes the report.

## Notes

- The golden case counts are minimums. Add cases when a code path has none.
- Phases 2 to 6 are independent of each other and can be done in any order after Phase 1.
