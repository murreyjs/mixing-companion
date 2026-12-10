// AudioFrameWriter tests (F3 REQ-3): ring blocks become audio frames that Protocol.h decodes back
// to the same stamp and samples, bit for bit. No JUCE.

#include "AudioFrameWriter.h"
#include "CaptureRing.h"
#include "Protocol.h"

#include <catch2/catch_test_macros.hpp>

#include <bit>
#include <cstdint>
#include <limits>
#include <vector>

namespace
{
constexpr double kRate = 48000.0;
constexpr std::uint32_t kMaxBlock = 256;
constexpr std::uint16_t kChannels = 2;

struct Block
{
    mc::BlockStamp stamp;
    std::vector<std::vector<float>> channels;
    std::vector<const float*> pointers;

    Block (const Block&) = delete;
    Block& operator= (const Block&) = delete;
    Block (Block&&) = default;
    Block& operator= (Block&&) = default;
    ~Block() = default;

    Block (std::uint64_t sequence, std::uint32_t frames)
    {
        stamp.sequence = sequence;
        stamp.timeInSamples = static_cast<std::int64_t> (sequence) * 300 - 1024;
        stamp.ppqPosition = -0.5 + static_cast<double> (sequence) * 0.125;
        stamp.tempo = 123.25;
        stamp.frameCount = frames;
        stamp.channelCount = kChannels;
        stamp.isPlaying = sequence != 1;

        channels.resize (kChannels);
        for (std::uint16_t ch = 0; ch < kChannels; ++ch)
        {
            channels[ch].resize (frames);
            for (std::uint32_t i = 0; i < frames; ++i)
                channels[ch][i] = static_cast<float> (sequence) * 10.0f + static_cast<float> (ch)
                                  + static_cast<float> (i) * 1.0e-3f;
            pointers.push_back (channels[ch].data());
        }
    }
};

std::uint64_t bits (double value) { return std::bit_cast<std::uint64_t> (value); }
std::uint32_t bits (float value) { return std::bit_cast<std::uint32_t> (value); }

// Decodes `bytes` as exactly one audio frame and checks it against `block`.
void checkFrame (std::span<const std::uint8_t> bytes, const Block& block)
{
    const auto result = mc::protocol::decodeFrame (bytes.data(), bytes.size());
    REQUIRE (result.error == mc::protocol::DecodeError::none);
    REQUIRE (result.consumed == bytes.size());
    REQUIRE (result.frame.type == mc::protocol::FrameType::audio);

    const auto& header = result.frame.audio;
    CHECK (header.sequence == block.stamp.sequence);
    CHECK (header.timeInSamples == block.stamp.timeInSamples);
    CHECK (bits (header.ppqPosition) == bits (block.stamp.ppqPosition));
    CHECK (bits (header.tempo) == bits (block.stamp.tempo));
    CHECK (header.frameCount == block.stamp.frameCount);
    CHECK (header.channelCount == block.stamp.channelCount);
    CHECK (header.isPlaying == block.stamp.isPlaying);

    for (std::uint32_t i = 0; i < header.frameCount; ++i)
        for (std::uint16_t ch = 0; ch < header.channelCount; ++ch)
        {
            const auto index = static_cast<std::size_t> (i) * header.channelCount + ch;
            REQUIRE (bits (mc::protocol::sample (result.frame, index))
                     == bits (block.channels[ch][i]));
        }
}
} // namespace

TEST_CASE ("an empty ring gives no frame", "[writer]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, kMaxBlock, kChannels);
    mc::AudioFrameWriter writer;
    writer.prepare (kMaxBlock, kChannels);

    CHECK (writer.next (ring).empty());
}

TEST_CASE ("each ring block becomes one audio frame that decodes back to it", "[writer]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, kMaxBlock, kChannels);
    mc::AudioFrameWriter writer;
    writer.prepare (kMaxBlock, kChannels);

    // Built in place: `pointers` points into `channels`, so a Block must not be copied.
    std::vector<Block> blocks;
    blocks.reserve (3);
    blocks.emplace_back (0, kMaxBlock);
    blocks.emplace_back (1, 1);
    blocks.emplace_back (2, 100);
    for (const auto& block : blocks)
        REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));

    for (const auto& block : blocks)
    {
        const auto frame = writer.next (ring);
        REQUIRE (frame.size() == mc::protocol::audioFrameSize (block.stamp.frameCount, kChannels));
        checkFrame (frame, block);
        CHECK (writer.lastStamp().sequence == block.stamp.sequence);
    }

    CHECK (writer.next (ring).empty());
    CHECK (ring.isEmpty());
}

TEST_CASE ("special float values reach the frame unchanged", "[writer]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, kMaxBlock, kChannels);
    mc::AudioFrameWriter writer;
    writer.prepare (kMaxBlock, kChannels);

    Block block (7, 4);
    block.channels[0] = { std::bit_cast<float> (0x7fa00001u), -0.0f,
                          std::numeric_limits<float>::infinity(),
                          std::numeric_limits<float>::denorm_min() };
    block.channels[1] = { std::bit_cast<float> (0xffc00002u), 0.0f,
                          -std::numeric_limits<float>::infinity(), -1.0f };
    block.pointers = { block.channels[0].data(), block.channels[1].data() };
    REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));

    checkFrame (writer.next (ring), block);
}

TEST_CASE ("a writer re-prepared for larger blocks encodes them", "[writer]")
{
    mc::CaptureRing ring;
    mc::AudioFrameWriter writer;

    ring.prepare (kRate, 64, kChannels);
    writer.prepare (64, kChannels);
    const Block small (0, 64);
    REQUIRE (ring.tryPush (small.stamp, small.pointers.data()));
    checkFrame (writer.next (ring), small);

    ring.prepare (kRate, 1024, kChannels);
    writer.prepare (1024, kChannels);
    const Block large (1, 1024);
    REQUIRE (ring.tryPush (large.stamp, large.pointers.data()));
    checkFrame (writer.next (ring), large);
}
