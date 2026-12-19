# mixcompanion analyzer

Python analyzer and MCP service for the AI Mixing Companion. Python 3.12+, managed with [uv](https://docs.astral.sh/uv/).

## Build and test

Run from `analyzer/`:

```sh
uv sync                    # create .venv and install dev tools
uv run pytest              # tests, fails under 50% coverage
uv run ruff check          # lint
uv run ruff format --check # formatting
uv run pyright             # type check (strict)
```

The golden tests in `tests/golden/` check every measurement against [generated audio](../tests/golden/README.md). The timing check is opt-in: `MIXCOMPANION_TIMING=1 uv run pytest`.

## Analyze audio files

`uv sync` installs the `mixcompanion` command. `analyze` measures audio files into a [mix report](../schemas/mix-report/v0/mix-report.schema.json), with no Live session needed:

```sh
uv run mixcompanion analyze FILE... [--snapshot PATH | --tempo BPM] [--master FILE]
                                    [--reference FILE] [--goal TEXT] [--detail {summary,full}]
                                    [--out PATH] [--snapshot-out PATH]
```

For example, from the repo root:

```sh
uv run --project analyzer mixcompanion analyze tests/golden/audio/*.wav --out report.json
```

| Option | Meaning |
| --- | --- |
| `FILE...` | The tracks to measure: WAV, AIFF or FLAC, mono or stereo, all at one sample rate. Files of different lengths are cut to the shortest. |
| `--snapshot PATH` | A Live snapshot to match the files to by track name. Without it, the analyzer makes one track per file. |
| `--tempo BPM` | The tempo when there's no snapshot (default 120). Not allowed with `--snapshot`. |
| `--master FILE` | The master (mix) file. Without it, the mix is the tracks summed. |
| `--reference FILE` | A reference mix to compare against: WAV, AIFF or FLAC, at any sample rate and length. It's loudness-matched to the mix before the tonal comparison. |
| `--goal TEXT` | The mix goal, stored in the report as given. |
| `--detail full` | Also add each track's short-term loudness series, its 31 band energies and ten region energies, and up to 50 findings instead of 12. The default is `summary`. |
| `--out PATH` | Write the report here instead of stdout. |
| `--snapshot-out PATH` | Write the snapshot that was used, so a later run can pass it to `--snapshot`. |

The report is printed as indented JSON. Warnings (such as files cut by more than 10 ms) and errors go to stderr. Every measurement, relation and rule is marked `placeholder`. `findings` holds the ranked findings: what each rule checks, the key format and the size budget are in [docs/findings.md](../docs/findings.md). A reference with no measurable loudness (or a silent mix) gets a warning and no reference comparison.

| Exit status | Meaning |
| --- | --- |
| 0 | The report was written. |
| 1 | The files, snapshot or reference couldn't be analyzed: a file is missing or unreadable, has more than two channels, or has a different sample rate, or a file matches no snapshot track. |
| 2 | Usage error, such as a missing file argument or `--tempo` with `--snapshot`. |

What each measurement computes, and how files map to tracks, is in [docs/measurements.md](../docs/measurements.md).

## MCP service (F6)

`serve` runs the MCP service as a daemon, and `mcp` is the stdio shim that Claude Desktop launches. Connecting a client, the tools, the prompt and the validator are covered in [docs/mcp.md](../docs/mcp.md).

```sh
uv run mixcompanion serve [--port N] [--home PATH]
uv run mixcompanion mcp [--port N] [--home PATH]
```

| Option | Meaning |
| --- | --- |
| `--port N` | `serve`: the port on 127.0.0.1, default 47801, or 0 for any free port. `mcp`: the port for a daemon it starts. It finds a running daemon on any port. |
| `--home PATH` | Where reports and the daemon's lock file live. Default `$MIXCOMPANION_HOME`, or `~/.mixcompanion`. |

- **`serve`** runs until it's stopped. It exits 1 if a daemon is already running for that home, or the port is taken.
- **`mcp`** forwards MCP over stdin and stdout to the daemon for that home, and starts one, detached, if none is running.

## Capture (F3)

`mixcompanion-capture` records every connected probe to aligned WAVs, so a track's loop can be captured without exporting stems. It never controls Live's transport.

1. Put an MC Probe last on each track to capture (see [probe/README.md](../probe/README.md#install)).
2. Start the receiver from `analyzer/`. It listens on `127.0.0.1:47800`:

   ```sh
   uv run mixcompanion-capture --out ../captures/<run>
   ```

3. Press play in Live. The receiver waits for the first probe, then until no new probe has connected for 2 seconds, and arms them all.
4. **Loop mode (the default).** It records one full loop pass, from the first loop wrap to the next, then disarms the probes and writes the files. A wrap is when `ppq_position` goes backwards.
5. **Span mode.** With the loop off, `--seconds N` records N seconds after playback starts.

| Option | Meaning |
| --- | --- |
| `--out DIR` | Where the WAVs and `capture.json` go. Required. |
| `--port N` | Listening port, default 47800. Probes read the same port from `MC_PROBE_PORT`. |
| `--probes N` | Wait for exactly N probes instead of waiting for them to settle. |
| `--seconds N` | Record N seconds instead of a loop pass. |
| `--offset ID=SAMPLES` | Latency to remove from a probe, in samples. Repeat it for more probes. |
| `--timeout N` | Give up after N seconds, default 600. |

It exits 1 on a timeout, a sample-rate mismatch between probes, or a capture shorter than 1 second.

**Alignment.** A capture covers only the song range every probe played. Each probe's pass is anchored at the host position of its first block, and later blocks are placed end to end. It re-anchors only after a stop or lost frames, and fills what was lost with silence. Live 11's `time_in_samples` jumps when the tempo changes, so under tempo automation song positions are counted samples from the anchor, not Live's (F3 goals.md Decision 7).

**Latency.** Live doesn't move a probe's play head for latency-adding devices before it on its track, so such a probe hears its track late by the sum of their latencies. Pass that sum with `--offset`. The Live API reports each device's `latency_in_samples`, and F7's companion device will supply the offsets automatically.

### Output

One 32-bit float WAV per probe, named `<probe_instance_id>.wav`, at the probe's sample rate and channel count, so the samples are bit-exact. Next to them is `capture.json`:

```json
{
  "format": "mixcompanion-capture", "version": 1,
  "mode": "loop", "sample_rate": 48000.0, "start_sample": 0, "length": 384000,
  "probes": [{
    "probe_instance_id": "<uuid>", "probe_tag": 959460, "file": "<uuid>.wav",
    "channel_count": 2, "sample_rate": 48000.0, "start_sample": 0, "length": 384000,
    "latency_offset": 0,
    "gaps": [], "sequence_gaps": [], "dropped_frames": 0,
    "tempo": {"min": 120.0, "max": 120.0}
  }]
}
```

- `start_sample` and `length`: the song position of the first sample and the length, the same for every probe.
- `probe_tag`: the instance UUID's last 20 bits, or `null` from a probe older than protocol 0.2.0.
- `latency_offset`: the `--offset` applied.
- `gaps`: song ranges filled with silence.
- `sequence_gaps` and `dropped_frames`: frames lost in transport and in the probe's ring. All three are empty or 0 in a clean capture.
- `tempo`: the lowest and highest tempo the probe reported.

### Measuring alignment

`tools/measure_alignment.py` cross-correlates two probes' WAVs from a capture, to sub-sample precision. A positive offset means probe B is late against probe A. It exits 0 within the tolerance (±1 sample by default), 1 outside it and 2 for bad input.

```sh
uv run ../tools/measure_alignment.py ../captures/<run>/capture.json --a <id> --b <id> [--tolerance N]
```

The F3 click test that uses it is in [probe/README.md](../probe/README.md#click-test-set-f3-in-live-spike).
