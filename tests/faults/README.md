# Synthetic-Fault Suite

The quality gate for relations and findings until the listening experiment happens (`docs/IMPLEMENTATION.md` §5, F5 goals.md REQ-10 to REQ-12 and Decisions 14 and 15). A generated clean mix gets one injected fault per case. Each fault must come out as the top finding of its type, on the right tracks and region. Clean controls must stay quiet.

## Files

| File | What it is |
| --- | --- |
| `generate.py` | The seeded generator: the clean mix, the reference, the faults, `CASES` and `write_case`. It uses numpy and scipy only and imports no analyzer code. Its docstring is the full spec of every source and fault. |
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

Every fault case uses the reference. A fault of size 0 (`gain_db=0` or `side_gain_db=0`) returns the clean mix, which is how F9 "applies the fix".

## Running

The regression tests are in `analyzer/tests/faults/`. `test_suite.py` writes each case and runs `mixcompanion analyze` on it with `snapshot.json`:

```sh
cd analyzer && uv run pytest tests/faults
```

To write the cases out, for F6, F10 or a manual `mixcompanion analyze`:

```sh
uv run --project analyzer python tests/faults/generate.py --out /tmp/faults            # all cases
uv run --project analyzer python tests/faults/generate.py --out /tmp/faults hot_mix    # one case
```

Each case lands in `<out>/<case>/` as `Kick.wav` … `Pad.wav`, `Master.wav` and, when the case has one, `reference.wav`, all 32-bit float. The file names match `snapshot.json`, so you can pass the files with `--snapshot tests/faults/snapshot.json` and the master with `--master`.

## The Fixture Snapshot

`snapshot.json` has the six tracks (LOM ids 11–16) and the master (LOM id 3), every mixer at unity and center, and these built-in devices:

- Kick: Compressor
- Snare: Drum Buss
- Bass and Keys: EQ Eight
- Pad: Utility
- Master: Glue Compressor, then Utility

The devices are neutral, so they don't describe the faults. The class names (`Compressor2`, `DrumBuss`, `Eq8`, `StereoGain`, `GlueCompressor`) and the parameter names and ranges are written from knowledge of the Live 11 API. They haven't been checked against a capture. Only EQ Eight's ±15 dB band gains are pinned by a test. Once F7's companion can dump a real snapshot, replace the device entries with a capture of the same devices.
