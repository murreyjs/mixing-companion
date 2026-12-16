# Measurements

The analyzer measures each track with the five measurements below (F4). How tracks are compared with each other and with a reference, and how findings come from that, is in [findings.md](findings.md) (F5). Each is a module in [`analyzer/src/mixcompanion/measures/`](../analyzer/src/mixcompanion/measures/). The module docstring is the detailed spec: every window, filter and constant. A native port (F11) works from the docstring and the [golden tests](../tests/golden/README.md) (ADR-005). This page is the overview, and if it ever disagrees with a docstring, the docstring wins.

Every measurement is a **placeholder** until the listening experiment validates it (IMPLEMENTATION.md §6 Q19). The report says so in `meta.measure_versions`, where every entry has `status: placeholder`.

## Common rules

- **Input:** one track's audio as float64, shaped `(frames, channels)`, with one or two channels. `mixcompanion.audio` reads WAV, AIFF and FLAC. It refuses files with more than two channels, and a set of files whose sample rates differ (there's no resampling).
- **Channels:** stereo correlation and width use the two channels separately. Loudness sums the channels' K-weighted powers with weight 1.0. Peak, RMS, band energies and transient strength pool all samples of all channels together.
- **Scale:** dBFS is relative to digital full scale (1.0). A full-scale sine has a peak of 0 dBFS and an RMS of −3.01 dBFS (no AES17 +3 dB).
- **Span:** every value covers the whole file (the section), so silence in a file lowers its RMS and band energies and raises its crest.
- **No value:** where a value can't be measured (silence, a mono file for stereo, a file too short), it is `null`. Counts are 0. A measurement never returns NaN or infinity, and never raises on such input.
- **Versions:** each measurement has a semver version in `meta.measure_versions`. Changing a definition or a constant bumps it.

