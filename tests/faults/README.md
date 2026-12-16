# Synthetic-Fault Suite

The quality gate for relations and findings until the listening experiment happens (`docs/IMPLEMENTATION.md` §5, F5 goals.md REQ-10 to REQ-12 and Decisions 14 and 15). A generated clean mix gets one injected fault per case. Each fault must come out as the top finding of its type, on the right tracks and region. Clean controls must stay quiet.

## Files

| File | What it is |
| --- | --- |
| `generate.py` | The seeded generator: the clean mix, the reference, the faults, `CASES`, `write_case` and `write_mix`. It uses numpy and scipy only and imports no analyzer code. Its docstring is the full spec of every source and fault. |
| `expected.json` | Per case, the finding that must rank top of its type, written before the rules (TDD), plus the suite's `severity_threshold`. A control expects an empty list. |
| `snapshot.json` | A Live snapshot of the generated set, for F6's validator and F10's eval. |

Audio isn't committed. The tests generate it in memory or in a temporary folder.

## The Clean Mix

Six tracks, four bars at 120 BPM (8 s), 48 kHz, every fader at unity, with the master as their plain sum:

| Track | Channels | Content | Main region |
| --- | --- | --- | --- |
| Kick | mono | 60 Hz sine hits with a click | 63 |
| Snare | mono | band-passed noise (1–3 kHz) with a 200 Hz body | 2000 |
| Hats | mono | high-passed noise bursts | 8000 |
| Bass | mono | G2–D3 notes with harmonics and a sub-octave | 125 |
| Keys | stereo | decaying G4–E5 chords, each note panned a little | 500 |
| Pad | stereo | detuned sustained G3–E4 chords | 250 |

The clean master peaks near −8 dBFS, so the hot-mix case still doesn't clip. The reference is the same arrangement rendered from another seed.

## Cases

| Case | Fault | Expected top finding |
| --- | --- | --- |
| `bass_boost_kick_region` | Bass +6 dB peaking EQ at 63 Hz | masking, `band_overlap`, Bass+Kick, 63 |
| `squash_kick` | Kick limited 9 dB under its peak, RMS restored | transient, `strength_db`, Kick |
| `compress_master` | master compressed (4:1, 18 dB under its peak), RMS restored | crest, `crest_db`, Master |
| `narrow_master` | master side −12 dB | stereo, `width`, Master |
| `flip_keys_polarity` | Keys' right channel inverted | stereo, `correlation`, Keys |
| `keys_high_mid_hump` | Keys +6 dB peaking EQ at 4 kHz | reference delta, `energy_db`, Master, 4000 |
| `hot_mix` | every track and the master +6 dB | loudness, `integrated_lufs`, Master |
| `clean_with_reference` | none | nothing at or above the threshold |
| `clean_no_reference` | none, no reference | nothing at or above the threshold |
| `clean_other_seed` | none, another seed | nothing at or above the threshold |

Every fault case uses the reference. The faults that take a size (`bass_boost_kick_region` and `keys_high_mid_hump` take `gain_db`, `narrow_master` takes `side_gain_db`) are what the key stability tests grow. A fault of size 0 (`gain_db=0` or `side_gain_db=0`) returns the clean mix, which is how F9 "applies the fix".

## Status

Every case passes except masking. The masking placeholder can't tell the 6 dB bass boost from the clean mix's Keys and Pad, which overlap at similar levels in 500 ([findings.md § Masking](../../docs/findings.md#masking), F5 goals.md Decision 6). So these are strict xfails, and they turn into failures, which flags them, once masking passes:

- `bass_boost_kick_region`
- the "no masking finding" check on the three controls
- the bass boost in the key stability test

Masking is also off in reports (F5 Phase 9), so every case's default report must have no masking finding. The masking xfails build their report with masking on, through `analyze_with_masking` in `run.py`, and count only an assertion failure as expected. F5b (Masking model) in IMPLEMENTATION.md §3 owns the fix.

The controls still gate every other rule.

## Running

The regression tests are in `analyzer/tests/faults/`:

| Test file | What it checks |
| --- | --- |
| `test_suite.py` | Writes each case, runs `mixcompanion analyze` on it with `snapshot.json`, and checks the expected top finding, or for a control that nothing reaches the threshold. It checks that no default report has a masking finding. Masking expectations run as their own strict-xfail test, with masking on. It also checks that every key follows the key format and is unique. |
| `test_stability.py` | A fault's key stays the same as it grows, with severity rising: the Keys 4 kHz boost at 6, 9 and 12 dB and the narrowed master at −6, −9 and −12 dB. Two runs give the same findings. |
| `test_budget.py` | The size budget: 16 tracks from three seeds at varied gains, 4 s, plus master and a reference. The default report must be at most 12 KB compact with 12 findings. |
| `test_generator.py`, `test_fixtures.py` | The generator's determinism and faults, `expected.json` and `snapshot.json`. |

`run.py` holds the shared step: run `analyze` on written files and check the report against the schema. `analyze_with_masking` builds the same report in process with masking on.

```sh
cd analyzer && uv run pytest tests/faults
```

To write the cases out, for F6, F10 or a manual `mixcompanion analyze`:

```sh
uv run --project analyzer python tests/faults/generate.py --out /tmp/faults            # all cases
uv run --project analyzer python tests/faults/generate.py --out /tmp/faults hot_mix    # one case
```

In F5, `pytest tests/faults` took about 110 s on the developer's Mac, over the 60 s target, which is recorded rather than gated.

Each case lands in `<out>/<case>/` as `Kick.wav` … `Pad.wav`, `Master.wav` and, when the case has one, `reference.wav`, all 32-bit float. The file names match `snapshot.json`, so you can pass the files with `--snapshot tests/faults/snapshot.json` and the master with `--master`.

## The Fixture Snapshot

`snapshot.json` has the six tracks (LOM ids 11–16) and the master (LOM id 3), every mixer at unity and center, and these built-in devices:

- Kick: Compressor
- Snare: Drum Buss
- Bass and Keys: EQ Eight
- Pad: Utility
- Master: Glue Compressor, then Utility

The devices are neutral, so they don't describe the faults. The class names (`Compressor2`, `DrumBuss`, `Eq8`, `StereoGain`, `GlueCompressor`) and the parameter names and ranges are written from knowledge of the Live 11 API. They haven't been checked against a capture. Only EQ Eight's ±15 dB band gains are pinned by a test. Once F7's companion can dump a real snapshot, replace the device entries with a capture of the same devices.

## Reuse in F6 and F10

- **F6** can run `analyze_files` on written cases. Its validator tests use `snapshot.json` for a suggestion on the wrong track or a value outside a parameter's range.
- **F9** can apply a fix by calling a fault with size 0, then match findings before and after by key.
- **F10** can write the cases with `generate.py --out` and use `expected.json` as the ground truth for its eval.
- `write_mix(mix, reference, folder)` writes any `Mix`, such as a fault at another size or a set built from several seeds. `write_case(name, out_dir)` is the same for a named case.
