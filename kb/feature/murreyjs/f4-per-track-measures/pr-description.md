# F4 Per-Track Measurements

**Branch:** `murreyjs/f4-per-track-measures`<br>
**Base Branch:** `main`<br>
**Completion Summary:** [`kb/feature/murreyjs/f4-per-track-measures/completion-summary.md`](completion-summary.md)

---

## Summary

F4 is the first time the analyzer measures audio. It adds five per-track placeholder measurements: loudness, crest factor and level, a 31-band spectrum, transients, and stereo width and correlation. It also adds a `mixcompanion analyze FILE...` command that prints a mix report, and the report validates against the schema. Under ADR-005, the Python modules, their docstrings and their golden tests are the spec for F11's native port. Every measurement carries `status: placeholder`. This meets the F4 "Done when" in `docs/IMPLEMENTATION.md` §3.

## Key Changes

- **Measurements (`analyzer/src/mixcompanion/measures/`):** one module per measure, with a shared interface and a registry that supplies `meta.measure_versions`.
  - `loudness.py`: the analyzer's own BS.1770-4 code (K-weighting at any sample rate, gating, momentary and short-term series). pyloudnorm is a test-only oracle.
  - `crest.py`: sample peak, whole-file RMS and crest, in dBFS and dB.
  - `bands.py`: 31 ISO third-octave bands from a Butterworth filter bank, not an FFT, so it ports to the probe's per-block feature mode. `BANDS` is the shared layout for F5 and F11.
  - `transients.py`: two one-pole envelope followers, with no librosa. The constants were set against the drum-hit goldens.
  - `stereo.py`: phase-meter correlation and side-energy width.
- **Report and CLI:**
  - `report/build.py` builds the `MixReport`.
  - `session/offline.py` holds the offline snapshot convention and file-to-track matching, which F6 reuses.
  - `session/hashing.py` holds the canonical (RFC 8785) snapshot hash.
  - `cli.py` adds the `mixcompanion analyze` script. Exit code 1 means the input can't be analyzed, and 2 means a usage error.
- **Contract:** the mix report goes to 0.2.0 with an optional `transients.strength_db`. This is additive. The fixtures were updated first, then the pydantic and TypeScript types were regenerated.
- **Golden data:**
  - `tools/gen_golden.py` writes 18 float WAVs (8.6 MiB) from a fixed seed. Its `--check` mode verifies the checksums.
  - Expected values and tolerances are in `tests/golden/expected/`.
  - The EBU 3341 cases are generated in the test and aren't committed.
- **Dependencies (all in `THIRD_PARTY.md`):** numpy, scipy and soundfile (runtime), and hypothesis and pyloudnorm (dev).
- **Docs:**
  - New: `docs/measurements.md`.
  - Updated: the contracts, golden and analyzer READMEs.
  - Dated F4 notes in `docs/IMPLEMENTATION.md` §2 and §6 Q19.

## Testing

- **Coverage:** 99.69% of lines and 98.6% of branches (floor 50%). Every F4 module is at 100%. The only gaps are two guard lines in F2's `probe_frame.py`.
- **Test count:** 755 analyzer tests pass, 379 of them new, and 1 is skipped. The companion passes 215 of 215.
  - golden: per-measure goldens, the EBU 3341 cases, and the pyloudnorm oracle at three sample rates
  - property (hypothesis): gain, polarity, channel swap, time shift, and silence or very short input
  - unit: audio input, the offline snapshot, hashing, the report builder, and every CLI error path
- **Other checks that pass:**
  - ruff and pyright (strict)
  - `tests/contracts/run.sh` (Python, TypeScript and C++)
  - `tools/codegen.sh --check`
  - `tools/check_third_party.py`
  - `tools/gen_golden.py --check`

## Breaking Changes

None. The 0.2.0 bump adds only an optional field.

## Review Focus

- **Measurement definitions:** `docs/measurements.md` and the module docstrings are what F11 ports. The placeholder choices for transients and width have no standard behind them ([goals.md](goals.md) Decisions 5 and 6).
- **Shared conventions:** the band layout (Decision 2), the offline track convention (Decision 11) and the snapshot hash (Decision 12). F5, F6 and F7 build on these.
- **Known limitations:**
  - A 16-track, 30-second set takes 18.2 s against a 10 s target, and band energies are most of that.
  - The 18-track golden report is 82 KB against §4.1's "a few KB". That question is passed on to F5.
  - Both are recorded but don't block the merge.
- **CI:** this is the first run of the golden checksums on Linux. They have only been checked on macOS.
- **F3 conflicts:** if F3 merges first, `analyzer/pyproject.toml`, `uv.lock` and `THIRD_PARTY.md` will conflict. Regenerate `uv.lock` with `uv lock`.

## How to Verify

1. Check out the branch: `git checkout murreyjs/f4-per-track-measures`
2. Install: `(cd analyzer && uv sync)`
3. Run the tests: `(cd analyzer && uv run pytest)`. Add `MIXCOMPANION_TIMING=1` for the timing check.
4. Check contracts and golden audio: `tests/contracts/run.sh`, `tools/codegen.sh --check` and `(cd analyzer && uv run python ../tools/gen_golden.py --check)`
5. Try it: `(cd analyzer && uv run mixcompanion analyze ../tests/golden/audio/*.wav --detail full)`

---

**For full implementation details, test strategy and documentation:** see [`completion-summary.md`](completion-summary.md) in the feature directory.
