# F4 Per-Track Measurements Completion Summary

**Branch:** `murreyjs/f4-per-track-measures`<br>
**Base Branch:** `main`<br>
**Date:** 2026-12-13<br>
**Author:** Joseph Murrey

---

## Overview

F4 is the first time the analyzer measures audio. It adds the five per-track placeholder measurements from PRD "How it works" step 2: loudness, crest factor and level, a 31-band spectrum, transients, and stereo width and correlation. Each has golden tests and property tests. F4 also adds a `mixcompanion analyze FILE...` command that prints a mix report, and the report validates against the schema. Every later feature builds on these numbers: F5 builds findings from them, F6 serves the report over MCP, F9 re-measures, and F11 ports the measurements into the probe. Under ADR-005, the Python modules, their docstrings and their goldens are the spec for that port.

The spec is F4 in `docs/IMPLEMENTATION.md` §3, the report contract in §4.1 and the "Measurements" row of §5. The choices left open are recorded as Decisions 1–14 in [goals.md](goals.md), and the developer approved all of them by 2026-12-13. Phases 4, 5 and 7 changed or settled parts of Decisions 4, 5, 11, 12, 13 and 14, and those changes are recorded there with dates. Every measurement carries `status: placeholder` until the listening experiment validates it. There are no related GitHub issues.

## What Changed

### High-Level Summary

- Added `mixcompanion.measures`: one module per measurement with a shared interface and a registry that supplies `meta.measure_versions` (all `status: placeholder`).
- Added `mixcompanion.audio`, which reads WAV, AIFF and FLAC files as float64 mono or stereo.
- Added the report builder (`mixcompanion.report.build`), the offline snapshot convention (`session/offline.py`) and the canonical snapshot hash (`session/hashing.py`).
- Added the `mixcompanion` console script with an `analyze` subcommand.
- Bumped the mix report schema from 0.1.0 to 0.2.0, which adds `transients.strength_db`. Fixtures came first, then the regenerated pydantic and TypeScript types.
- Added generated golden audio (18 WAVs from a fixed seed, 8.6 MiB), its checksums, expected values with tolerances, and `tools/gen_golden.py` with a `--check` mode.
- Added golden, property (hypothesis) and unit tests: 379 new tests in 28 new test files.
- Added runtime dependencies numpy, scipy and soundfile, and dev dependencies hypothesis and pyloudnorm, each with a `THIRD_PARTY.md` row.
- Wrote `docs/measurements.md` and updated the contracts, golden and analyzer READMEs and `docs/IMPLEMENTATION.md`.

### Detailed Changes

#### Measurements (`analyzer/src/mixcompanion/measures/`)

- `base.py` and `__init__.py`: every module declares a name and a version, and takes float64 audio of shape `(samples, channels)` plus a sample rate. The registry lists the five measurements in a fixed order.
- `loudness.py`: the analyzer's own BS.1770-4 code (Decision 3). It has K-weighting with coefficients from the analog prototype through the bilinear transform (so any sample rate works), 400 ms blocks with 75% overlap, an absolute gate at −70 LUFS and a relative gate at −10 LU. It gives integrated loudness, momentary and short-term series at a 100 ms hop, and the short-term maximum. Silence, or audio entirely below the gate, gives `null`.
- `crest.py`: sample peak, whole-file RMS and crest in dB, all relative to digital full scale (Decision 4, no AES17 +3 dB).
- `bands.py`: the 31 ISO 266 third-octave bands from 20 Hz to 20 kHz, from a 6th-order Butterworth band-pass filter bank in second-order sections (Decision 2). `BANDS` is the shared layout that F5 and F11 import. Bands past Nyquist are cut at Nyquist or set to `null`.
- `transients.py`: fast (1 ms) and slow (15 ms) linear one-pole envelope followers on the mean rectified signal, with a 10 dB threshold, a 50 ms hold-off and a −60 dBFS floor. Strength is the median attack-to-sustain ratio (0–10 ms against 10–60 ms). An onset needs at least 2 dB of strength, and strength is capped at 60 dB. The constants were set in Phase 5 against the drum-hit goldens (Decision 5).
- `stereo.py`: correlation `Σ L·R / √(Σ L² · Σ R²)` and width `Σ S² / (Σ M² + Σ S²)`, with the `null` and clamping rules of Decision 6.

#### Input, report and CLI (`analyzer/src/mixcompanion/`)

