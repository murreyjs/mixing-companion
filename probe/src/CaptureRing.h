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

#include <algorithm>
#include <atomic>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <cstring>
#include <type_traits>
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

    /** True when no block is waiting to be popped. Any thread; from a thread other than the
        consumer, the answer can be stale by the time it returns. */
    bool isEmpty() const noexcept;

    /** Blocks dropped since prepare() or resetDropCount(). Any thread. */
    std::uint64_t dropCount() const noexcept;

    /** Sets the drop counter to 0. Any thread. */
    void resetDropCount() noexcept;

    std::uint32_t maxBlockFrames() const noexcept { return maxBlockFrames_; }
    std::uint16_t channelCount() const noexcept { return channels_; }
    std::size_t capacityBytes() const noexcept { return buffer_.size(); }

private:
    // Each record is the raw BlockStamp, then each channel's samples in turn (planar), so the
    // audio thread does one copy per channel. tryPop interleaves on the consumer side.
    static std::size_t recordBytes (std::uint32_t frames, std::uint16_t channels) noexcept
    {
        return sizeof (BlockStamp) + static_cast<std::size_t> (frames) * channels * sizeof (float);
    }

    // Copies to or from the byte at stream position `pos`, wrapping at the end of the buffer.
    void write (std::uint64_t pos, const void* src, std::size_t bytes) noexcept
    {
        const auto offset = static_cast<std::size_t> (pos % buffer_.size());
        const auto first = std::min (bytes, buffer_.size() - offset);
        std::memcpy (buffer_.data() + offset, src, first);
        std::memcpy (buffer_.data(), static_cast<const unsigned char*> (src) + first,
                     bytes - first);
    }

    void read (std::uint64_t pos, void* dst, std::size_t bytes) const noexcept
    {
        const auto offset = static_cast<std::size_t> (pos % buffer_.size());
        const auto first = std::min (bytes, buffer_.size() - offset);
        std::memcpy (dst, buffer_.data() + offset, first);
        std::memcpy (static_cast<unsigned char*> (dst) + first, buffer_.data(), bytes - first);
    }

    void countDrop() noexcept { drops_.fetch_add (1, std::memory_order_relaxed); }

    std::vector<unsigned char> buffer_;
    std::vector<float> scratch_; // consumer only: one channel of the largest block
    std::uint32_t maxBlockFrames_ = 0;
    std::uint16_t channels_ = 0;

    // Stream positions in bytes. They only grow, so head − tail is the bytes in use. head is
    // written only by the producer and tail only by the consumer; release/acquire on them
    // publishes the record bytes between the threads.
    std::atomic<std::uint64_t> head_{ 0 };
    std::atomic<std::uint64_t> tail_{ 0 };
    std::atomic<std::uint64_t> drops_{ 0 };
};

static_assert (std::is_trivially_copyable_v<BlockStamp>, "BlockStamp is copied as raw bytes");
static_assert (std::atomic<std::uint64_t>::is_always_lock_free, "the ring must be lock-free");

inline void CaptureRing::prepare (double sampleRate, std::uint32_t maxBlockFrames,
                                  std::uint16_t channels)
{
    buffer_.clear();
    scratch_.clear();
    maxBlockFrames_ = 0;
    channels_ = 0;
    head_.store (0, std::memory_order_relaxed);
    tail_.store (0, std::memory_order_relaxed);
    drops_.store (0, std::memory_order_relaxed);

    if (sampleRate <= 0.0 || maxBlockFrames == 0 || channels == 0)
        return;

    const auto blocks = std::max<std::size_t> (
        4, static_cast<std::size_t> (std::ceil (kMinSeconds * sampleRate / maxBlockFrames)));

    buffer_.assign (blocks * recordBytes (maxBlockFrames, channels), 0);
    scratch_.assign (maxBlockFrames, 0.0f);
    maxBlockFrames_ = maxBlockFrames;
    channels_ = channels;
}

inline bool CaptureRing::tryPush (const BlockStamp& stamp, const float* const* channelData) noexcept
{
    if (buffer_.empty() || stamp.frameCount == 0 || stamp.frameCount > maxBlockFrames_
        || stamp.channelCount != channels_)
    {
        countDrop();
        return false;
    }

    const auto needed = recordBytes (stamp.frameCount, stamp.channelCount);
    const auto head = head_.load (std::memory_order_relaxed);
    const auto tail = tail_.load (std::memory_order_acquire);

    if (buffer_.size() - static_cast<std::size_t> (head - tail) < needed)
    {
        countDrop();
        return false;
    }

    write (head, &stamp, sizeof (BlockStamp));

    auto pos = head + sizeof (BlockStamp);
    const auto channelBytes = static_cast<std::size_t> (stamp.frameCount) * sizeof (float);

    for (std::uint16_t ch = 0; ch < stamp.channelCount; ++ch, pos += channelBytes)
        write (pos, channelData[ch], channelBytes);

    head_.store (head + needed, std::memory_order_release);
    return true;
}

inline bool CaptureRing::tryPop (BlockStamp& stamp, float* interleaved,
                                 std::size_t capacitySamples) noexcept
{
    if (buffer_.empty())
        return false;

    const auto tail = tail_.load (std::memory_order_relaxed);
    const auto head = head_.load (std::memory_order_acquire);

    if (head == tail)
        return false;

    BlockStamp header;
    read (tail, &header, sizeof (BlockStamp));

    const auto frames = static_cast<std::size_t> (header.frameCount);
    const auto channels = static_cast<std::size_t> (header.channelCount);

    if (capacitySamples < frames * channels)
        return false;

    auto pos = tail + sizeof (BlockStamp);
    const auto channelBytes = frames * sizeof (float);

    for (std::size_t ch = 0; ch < channels; ++ch, pos += channelBytes)
    {
        read (pos, scratch_.data(), channelBytes);
        // memcpy rather than assignment, so even signalling NaNs keep their bits.
        for (std::size_t i = 0; i < frames; ++i)
            std::memcpy (interleaved + i * channels + ch, scratch_.data() + i, sizeof (float));
    }

    stamp = header;
    tail_.store (tail + recordBytes (header.frameCount, header.channelCount),
                 std::memory_order_release);
    return true;
}

// TDD RED stub: replaced by the implementation in GREEN.
// NOLINTNEXTLINE(readability-convert-member-functions-to-static): RED stub
inline bool CaptureRing::isEmpty() const noexcept { return false; }

inline std::uint64_t CaptureRing::dropCount() const noexcept
{
    return drops_.load (std::memory_order_relaxed);
}

inline void CaptureRing::resetDropCount() noexcept { drops_.store (0, std::memory_order_relaxed); }

} // namespace mc
