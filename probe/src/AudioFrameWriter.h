#pragma once

// Turns capture ring blocks into PROTOCOL.md audio frames for the sender thread (F3 REQ-3,
// goals.md Decision 4: one frame per host block).
//
// No JUCE dependency, so it is tested without the plug-in build. Consumer side only: call it from
// the ring's one consumer thread.

#include "CaptureRing.h"
#include "Protocol.h"

#include <cstddef>
#include <cstdint>
#include <span>
#include <vector>

namespace mc
{

class AudioFrameWriter
{
public:
    /** Sizes the buffers for blocks of up to maxBlockFrames × channels. Allocates, so never call
        it on the audio thread. */
    void prepare (std::uint32_t maxBlockFrames, std::uint16_t channels);

    /** Pops the oldest block from the ring and encodes it as one audio frame. Returns the frame's
        bytes, valid until the next call, or an empty span when the ring is empty. */
    std::span<const std::uint8_t> next (CaptureRing& ring) noexcept;

    /** The stamp of the block the last successful next() encoded. */
    const BlockStamp& lastStamp() const noexcept { return lastStamp_; }

private:
    std::vector<float> samples_;
    std::vector<std::uint8_t> frame_;
    BlockStamp lastStamp_{};
};

inline void AudioFrameWriter::prepare (std::uint32_t maxBlockFrames, std::uint16_t channels)
{
    samples_.assign (static_cast<std::size_t> (maxBlockFrames) * channels, 0.0f);
    frame_.assign (protocol::audioFrameSize (maxBlockFrames, channels), 0);
}

inline std::span<const std::uint8_t> AudioFrameWriter::next (CaptureRing& ring) noexcept
{
    BlockStamp stamp;
    if (! ring.tryPop (stamp, samples_.data(), samples_.size()))
        return {};

    protocol::AudioHeader header;
    header.sequence = stamp.sequence;
    header.timeInSamples = stamp.timeInSamples;
    header.ppqPosition = stamp.ppqPosition;
    header.tempo = stamp.tempo;
    header.frameCount = stamp.frameCount;
    header.channelCount = stamp.channelCount;
    header.isPlaying = stamp.isPlaying;

    // 0 only if the block can't be a frame (more than 32 channels); it's dropped.
    const auto size =
        protocol::encodeAudioFrame (header, samples_.data(), frame_.data(), frame_.size());
    if (size == 0)
        return {};

    lastStamp_ = stamp;
    return { frame_.data(), size };
}

} // namespace mc