| Measurement | Registry name | Version | Module | Report fields (`tracks[].summary`) |
| --- | --- | --- | --- | --- |
| [Crest factor and level](#crest-factor-and-level) | `crest` | 0.1.0 | [`crest.py`](../analyzer/src/mixcompanion/measures/crest.py) | `peak_dbfs`, `crest_db` |
| [Loudness](#loudness) | `loudness` | 0.1.0 | [`loudness.py`](../analyzer/src/mixcompanion/measures/loudness.py) | `integrated_lufs`, `short_term_lufs_max`; `detail.short_term_lufs` with `--detail full` |
| [Band energies](#band-energies) | `bands` | 0.1.0 | [`bands.py`](../analyzer/src/mixcompanion/measures/bands.py) | `band_energies` |
| [Transients](#transients) | `transients` | 0.1.0 | [`transients.py`](../analyzer/src/mixcompanion/measures/transients.py) | `transients.count`, `transients.rate_per_second`, `transients.strength_db` |
| [Stereo](#stereo) | `stereo` | 0.1.0 | [`stereo.py`](../analyzer/src/mixcompanion/measures/stereo.py) | `correlation`, `width` |

The measurements also compute values the summary leaves out to keep the report small: RMS, and the momentary loudness series.

## Crest factor and level

- **Peak:** `peak_dbfs = 20·log10(max |x|)`, the sample peak with no oversampling. True peak is out of scope.
- **RMS:** `rms_dbfs = 10·log10(mean(x²))` over the whole file.
- **Crest:** `crest_db = peak_dbfs − rms_dbfs`, clamped at 0 to remove rounding error.
- **Units:** dBFS for peak and RMS, dB for crest.
- **`null` cases:** all three for an empty file or digital silence.

## Loudness

ITU-R BS.1770-4, written out in the analyzer. pyloudnorm is only a test oracle.

- **K-weighting:** a high shelf then the RLB high-pass. At 48 kHz the coefficients are the BS.1770-4 tables. At other rates they come from the analog prototype through the bilinear transform.
- **Blocks:** a 100 ms hop. Momentary blocks are 400 ms and short-term windows 3 s, starting on every hop where they fit in full. A block's loudness is `−0.691 + 10·log10(z)`, where `z` sums the channels' mean squares.
- **Integrated:** gated with an absolute gate at −70 LUFS and a relative gate at −10 LU.
- **Short-term maximum:** the highest short-term value.
- **Series:** with `--detail full`, each track's `detail.short_term_lufs` holds every short-term value at the 100 ms hop. A block of exact silence is `null`.
- **Units:** LUFS.
- **`null` cases:** integrated is `null` when no block passes the absolute gate, which includes silence and files shorter than 400 ms. The short-term maximum is `null` for files shorter than 3 s and when it isn't above −70 LUFS.

## Band energies

Energy in 31 third-octave bands. `BANDS` in `bands.py` is the shared band layout: F5 (masking and the reference delta) and F11 (feature frames) import it rather than copy it.

- **Bands:** the 31 ISO 266 third-octave bands from 20 Hz to 20 kHz. Band `n` (n = −17…13) has the base-10 exact center `1000·10^(n/10)` Hz and edges `center·10^(±1/20)`, so neighbouring bands share an edge.
- **Filters:** a 6th-order Butterworth band-pass per band (three second-order sections, −3 dB at both edges), run from zero state over each channel. It's a filter bank rather than an FFT because a filter bank runs per block, which ports straight to the probe's feature mode (F11).
- **Near Nyquist:** a band's upper edge is cut to `0.999 · rate/2`. A band whose lower edge is at or above that cut has no filter. At 48 kHz no band is cut. At 44.1 kHz the 20 kHz band's upper edge is cut to 22028 Hz.
- **Energy:** `10·log10(mean(y²))` of the filtered signal over the whole file, all channels pooled. A full-scale sine at a band center reads −3.01 dB.
- **Blocks (F5):** the same filtered signal also gives a mean square per 100 ms block (the loudness hop), all channels pooled. A partial last block keeps its true length, so the whole-file mean square is the length-weighted mean of the block values. The whole-file energy is still computed directly, so it is unchanged from F4. Masking and the ten octave regions use the blocks ([findings.md](findings.md#octave-regions)).
- **Report:** each `band_energies` entry gives `low_hz` and `high_hz` (the filter's edges, rounded to 0.1 Hz) and `energy_db`, in the order of the table below. Since mix report 0.3.0, the default report leaves `summary.band_energies` empty, for the size budget. `--detail full` fills it and adds `detail.band_energies` and `detail.region_energies`.
- **Units:** dBFS.
- **`null` cases:** a band's `energy_db` is `null` when the band has no filter, the file is empty, or its mean square is below −200 dBFS.

| # | Label | Center (Hz) | Low edge (Hz) | High edge (Hz) |
| --- | --- | --- | --- | --- |
| 1 | 20 | 19.95 | 17.78 | 22.39 |
| 2 | 25 | 25.12 | 22.39 | 28.18 |
| 3 | 31.5 | 31.62 | 28.18 | 35.48 |
| 4 | 40 | 39.81 | 35.48 | 44.67 |
| 5 | 50 | 50.12 | 44.67 | 56.23 |
| 6 | 63 | 63.10 | 56.23 | 70.79 |
| 7 | 80 | 79.43 | 70.79 | 89.13 |
| 8 | 100 | 100.00 | 89.13 | 112.20 |
| 9 | 125 | 125.89 | 112.20 | 141.25 |
| 10 | 160 | 158.49 | 141.25 | 177.83 |
| 11 | 200 | 199.53 | 177.83 | 223.87 |
| 12 | 250 | 251.19 | 223.87 | 281.84 |
| 13 | 315 | 316.23 | 281.84 | 354.81 |
| 14 | 400 | 398.11 | 354.81 | 446.68 |
| 15 | 500 | 501.19 | 446.68 | 562.34 |
| 16 | 630 | 630.96 | 562.34 | 707.95 |
| 17 | 800 | 794.33 | 707.95 | 891.25 |
| 18 | 1000 | 1000.00 | 891.25 | 1122.02 |
| 19 | 1250 | 1258.93 | 1122.02 | 1412.54 |
| 20 | 1600 | 1584.89 | 1412.54 | 1778.28 |
| 21 | 2000 | 1995.26 | 1778.28 | 2238.72 |
| 22 | 2500 | 2511.89 | 2238.72 | 2818.38 |
| 23 | 3150 | 3162.28 | 2818.38 | 3548.13 |
| 24 | 4000 | 3981.07 | 3548.13 | 4466.84 |
| 25 | 5000 | 5011.87 | 4466.84 | 5623.41 |
| 26 | 6300 | 6309.57 | 5623.41 | 7079.46 |
| 27 | 8000 | 7943.28 | 7079.46 | 8912.51 |
| 28 | 10000 | 10000.00 | 8912.51 | 11220.18 |
| 29 | 12500 | 12589.25 | 11220.18 | 14125.38 |
| 30 | 16000 | 15848.93 | 14125.38 | 17782.79 |
| 31 | 20000 | 19952.62 | 17782.79 | 22387.21 |

## Transients

There's no standard for transient strength. The definition follows the PRD's example ("its first 10 ms are only about 4 dB above its sustain"), and the drum-hit goldens pin it down.

- **Detector:** the mean of the channels' rectified samples, followed by two one-pole envelopes, fast (1 ms) and slow (15 ms). A candidate onset is where the fast envelope rises more than 10 dB above the slow one and reaches −60 dBFS within the attack window. Candidates within 50 ms of the previous one are ignored, so one hit counts once. Because the onset depends only on the envelopes' ratio, a gain never moves it.
- **Strength of an onset:** `10·log10(E_attack / E_sustain)`, the energy ratio between the first 10 ms after the onset and the 50 ms after that, all channels pooled. It is capped at 60 dB, which is also the value when the sustain is silent.
- **Onsets:** a candidate counts only if its strength is at least 2 dB, so a level step (noise or a tone that starts and stays) isn't a transient. A candidate whose sustain window runs past the end of the file doesn't count.
- **Results:** `count` is the number of onsets, `rate_per_second` is count per second of audio, and `strength_db` is the median strength over the onsets.
- **Units:** a count, onsets per second, and dB.
- **`null` cases:** `strength_db` is `null` when there are no onsets. Silence, empty files and very short files give a count of 0 and a rate of 0.

The module docstring records how the constants were tuned in Phase 5 and the margins they leave.

## Stereo

Both values cover the whole file.

- **Correlation:** `Σ L·R / √(Σ L² · Σ R²)` with no mean removal (the phase-meter definition), from −1 to 1. Identical channels give 1, inverted R gives −1, and independent signals give about 0. A level difference between the channels doesn't change it.
- **Width:** `Σ S² / (Σ M² + Σ S²)`, with `M = (L+R)/2` and `S = (L−R)/2`, from 0 to 1. It's the side energy as a share of the total. Identical channels give 0, inverted R gives 1, and equal-level independent signals give 0.5.
- **`null` cases:** both are `null` for a mono file, an empty file and digital silence. If only one channel is silent, correlation is `null` and width is 0.5.

## Offline convention

`mixcompanion analyze` (see the [analyzer README](../analyzer/README.md#analyze-audio-files)) measures audio files without a Live session. F6's `analyze_files` uses the same rules. They are in [`session/offline.py`](../analyzer/src/mixcompanion/session/offline.py) and [`report/build.py`](../analyzer/src/mixcompanion/report/build.py).

- **Without a snapshot:** the analyzer builds a synthetic one with one `audio` track per file, in argument order. Each track has index = position, name = file stem, and `lom_id = −(index + 1)`, which is negative so it can't collide with a real LOM id. The mixer is at unity gain and center pan, there are no sends or devices, and output goes to Master. `--master FILE` adds that file as the `master` track (index 0, `lom_id` −1000), listed last as in Live. The set's tempo is `--tempo`, default 120 BPM.
- **With `--snapshot`:** each file matches the snapshot track whose name equals its stem, case-sensitively first and then case-insensitively. A file that matches no track or more than one, and two files that match the same track, are errors. `--master` matches the snapshot's one `master` track whatever its name. The tempo comes from the snapshot, so `--tempo` is refused.
- **Section:** from 0 to the files' common length. Files of different lengths are cut to the shortest, with a warning on stderr when more than 10 ms is cut. Beats come from seconds and the tempo.
- **Report:** `capture.mode` is `offline`, `findings` holds the ranked findings ([findings.md](findings.md)), and `meta.snapshot_hash` is the hash of the snapshot used ([hash rule](contracts/README.md#snapshot-hash)). `--snapshot-out PATH` writes that snapshot, so a later run can reuse it.
- **Fader and pan:** each file is measured as it is. F5's relations and the summed mix take a gain per track, which is 0 dB offline. F8 sets it from the snapshot's fader, and decides about pan (§6 Q3).