- `audio.py`: `read_audio` and `read_set` read files through soundfile. They refuse more than two channels and refuse a set whose sample rates differ.
- `session/offline.py`: without `--snapshot`, it builds a synthetic snapshot with one `audio` track per file (negative `lom_id`s, unity mixer, output to Master), and `--master` adds a master track listed last. With `--snapshot`, it matches files to tracks by name, case-sensitively first and then case-insensitively. A file that matches no track or several tracks is an error, and so are two files that match the same track (Decision 11).
- `session/hashing.py`: `sha256:` plus the hex SHA-256 of the snapshot's canonical JSON (RFC 8785 rules: sorted keys, no whitespace, whole-number floats as integers) (Decision 12).
- `report/build.py`: builds a `MixReport` with empty `findings`, `capture.mode: offline`, the section of Decision 13 and the snapshot hash. With `--detail full`, each track's short-term loudness series goes in `detail`. It dumps with `exclude_unset`, so measured `null`s are kept and unset optional fields are dropped.
- `cli.py`: `mixcompanion analyze FILE... [--snapshot] [--snapshot-out] [--master] [--tempo] [--goal] [--detail full] [--out]`, built on argparse. The report goes to stdout or `--out`, and warnings and errors go to stderr. The exit status is 1 when the input can't be analyzed and 2 on a usage error (Decision 14).

#### Contracts (`schemas/`)

- `mix-report.schema.json`: `schema_version` 0.2.0 and an optional `transients.strength_db` (number or `null`).
- New fixtures `valid/.../transient-strength-null.json` and `invalid/.../strength-db-not-number.json`. Every other mix report and MCP output fixture moved to 0.2.0, and the two schema examples did too.
- Regenerated the pydantic model and the TypeScript types with `tools/codegen.sh`.

#### Golden audio and tooling

- `tools/gen_golden.py` writes 32-bit float WAVs from a fixed seed. Its `--check` mode compares them against `tests/golden/checksums.sha256` (Decision 9).
- `tests/golden/expected/<measure>.json` holds expected values and tolerances: analytic values for sines and stereo cases, and regression values (the Python output that F11 must match) for drum hits and pink noise.
- The EBU Tech 3341 cases are generated inside the test and not committed (Decision 10).

#### Tests (`analyzer/tests/`)

- `golden/`: a golden harness with its own tests, per-measure golden tests, EBU 3341 cases, the pyloudnorm oracle at three sample rates, band placement from sines at band centers, transient ordering, and the generator reproduction check.
- `properties/`: shared hypothesis strategies and property tests for gain, polarity, channel swap, time shift, and silence or very short input, for each measure.
- `unit/`: tests for audio input, the registry, each measure, the offline snapshot, hashing, the report builder and the CLI, including every error path.
- `tests/schemas.py`: the JSON Schema registry, moved out of the F2 contract test so the contract tests and the report tests share it.

### New Files

- `analyzer/src/mixcompanion/audio.py` - Audio file input
- `analyzer/src/mixcompanion/cli.py` - The `mixcompanion` console script
- `analyzer/src/mixcompanion/measures/{base,crest,loudness,bands,transients,stereo}.py` - The measurement interface and the five measurements
- `analyzer/src/mixcompanion/report/build.py` - Report builder
- `analyzer/src/mixcompanion/session/offline.py` - Offline snapshot convention and file-to-track matching
- `analyzer/src/mixcompanion/session/hashing.py` - Canonical snapshot hash
- `analyzer/tests/golden/`, `analyzer/tests/properties/`, `analyzer/tests/schemas.py` and 12 files under `analyzer/tests/unit/` - Tests and shared test helpers
- `tools/gen_golden.py` - Golden audio generator and checker
- `tests/golden/audio/*.wav` (18), `tests/golden/checksums.sha256`, `tests/golden/expected/*.json` (5) - Golden data
- `schemas/fixtures/valid/mix-report/v0/mix-report/transient-strength-null.json`, `schemas/fixtures/invalid/mix-report/v0/mix-report/strength-db-not-number.json` - Fixtures for the new field
- `docs/measurements.md` - Measurement definitions, the band table and the offline convention

### Modified Files

