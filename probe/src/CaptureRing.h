#pragma once

// Lock-free single-producer, single-consumer ring that carries each captured host block (its
// play-head stamp and samples) from the audio thread to the sender thread (F3 REQ-1).
//
// - The audio thread is the only producer (tryPush). The sender thread is the only consumer
//   (tryPop, resetDropCount).
// - prepare() allocates and must not run while either thread uses the ring.
// - tryPush never blocks and never allocates. When a block doesn't fit, it's dropped and counted.
//
// No JUCE dependency, so it is tested without the plug-in build.

#include <atomic>
#include <cstddef>
#include <cstdint>
#include <vector>

namespace mc
{

/** Play-head stamp for one captured block. Mirrors the audio frame header in PROTOCOL.md. */
struct BlockStamp
{
    std::uint64_t sequence = 0;     ///< Blocks since arm, counting dropped ones.
    std::int64_t timeInSamples = 0; ///< Host play-head position of the first sample.
    double ppqPosition = 0.0;       ///< Play-head position in quarter notes.
    double tempo = 0.0;             ///< Tempo in BPM.
    std::uint32_t frameCount = 0;   ///< Samples per channel.
    std::uint16_t channelCount = 0; ///< Channels in the block.
    bool isPlaying = false;         ///< Whether the host transport was playing.
};

class CaptureRing
{
public:
    /** Minimum audio the ring holds at the maximum block size. */
    static constexpr double kMinSeconds = 2.0;

    /** Sizes the ring for at least kMinSeconds of maxBlockFrames-sized blocks. Allocates, so
        call it off the audio thread while no thread uses the ring. Empties the ring and resets
        the drop counter. */
    void prepare (double sampleRate, std::uint32_t maxBlockFrames, std::uint16_t channels);

    /** Producer only. Copies one block of planar samples (channelData[ch][frame]) into the
        ring. Returns false and counts a drop when the ring is unprepared, the ring is full, or
        the stamp's frameCount is 0, above maxBlockFrames(), or its channelCount doesn't match. */
    bool tryPush (const BlockStamp& stamp, const float* const* channelData) noexcept;

    /** Consumer only. Copies the oldest block out, its samples interleaved. Returns false and
        consumes nothing when the ring is empty or capacitySamples is below the block's
        frameCount × channelCount. */
    bool tryPop (BlockStamp& stamp, float* interleaved, std::size_t capacitySamples) noexcept;

    /** Blocks dropped since prepare() or resetDropCount(). Any thread. */
    std::uint64_t dropCount() const noexcept;

    /** Sets the drop counter to 0. Any thread. */
    void resetDropCount() noexcept;

    std::uint32_t maxBlockFrames() const noexcept;
    std::uint16_t channelCount() const noexcept;
    std::size_t capacityBytes() const noexcept;
};

// TDD RED stubs: replaced by the implementation in GREEN.
inline void CaptureRing::prepare (double, std::uint32_t, std::uint16_t) {}
inline bool CaptureRing::tryPush (const BlockStamp&, const float* const*) noexcept { return false; }
inline bool CaptureRing::tryPop (BlockStamp&, float*, std::size_t) noexcept { return false; }
inline std::uint64_t CaptureRing::dropCount() const noexcept { return 0; }
inline void CaptureRing::resetDropCount() noexcept {}
inline std::uint32_t CaptureRing::maxBlockFrames() const noexcept { return 0; }
inline std::uint16_t CaptureRing::channelCount() const noexcept { return 0; }
inline std::size_t CaptureRing::capacityBytes() const noexcept { return 0; }

} // namespace mc
