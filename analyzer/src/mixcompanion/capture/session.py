"""One probe connection's state (F3; goals REQ-6).

:class:`ProbeSession` is a state machine with no I/O. The server feeds it every decoded frame; it
checks the message order, parses JSON against the probe-protocol contracts, and keeps the
bookkeeping a capture needs: the handshake, the blocks received while armed, sequence gaps, the
probe's drop counter and loop-wrap progress.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from pydantic import ValidationError

from mixcompanion.capture.align import Block, ProbeCapture
from mixcompanion.contracts.generated.probe_protocol.v0.handshake_schema import HandshakeMessage
from mixcompanion.contracts.generated.probe_protocol.v0.heartbeat_schema import HeartbeatMessage
from mixcompanion.contracts.generated.probe_protocol.v0.pong_schema import PongMessage
from mixcompanion.contracts.generated.probe_protocol.v0.probe_message_schema import ProbeMessage
from mixcompanion.contracts.probe_frame import AudioFrame, Frame

ProbeMessageModel = HandshakeMessage | PongMessage | HeartbeatMessage

PROTOCOL_ERROR_CODES = ("handshake_required", "invalid_message", "channel_mismatch")


class ProtocolError(ValueError):
    """A probe broke the message rules. ``code`` is one of :data:`PROTOCOL_ERROR_CODES`."""

    def __init__(self, code: str, detail: str = "") -> None:
        super().__init__(f"{code}: {detail}" if detail else code)
        self.code = code


@dataclass(frozen=True)
class SequenceGap:
    """Audio frames ``expected .. received - 1`` never arrived."""

    expected: int
    received: int


@dataclass(frozen=True)
class ProbeStats:
    """Per-probe capture bookkeeping for the sidecar."""

    probe_tag: int | None
    dropped_frames: int
    sequence_gaps: list[SequenceGap]


class ProbeSession:
    """The state of one probe connection."""

    def __init__(self) -> None:
        self.handshake: HandshakeMessage | None = None
        self.connected = True
        self.armed = False
        self.heartbeats = 0
        self.ignored_frames = 0
        self.last_pong: int | None = None
        self._reset_capture()

    @property
    def probe_id(self) -> str | None:
        """The probe's instance UUID, once it has handshaken."""
        return None if self.handshake is None else str(self.handshake.probe_instance_id)

    def arm(self) -> None:
        """Starts a new capture. The probe restarts its sequence and drop counter at arm."""
        self.armed = True
        self._reset_capture()

    def disarm(self) -> None:
        """Stops recording. Audio that arrives afterwards is ignored."""
        self.armed = False

    def on_frame(self, frame: Frame) -> ProbeMessageModel | None:
        """Applies one frame. Returns the parsed message for JSON frames, None for audio.

        Raises ProtocolError when the frame breaks the message rules.
        """
        if isinstance(frame, AudioFrame):
            self._on_audio(frame)
            return None
        try:
            message = ProbeMessage.model_validate_json(frame.payload).root
        except ValidationError as error:
            raise ProtocolError("invalid_message", str(error)) from error
        if isinstance(message, HandshakeMessage):
            self.handshake = message
        elif self.handshake is None:
            raise ProtocolError("handshake_required", f"got {message.type} first")
        elif isinstance(message, HeartbeatMessage):
            self.heartbeats += 1
            self.dropped_frames = message.dropped_frames
        else:
            self.last_pong = message.nonce
        return message

    def capture(self) -> ProbeCapture:
        """What the probe sent since the last arm, for the aligner."""
        handshake = self._require_handshake()
        return ProbeCapture(
            sample_rate=handshake.sample_rate,
            channel_count=handshake.channel_count,
            blocks=self.blocks,
        )

    def stats(self) -> ProbeStats:
        """Bookkeeping since the last arm, for the sidecar."""
        handshake = self._require_handshake()
        return ProbeStats(
            probe_tag=handshake.probe_tag,
            dropped_frames=self.dropped_frames,
            sequence_gaps=list(self.sequence_gaps),
        )

    def _reset_capture(self) -> None:
        self.blocks: list[Block] = []
        self.sequence_gaps: list[SequenceGap] = []
        self.dropped_frames = 0
        self.wraps = 0
        self.first_playing_time: int | None = None
        self.playing_end: int | None = None
        self.playing_ppq: float | None = None
        self._next_sequence: int = 0

    def _require_handshake(self) -> HandshakeMessage:
        if self.handshake is None:
            raise ProtocolError("handshake_required")
        return self.handshake

    def _on_audio(self, frame: AudioFrame) -> None:
        handshake = self._require_handshake()
        if frame.channel_count != handshake.channel_count:
            raise ProtocolError(
                "channel_mismatch",
                f"frame has {frame.channel_count}, handshake {handshake.channel_count}",
            )
        if not self.armed:
            self.ignored_frames += 1
            return
        if frame.sequence != self._next_sequence:
            self.sequence_gaps.append(SequenceGap(self._next_sequence, frame.sequence))
        self._next_sequence = frame.sequence + 1

        samples = np.frombuffer(frame.samples, dtype="<f4").reshape(-1, frame.channel_count)
        block = Block(
            sequence=frame.sequence,
            time_in_samples=frame.time_in_samples,
            ppq_position=frame.ppq_position,
            is_playing=frame.is_playing,
            tempo=frame.tempo,
            samples=samples.astype(np.float32, copy=False),
        )
        self.blocks.append(block)
        if block.is_playing:
            # A wrap is the beat position going back. time_in_samples also goes back when the
            # tempo rises in Live 11, so it can't be used (see align.py).
            if self.playing_ppq is not None and block.ppq_position < self.playing_ppq:
                self.wraps += 1
            self.playing_ppq = block.ppq_position
            if self.first_playing_time is None:
                self.first_playing_time = block.time_in_samples
            self.playing_end = block.end
