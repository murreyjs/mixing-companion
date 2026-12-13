# Golden tests

Generated test audio plus the expected numbers for each measurement. A script in `tools/` generates the audio from a fixed seed, and it is committed with checksums. Never add third-party audio (MUSDB18, MedleyDB, Mixing Secrets) here.

The Python measurements and these goldens are the spec for any native port (ADR-005). What each measurement computes is in [docs/measurements.md](../../docs/measurements.md).

## Layout

```text
tests/golden/
├── audio/<case>.wav        generated signals, 32-bit float WAV at 48 kHz
├── checksums.sha256        SHA-256 of every WAV, checked by the generator
└── expected/<measure>.json expected value and tolerance per case and result field
```

## Generating the audio

[`tools/gen_golden.py`](../../tools/gen_golden.py) builds every case in its `CASES` list in float64, each from its own fixed seed (numpy PCG64). It writes the WAV header itself rather than through libsndfile, so the bytes depend only on the samples. Run it from the repo root:

```sh
uv run --project analyzer python tools/gen_golden.py            # rewrite tests/golden/audio and checksums
uv run --project analyzer python tools/gen_golden.py --check    # fail if tests/golden/ differs
uv run --project analyzer python tools/gen_golden.py --out DIR  # write DIR/audio and DIR/checksums.sha256
```

To add or change a case, edit `CASES` in the script, rerun it, and commit the WAVs and `checksums.sha256` together. `analyzer/tests/golden/test_generator.py` regenerates the audio into a temporary folder and fails if it doesn't match the checksums. Keep the signals short (most are a few seconds) so the folder stays under 10 MB without Git LFS.

The EBU Tech 3341 loudness cases aren't stored here. `analyzer/tests/golden/test_loudness_ebu3341.py` generates them from their published description, which avoids the question of their license (IMPLEMENTATION.md §5).

## Expected values

Each `expected/<measure>.json` holds, for each case, the expected value of each result field:

```json
{
  "cases": {
    "sine_1k_0dbfs": {
      "peak_dbfs": { "value": 0.0, "tolerance": 0.01, "source": "analytic" }
    }
  }
}
```

- `value` can be `null`, meaning the measurement must return no value.
- `tolerance` is an absolute tolerance in the field's unit.
- `source` is `analytic` when the answer comes from maths (a sine's level, a correlation of 1), or `regression` when it is the Python output, frozen as the spec a native port must match (drum-hit strengths, pink-noise band energies).

The audio for a case is `audio/<case>.wav`. [`analyzer/tests/golden/harness.py`](../../analyzer/tests/golden/harness.py) loads the files, and each golden test module runs one test per case and field. Run them from `analyzer/`:

```sh
uv run pytest tests/golden
```

Changing a `regression` value means the measurement's definition changed, so it also bumps that measurement's version.
