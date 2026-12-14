# Probe → analyzer protocol, v0

**Status:** v0, frame version 1. Spec for `docs/IMPLEMENTATION.md` §4.2.<br>
**Implementations:** `probe/src/Protocol.h` (C++), `analyzer/src/mixcompanion/contracts/probe_frame.py` (Python).<br>
**Fixtures:** `schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/`, written by `tools/gen_probe_fixtures.py`.

---

## Stream

A probe and the analyzer exchange one byte stream in each direction. The stream is a sequence of frames. The transport (loopback TCP, a Unix socket or a named pipe) is chosen in F3 (§6 question 4); nothing here depends on it.

*Update, Dec 13, 2026 (F3):* the transport is loopback TCP on `127.0.0.1`, port 47800 by default.

- **Who connects:** the analyzer listens and each probe connects as a client, so probes can be added or reloaded at any time. A probe reconnects with backoff when the connection drops, and disarms itself until it is armed again.
- **Port:** the analyzer takes `--port` and the probe reads `MC_PROBE_PORT`.
- **Options:** both ends set `TCP_NODELAY`.
- **Why not shared memory or pipes:** TCP works the same on macOS and Windows. In Live, 8 stereo probes at 48 kHz with a 128-sample buffer streamed for 60 s with no drops or gaps, at about 3.1 MB/s.

Every multi-byte field is **little-endian**. Floats are IEEE 754 (`f32` binary32, `f64` binary64) and are copied bit for bit, so NaN payloads, infinities, signed zeros and denormals survive.

## Frame

Each frame is a `u32` length prefix, then `length` bytes:

| Offset | Size | Field | Rule |
| --- | --- | --- | --- |
| 0 | 4 | `length` | Bytes after this field. At least 8, at most 16 777 216 (16 MiB). |
| 4 | 4 | `magic` | ASCII `MCPF` (`4D 43 50 46`). |
| 8 | 2 | `version` | `u16`, 1. |
| 10 | 1 | `frame_type` | `u8`: 1 JSON, 2 audio. 3 is reserved for feature frames (F11). |
| 11 | 1 | `flags` | `u8`, reserved, 0. |
| 12 | … | body | Depends on `frame_type`. |

Offsets count from the start of the length prefix.

### JSON frame (type 1)

The body is a UTF-8 JSON document, at least 1 byte, with no terminator. Its length is `length − 8`. The document must validate against `probe-message.schema.json` (probe → analyzer) or `analyzer-message.schema.json` (analyzer → probe) in this folder. The frame decoder doesn't parse it; the message layer does.

### Audio frame (type 2)

| Offset | Size | Field | Rule |
| --- | --- | --- | --- |
| 12 | 8 | `sequence` | `u64`. Counts frames from 0 since `arm`. A gap means frames were lost. |
| 20 | 8 | `time_in_samples` | `i64`. Host play-head position of the first sample, as the host reports it. Negative during pre-roll. |
| 28 | 8 | `ppq_position` | `f64`. Play-head position in quarter notes. |
| 36 | 8 | `tempo` | `f64`. Tempo in BPM, as the host reports it. |
| 44 | 4 | `frame_count` | `u32`. Samples per channel, at least 1. |
| 48 | 2 | `channel_count` | `u16`. 1 to 32. |
| 50 | 1 | `is_playing` | `u8`. 0 or 1. |
| 51 | 1 | `reserved` | `u8`, 0. |
| 52 | … | samples | `frame_count × channel_count` interleaved `f32`. |

`length` must equal `48 + 4 × frame_count × channel_count`, computed in 64 bits. Counted from the byte after the length prefix, the samples start at offset 48, an 8-byte boundary. Readers still copy samples out rather than cast the buffer, so alignment never matters for correctness.

The sample rate isn't in the frame. It's in the handshake.

*Update, Dec 13, 2026 (F3):* Live 11 derives `time_in_samples` from `ppq_position` at the current tempo, so it jumps when the tempo changes while the audio has no break. Receivers shouldn't treat it as a continuous timeline. The F3 receiver anchors on it once and places blocks end to end by `frame_count`, and finds loop wraps from `ppq_position`.

## Decode errors

A decoder checks in this order and reports the first error it finds. The names are the codes the fixtures use.

| Code | When |
| --- | --- |
| `truncated` | The buffer ends before the length prefix or before the `length` bytes it announces. |
| `bad_length` | `length` is below 8 or above 16 MiB, a JSON frame has an empty body, or an audio frame's `length` doesn't match its counts (or is too short for the audio header). |
| `bad_magic` | `magic` isn't `MCPF`. |
| `unsupported_version` | `version` isn't 1. |
| `unknown_frame_type` | `frame_type` isn't 1 or 2. Type 3 is rejected until F11 defines it. |
| `reserved_bits_set` | `flags` isn't 0, or an audio frame's `reserved` isn't 0, or its `is_playing` is above 1. |
| `bad_frame_count` | An audio frame's `frame_count` is 0. |
| `bad_channel_count` | An audio frame's `channel_count` is 0 or above 32. |

`length` is range-checked before the rest of the frame is waited for, so a corrupt prefix can't make a reader buffer 4 GiB. After the common header, an audio frame is checked in this order: `length` covers the 40-byte audio header (`bad_length`), the reserved bits, `frame_count`, `channel_count`, and finally `length` against the counts (`bad_length`).

## Messages

JSON messages carry `schema_version` (0.x.y) and a `type`:

- **Probe → analyzer:** `handshake` (first frame after connecting, and again whenever the probe's identity or stream format changes), `pong`, `heartbeat`.
- **Analyzer → probe:** `arm`, `disarm`, `ping`, `reassign_id`.

Added in 0.2.0 (F3, goals.md Decision 3):

- `handshake.probe_tag`: the instance UUID's last 20 bits, which the probe also shows as its "Probe ID" parameter so the companion can match probes to tracks. The parameter is automatable so Live 11 lists it (from probe 0.1.1, F7). The probe puts its value back if a host writes it (`docs/IMPLEMENTATION.md` §6 Q1).
- `reassign_id`: tells a probe to make a new instance UUID and tag and send a fresh handshake. The analyzer sends it to the second probe that connects with a UUID already in use, as happens when a probe is duplicated.

The probe streams audio frames only while armed. `heartbeat` reports the drop counter (frames lost to ring buffer overflow since `arm`), which the analyzer surfaces in the report's `capture` meta along with sequence gaps.

## Versioning

`version` in the frame header changes only for a layout change, with a new `schemas/probe-protocol/v<n>/` folder. JSON messages follow the semver rule of the other contracts (§4).