- `analyzer/pyproject.toml`, `analyzer/uv.lock` - New dependencies, the `mixcompanion` script, the pytest `pythonpath` setting and isort first-party settings
- `analyzer/src/mixcompanion/measures/__init__.py` - Registry
- `analyzer/src/mixcompanion/contracts/generated/...`, `companion/src/contracts/generated/...` - Regenerated for mix report 0.2.0
- `analyzer/tests/contracts/test_json_fixtures.py` - Uses the shared `tests/schemas.py` registry
- `schemas/mix-report/v0/mix-report.schema.json`, `schemas/mix-report/v0/examples/*.json`, mix report and MCP output fixtures - The 0.2.0 bump
- `THIRD_PARTY.md` - Rows for numpy, scipy, soundfile, hypothesis and pyloudnorm
- `analyzer/README.md` - "Analyze audio files" section
- `docs/contracts/README.md` - Mix report 0.2.0 history and the "Snapshot hash" section
- `docs/IMPLEMENTATION.md` - Dated F4 notes in §2 and §6 Q19. The standalone bold labels in §6 and §7 became `###` headings so `check-md` passes (formatting only)
- `docs/README.md` - Link to `docs/measurements.md`
- `tests/golden/README.md` - How golden audio is generated, checked and regenerated

### Deleted Files

- None

## Key Implementation Details

### Filter bank, not FFT, for bands

Band energies come from a per-block IIR filter bank rather than an FFT, so the same code ports directly to the probe's feature mode in F11. The cost is speed. The filter bank is most of the analysis time (see Performance Impact).

### Own BS.1770 code, with pyloudnorm only as an oracle

The analyzer has its own loudness code, so the code F11 ports is the same code the goldens check. It also exposes the K-weighted signal that momentary and short-term loudness need. Integrated loudness matches pyloudnorm within 0.05 LU at three sample rates, and pyloudnorm is a dev dependency only.

### Transient detector without librosa

Two linear one-pole followers can run as vectorized `scipy.signal.lfilter` calls and port as a few lines of C++. librosa would have brought in numba and made the port harder. Phase 5 changed the planned 1 ms attack/10 ms release fast follower and 50 ms slow follower, because a 50 ms slow follower hid a quiet hat after a kick's tail.

### Offline convention shared with F6

The synthetic snapshot (negative `lom_id`s, file stems as track names) and the file-to-track matching are in `session/offline.py`, not the CLI, so F6's `analyze_files(snapshot_path?)` reuses them unchanged. The snapshot hash rule is in `docs/contracts/README.md`, so F6 and F7 hash a snapshot the same way.

### Architecture Changes

- `mixcompanion.measures` is the plug-in point for measurements, and the registry is the single source of `measure_versions`.
- The mix report contract is now at 0.2.0. The change is additive, so 0.1.0 reports without `strength_db` still validate.

## Testing

### Test Coverage

Measured with `pytest --cov-branch` on 2026-12-13 (generated contract code is omitted, as in F2):

- **Line (statement) coverage:** 99.69% (645 of 647 statements; target: the Level 1 baseline of 50%)
- **Branch coverage:** 98.6% (146 of 148 branches)
- **Combined:** 99.50%

Every F4 module is at 100% line and branch coverage. The two misses are in F2's `contracts/probe_frame.py`.

### Test Strategy

- **Golden tests** for each measure against generated signals with analytic or regression answers and per-case tolerances, plus the EBU 3341 cases and the pyloudnorm oracle.
- **Property tests** (hypothesis) for gain invariance, polarity, channel swap, time shift (band energies drop by exactly `10·log10(new length / old length)`), and silence or very short input giving `null` or zero, never an exception or a NaN.
- **Unit tests** for audio input, the registry, the offline snapshot and matching, hashing, the report builder and the CLI, including every error and exit code.
- **Schema validation:** the CLI's output and the offline snapshot are validated with `jsonschema` (Draft 2020-12, format checking on) against the F2 registry.
- **Timing check:** a 16-track, 30-second run, opt-in with `MIXCOMPANION_TIMING=1`.

### Test Results

