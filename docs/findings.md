# Relations and Findings

The analyzer turns per-track measurements ([measurements.md](measurements.md)) into ranked findings (F5). Two relations compare tracks with each other and with a reference, a rule set turns those comparisons into candidate findings, and the findings core ranks, keys and caps them. Each piece is a module, and its docstring is the detailed spec for any native port (ADR-005):

| Piece | Module | Version entry in `meta.measure_versions` |
| --- | --- | --- |
| [Octave regions](#octave-regions) | [`measures/regions.py`](../analyzer/src/mixcompanion/measures/regions.py) | none (a layout, not a measurement) |
| [Masking](#masking) | [`relations/masking.py`](../analyzer/src/mixcompanion/relations/masking.py) | `masking` 0.1.0, only when masking runs (off in reports, see [Masking](#masking)) |
| [Reference](#reference) | [`relations/reference.py`](../analyzer/src/mixcompanion/relations/reference.py) | `reference_delta` 0.1.0 |
| [Finding rules](#finding-rules) | [`report/rules.py`](../analyzer/src/mixcompanion/report/rules.py) | `findings` 0.1.0 |
| [Keys, ranking and rounding](#keys-ranking-and-rounding) | [`report/findings.py`](../analyzer/src/mixcompanion/report/findings.py) | covered by `findings` |

This page is the overview. If it ever disagrees with a docstring, the docstring wins.

Every relation and rule is a **placeholder** until the listening experiment validates it (IMPLEMENTATION.md §6 Q10 and Q19), and its `meta.measure_versions` entry has `status: placeholder`. Until then, the [synthetic-fault suite](../tests/faults/README.md) is the quality gate. Changing a rule's constant bumps `findings`, so F9 can tell when two reports' findings aren't comparable.

## Octave regions

Findings and relations work on ten octave regions rather than the 31 third-octave bands. A fix often moves the worst third-octave band to its neighbor. In a region, the finding keeps its key, so F9 can still match it.

- **Regions:** each holds three adjacent bands from the shared `BANDS` table, labeled by its ISO octave center. "31.5" also takes the 20 Hz band, so it holds four, and "16000" holds 12.5k, 16k and 20k. Every band is in exactly one region.
- **Edges:** a region's edges are the table edges of its outer bands, not the Nyquist-cut filter edges. A finding's `band_hz` is these edges, rounded to 0.1 Hz.
- **Energy:** `10·log10` of the sum of the region's band mean squares, over the bands that have a filter. It's `null` when none of its bands has a filter or the sum is below −200 dBFS.
- **Per block:** the band filter bank also gives a mean square per 100 ms block (the loudness hop), so a region has an energy per block as well as for the whole file. The whole-file band energies are unchanged from F4 ([measurements.md § Band energies](measurements.md#band-energies)).
- **Report:** with `--detail full`, each track's `detail` holds its 31 band energies and its ten region energies. The default report leaves `band_energies` empty, for the size budget.

| Region | Low (Hz) | High (Hz) |
| --- | --- | --- |
| 31.5 | 17.8 | 44.7 |
| 63 | 44.7 | 89.1 |
| 125 | 89.1 | 177.8 |
| 250 | 177.8 | 354.8 |
| 500 | 354.8 | 707.9 |
| 1000 | 707.9 | 1412.5 |
| 2000 | 1412.5 | 2818.4 |
| 4000 | 2818.4 | 5623.4 |
| 8000 | 5623.4 | 11220.2 |
| 16000 | 11220.2 | 22387.2 |

## Masking

A band-energy overlap over time, for every unordered pair of non-master tracks and every region (120 pairs for 16 tracks). Group and return tracks count like audio tracks, since offline mode can't tell which tracks feed which.

- **Gain:** each track's `gain_db` (default 0) is added to its block energies before anything is compared. Offline, nothing sets it. F8 sets it from the snapshot's fader. Pan isn't modeled, since channels are pooled.
- **Prominent region:** a region whose whole-file energy is within 12 dB of the track's loudest region, so quiet spill doesn't count. Gain doesn't change which regions are prominent.
- **Active block:** a block above −60 dBFS (after gain) in a prominent region.
- **Overlap:** a block where both tracks are active and within ±6 dB of each other, edge included.
- **Ratio:** overlapping blocks over blocks where either track is active. There's no ratio when either track is never active in the region.

**Status:** these are the starting values, and masking doesn't pass the fault suite yet. At the suite's 6 dB bass boost, the bass sits about 8 dB under the kick's peaks in 63. That's the same relation the clean mix's Pad has to the Keys' note onsets in 500, so a level-proximity measure scores the clean Keys+Pad pair like the fault. No denominator, window or floor tried in F5 separated them (F5 goals.md Decision 6). The suite's masking cases are strict xfails.

**Off in reports (F5 Phase 9):** because the placeholder fires on a clean mix (Keys+Pad in 500, Bass+Pad in 250), reports don't run it. The rule is in `DEFERRED_RULES` and runs only with `build_report(masking=True)` or `run_rules(masking=True)`, which the suite's masking xfails use. The CLI has no switch for it. A report lists `masking` in `meta.measure_versions` only when it ran. F5b (Masking model) in IMPLEMENTATION.md §3 owns the fix and turns it back on (§6 Q10).

## Reference

A reference mix is a file path (`--reference`, or F6's `set_reference`). It's measured with the F4 measurements at its own sample rate and length, so it isn't resampled.

- **The mix:** the master track when the set has one. Otherwise the analyzer sums the tracks, with their gains, but doesn't report a master track for the sum.
- **Loudness-match gain:** mix integrated loudness minus reference integrated loudness. The report gives it in `meta.reference.loudness_match_gain_db`, beside the reference's `path`.
- **Region delta:** the mix's region energy minus the reference's plus the gain. A reference that differs only in level has every delta 0. A region that's silent on either side, or above either file's Nyquist, has no delta.
- **Level comparisons:** loudness, crest and width compare the raw values, without the gain.
- **No loudness:** when either integrated loudness is `null` (a silent file), there's no gain, no delta, no reference comparison and no `meta.reference`. The CLI warns on stderr.

*Update, Dec 18, 2026:* the loudness match can hide the fault it should expose. When a boost raises the mix's loudness (mud near 300 Hz, a bass boost), the gain subtracts most of it, and the region delta falls under the rule's 3 dB threshold. Run on generated faults, a +5 dB boost at 300 Hz on four tracks left a 250 Hz delta of about 2 dB. F6c fixes it (IMPLEMENTATION.md §3).

## Finding rules

Each rule raises a candidate when a value is on the bad side of its target. Against the reference, both directions are bad. Severity is `min(1, (|delta| − threshold) / span)`: 0 at the threshold and 1 at threshold plus span. Candidates with severity 0 are dropped. The fault suite's severity threshold is 0.25.

| Type | `measure` | Unit | Applies to | Compared to | Threshold | Span |
| --- | --- | --- | --- | --- | --- | --- |
| `transient` | `strength_db` | dB | each non-master track with at least 1 onset per second | target 6 dB, fires below | 0 | 4 dB |
| `stereo` | `correlation` | ratio | each stereo track, the master included, or the summed mix | target 0, fires below | 0.2 | 0.5 |
| `crest` | `crest_db` | dB | the mix, only without a reference | target 8 dB, fires below | 0 | 4 dB |
| `masking` (off in reports) | `band_overlap` | ratio | each pair of non-master tracks, per region | target 0.4, fires above | 0 | 0.6 |
| `reference_delta` | `energy_db` | dB | the mix, per region | the reference plus the gain | 3 dB | 6 dB |
| `loudness` | `integrated_lufs` | LUFS | the mix | the reference | 2 LU | 4 LU |
| `crest` | `crest_db` | dB | the mix | the reference | 2 dB | 4 dB |
| `stereo` | `width` | ratio | the mix | the reference | 0.05 | 0.2 |

- **Correlation** fires below −0.2. A stereo correlation near −1 is the polarity-flip signature.
- **Crest:** with a reference, the reference comparison replaces the 8 dB target, so the mix has at most one crest finding.
- **Width:** the threshold was 0.1 until F5 Phase 7. A typical width is about 0.15, so 0.1 let two thirds of the stereo image go before firing.
- **Mix findings** name the master track, or every summed track when there's no master.
- **Versions:** a finding's `measure_version` is its measurement's version (`transients`, `stereo`, `crest`, `loudness`), `masking` for masking, and `reference_delta` for region deltas.
- **Not produced:** `spectral_balance`. Without a reference there's no target curve before listening, and the reference delta covers tonal balance.

## Keys, ranking and rounding

- **Key (frozen for F9):** `<type>:<measure>:<tracks>[:<region>]`. `<tracks>` is the tracks' `lom_id`s, ascending, joined by `+`. `<region>` is the region label, and only band findings have it. For example: `masking:band_overlap:11+14:63`, `stereo:width:3`, `reference_delta:energy_db:3:4000`. A key never holds a value or a severity, so a fault that grows or shrinks keeps its key. Keys are unique within a report.
- **Ranking:** by full-precision severity, highest first, with ties broken by key ascending. Ids are `f1…fn` in that order.
- **Cap:** the default report keeps the top 12 findings. `--detail full` keeps up to 50 (the schema's limit), so a finding has the same id in both views.
- **Rounding:** only at the report boundary. dB, LU and LUFS round to 0.01, ratios and severity to 0.001, and Hz edges to 0.1. `value` and the comparison value round first and `delta` is their rounded difference, so `value − compare_to.value = delta` holds in the report.

## Size budget

The default report for 16 tracks plus master, with a reference and a full list of 12 findings, is at most 12 KB of compact JSON (§4.1). `analyzer/tests/faults/test_budget.py` builds that set from the fault suite's sources and checks it, with masking on so the list fills with the largest findings (two tracks and a band each). In F5 it came to 10,215 bytes. The default report stays small because it leaves out band energies and caps the findings. `--detail full` (F6's `get_report(detail=full)`) has no budget.
