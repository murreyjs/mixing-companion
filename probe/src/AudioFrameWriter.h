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

// TDD RED stubs: replaced by the implementation in GREEN.
inline void AudioFrameWriter::prepare (std::uint32_t, std::uint16_t) {}
// NOLINTNEXTLINE(readability-convert-member-functions-to-static): RED stub
inline std::span<const std::uint8_t> AudioFrameWriter::next (CaptureRing&) noexcept { return {}; }

} // namespace mc