- analyzer pytest: 756 collected, 755 passed, 1 skipped (the opt-in timing check)
- New tests added: 379 in 28 new test files, plus contract cases for the two new fixtures
- ruff, ruff format and pyright (strict): clean
- `tests/contracts/run.sh` (Python, TypeScript and C++) and `tools/codegen.sh --check`: pass
- `tools/check_third_party.py` and `tools/gen_golden.py --check`: pass
- companion build, typecheck, lint and tests (215 of 215): pass
- `check-md`: clean on every tracked Markdown file except `docs/ADR.md`, which has 12 standalone-bold violations from before F4 (F4 doesn't touch it)

## Documentation

### Structured API Documentation

- Each measurement module's docstring gives its full definition: windows, filters, constants, units and `null` cases. These docstrings are what F11 ports.
- `audio.py`, `report/build.py`, `session/offline.py`, `session/hashing.py` and `cli.py` have docstrings on every public function.

### Implementation Documentation

- `docs/measurements.md`: one section per measurement, the 31-band table and the offline convention, linking to the module docstrings.
- `docs/contracts/README.md`: the mix report 0.2.0 history and the snapshot hash rule.
- `tests/golden/README.md`: how the golden audio is generated, checked and regenerated.

### Source Comments

- Non-obvious choices are commented where they're made, such as the bilinear transform for K-weighting, the Nyquist handling for bands, the 2 dB strength floor and the `exclude_unset` dump.

### Usage Documentation

- `analyzer/README.md`: an "Analyze audio files" section with examples of `mixcompanion analyze`.

## Permanent Documentation Assessment

### Documentation Preserved

Per `kb/leap-settings.md`, architecture decisions stay in `docs/` and not in `kb/adr/` or `kb/meta/`. What F4 decided that later features need is already in permanent docs:

- `docs/measurements.md`: every measurement definition, the band layout (Decision 2), the transient constants (Decision 5) and the offline convention (Decision 11)
- `docs/contracts/README.md`: the snapshot hash rule (Decision 12) and mix report 0.2.0
- `docs/IMPLEMENTATION.md` §2 and §6 Q19: dated F4 notes on where each placeholder is defined
- `tests/golden/README.md`: the golden audio process

The rest of goals.md (dependency choices, phase reasoning) concerns this feature only and doesn't need preserving.

## Breaking Changes

None. The mix report bump to 0.2.0 only adds an optional field, and nothing outside this branch produces or consumes reports yet.

## Migration Guide

No action is required.

### For Developers

1. Run `uv sync` in `analyzer/` to install the new dependencies.
2. After changing `tools/gen_golden.py`, run it to regenerate the audio and checksums, and commit both. CI runs `--check`.
3. When F3 merges first, expect conflicts in `analyzer/pyproject.toml` (`[project.scripts]`), `analyzer/uv.lock` and `THIRD_PARTY.md`. Keep both sides and regenerate `uv.lock` with `uv lock`.

## Known Limitations

- **Speed:** 18.2 s for 16 tracks of 30 s against a 10 s target, about 17 s of it band energies. This is recorded, not a gate (ADR-005). The likely fix is running the low bands at a reduced sample rate.
- **Report size:** at 18 tracks, the golden report is 82 KB, above §4.1's "a few KB". It's passed on to F5, which may move band energies to `detail` (a breaking change).
- **Golden checksums across platforms:** so far verified on macOS only. CI on Linux checks them once the branch is pushed.
- **Whole-file RMS:** silence (such as a part that enters late) lowers RMS and raises crest. The developer accepted this on 2026-12-12 while the measures are placeholders.
- **Placeholders:** every measurement is `status: placeholder` until the listening experiment validates it.

## Future Work

- F5: findings, masking and the reference delta built on `BANDS`, plus the report size budget.
- F6: `analyze_files` reusing `session/offline.py`.
- F8: applying fader and pan from the snapshot, and naming F3 capture files through `probe_map`.
- F11: native ports of each measurement against these goldens.
- Not in F4: loudness range (EBU 3342), true peak, short-time correlation and resampling.

## Performance Impact

- Baseline: no measurement existed before F4.
- After: about 1.07 s per 30-second stereo track for band energies, and 18.2 s for the whole 16-track, 30-second set on the developer's Mac.
- Impact: new cost, over the 10 s target. Recorded, not blocking.

## Related Issues

- None. The spec is F4 in `docs/IMPLEMENTATION.md` §3.

## Verification Steps

1. Check out the branch: `git checkout murreyjs/f4-per-track-measures`
2. Install: `cd analyzer && uv sync`
3. Run the tests: `uv run pytest` (add `MIXCOMPANION_TIMING=1` for the timing check)
4. Lint and type-check: `uv run ruff check . && uv run ruff format --check . && uv run pyright`
5. Check contracts and generated code: `tests/contracts/run.sh` and `tools/codegen.sh --check` from the repository root
6. Check golden audio and dependencies: `uv run python ../tools/gen_golden.py --check` and `uv run python ../tools/check_third_party.py`
7. Try it: `uv run mixcompanion analyze ../tests/golden/audio/*.wav --detail full | head -50`
