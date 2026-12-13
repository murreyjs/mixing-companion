"""One probe's connection state (F3 Phase 3, capture/session.py). No sockets."""

from __future__ import annotations

import numpy as np
import pytest
from fake_probe import SCHEMA_VERSION, audio_frame, handshake, json_frame, song_signal

from mixcompanion.capture.align import Block
from mixcompanion.capture.session import ProbeSession, ProtocolError, SequenceGap
from mixcompanion.contracts.generated.probe_protocol.v0.handshake_schema import HandshakeMessage
from mixcompanion.contracts.generated.probe_protocol.v0.heartbeat_schema import HeartbeatMessage
from mixcompanion.contracts.probe_frame import JsonFrame

PROBE_ID = "6f9619ff-8b86-4011-b42d-00c04fc964ff"


def _audio(sequence: int, time_in_samples: int, frames: int = 64, *, playing: bool = True):
    return audio_frame(
        sequence, time_in_samples, song_signal(time_in_samples, frames, 2), is_playing=playing
    )


def _session(*, armed: bool = True) -> ProbeSession:
    session = ProbeSession()
    session.on_frame(json_frame(handshake(PROBE_ID, probe_tag=0x4FF)))
    if armed:
        session.arm()
    return session


def _heartbeat(dropped: int) -> JsonFrame:
    return json_frame(
        {
            "schema_version": SCHEMA_VERSION,
            "type": "heartbeat",
            "armed": True,
            "dropped_frames": dropped,
        }
    )


def test_handshake_is_parsed_and_returned() -> None:
    session = ProbeSession()
    message = session.on_frame(json_frame(handshake(PROBE_ID, sample_rate=44100.0)))
    assert isinstance(message, HandshakeMessage)
    assert session.handshake == message
    assert session.probe_id == PROBE_ID
    assert not session.armed


def test_audio_before_handshake_is_refused() -> None:
    with pytest.raises(ProtocolError) as error:
        ProbeSession().on_frame(_audio(0, 0))
    assert error.value.code == "handshake_required"


def test_other_message_before_handshake_is_refused() -> None:
    with pytest.raises(ProtocolError) as error:
        ProbeSession().on_frame(_heartbeat(0))
    assert error.value.code == "handshake_required"


@pytest.mark.parametrize(
    "payload",
    [
        b"not json",
        b'{"schema_version": "0.2.0", "type": "arm", "mode": "raw"}',  # analyzer-to-probe
        b'{"schema_version": "0.2.0", "type": "handshake"}',  # missing fields
    ],
)
def test_invalid_messages_are_refused(payload: bytes) -> None:
    with pytest.raises(ProtocolError) as error:
        ProbeSession().on_frame(JsonFrame(payload=payload))
    assert error.value.code == "invalid_message"


def test_audio_while_disarmed_is_ignored_and_counted() -> None:
    session = _session(armed=False)
    assert session.on_frame(_audio(0, 0)) is None
    assert session.blocks == []
    assert session.ignored_frames == 1


def test_armed_audio_becomes_blocks() -> None:
    session = _session()
    session.on_frame(_audio(0, 1000, 64))
    session.on_frame(_audio(1, 1064, 32))
    assert [(b.sequence, b.time_in_samples, b.frame_count) for b in session.blocks] == [
        (0, 1000, 64),
        (1, 1064, 32),
    ]
    block = session.blocks[0]
    assert isinstance(block, Block)
    assert block.samples.dtype == np.float32
    assert block.samples.shape == (64, 2)
    assert np.array_equal(block.samples, song_signal(1000, 64, 2))
    assert block.tempo == 120.0
    assert block.is_playing


def test_audio_with_the_wrong_channel_count_is_refused() -> None:
    session = _session()
    frame = audio_frame(0, 0, song_signal(0, 64, 1))
    with pytest.raises(ProtocolError) as error:
        session.on_frame(frame)
    assert error.value.code == "channel_mismatch"


def test_sequence_gaps_are_recorded() -> None:
    session = _session()
    for sequence in (0, 1, 4, 5, 9):
        session.on_frame(_audio(sequence, sequence * 64))
    assert session.sequence_gaps == [SequenceGap(2, 4), SequenceGap(6, 9)]


def test_heartbeat_updates_drop_bookkeeping() -> None:
    session = _session()
    message = session.on_frame(_heartbeat(3))
    assert isinstance(message, HeartbeatMessage)
    session.on_frame(_heartbeat(5))
    assert session.heartbeats == 2
    assert session.dropped_frames == 5


def test_arm_resets_the_capture() -> None:
    session = _session()
    session.on_frame(_audio(0, 0))
    session.on_frame(_audio(3, 192))
    session.on_frame(_heartbeat(2))
    session.disarm()
    assert not session.armed
    session.arm()
    assert session.armed
    assert session.blocks == []
    assert session.sequence_gaps == []
    assert session.dropped_frames == 0
    session.on_frame(_audio(0, 0))
    assert session.sequence_gaps == []


def test_playing_progress_and_wraps_are_tracked() -> None:
    session = _session()
    session.on_frame(_audio(0, 0, playing=False))
    assert session.first_playing_time is None
    session.on_frame(_audio(1, 500, 100))
    session.on_frame(_audio(2, 600, 100))
    assert session.first_playing_time == 500
    assert session.playing_end == 700
    assert session.wraps == 0
    session.on_frame(_audio(3, 100, 100))  # loop wrap: time went backwards while playing
    assert session.wraps == 1
    assert session.playing_end == 200
    session.on_frame(_audio(4, 50, 100, playing=False))  # stopped blocks never count as wraps
    assert session.wraps == 1


def test_a_tempo_increase_is_not_counted_as_a_wrap() -> None:
    # Live 11 reports time_in_samples from the beat position at the current tempo, so a tempo
    # increase moves it backwards while the beat position keeps going forwards.
    session = _session()
    frames = 100
    session.on_frame(audio_frame(0, 48000, song_signal(0, frames, 2), tempo=90.0, ppq=1.5))
    session.on_frame(audio_frame(1, 36100, song_signal(100, frames, 2), tempo=120.0, ppq=1.504))
    assert session.wraps == 0
    session.on_frame(audio_frame(2, 0, song_signal(200, frames, 2), tempo=120.0, ppq=0.0))
    assert session.wraps == 1


def test_blocks_carry_the_beat_position() -> None:
    session = _session()
    session.on_frame(audio_frame(0, 4800, song_signal(0, 64, 2), ppq=0.25))
    assert session.blocks[0].ppq_position == 0.25


def test_a_new_handshake_replaces_the_identity() -> None:
    session = _session()
    other = "0b8f5e8c-2f4e-4c55-9a4f-3f0d0e6b9a11"
    session.on_frame(json_frame(handshake(other)))
    assert session.probe_id == other


def test_capture_and_stats_describe_the_recording() -> None:
    session = _session()
    session.on_frame(_audio(0, 0))
    session.on_frame(_audio(2, 128))
    session.on_frame(_heartbeat(1))
    capture = session.capture()
    assert capture.sample_rate == 48000.0
    assert capture.channel_count == 2
    assert capture.blocks == session.blocks
    stats = session.stats()
    assert stats.probe_tag == 0x4FF
    assert stats.dropped_frames == 1
    assert stats.sequence_gaps == [SequenceGap(1, 2)]


def test_capture_needs_a_handshake() -> None:
    with pytest.raises(ProtocolError) as error:
        ProbeSession().capture()
    assert error.value.code == "handshake_required"
