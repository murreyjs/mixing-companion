// CaptureRing tests (F3 REQ-1). No JUCE, so they build with -DPROBE_BUILD_PLUGIN=OFF.

#include "CaptureRing.h"

#include <catch2/catch_test_macros.hpp>

#include <array>
#include <bit>
#include <cmath>
#include <cstring>
#include <limits>
#include <thread>
#include <vector>

namespace
{
constexpr double kRate = 48000.0;

// Planar test block whose samples are derived from the sequence number, so a consumer can
// check any block's contents without sharing state with the producer.
struct Block
{
    mc::BlockStamp stamp;
    std::vector<std::vector<float>> channels;
    std::vector<const float*> pointers;

    Block (std::uint64_t sequence, std::uint32_t frames, std::uint16_t channelCount)
    {
        stamp.sequence = sequence;
        stamp.timeInSamples = static_cast<std::int64_t> (sequence) * 1000 - 7;
        stamp.ppqPosition = static_cast<double> (sequence) * 0.25;
        stamp.tempo = 97.5;
        stamp.frameCount = frames;
        stamp.channelCount = channelCount;
        stamp.isPlaying = (sequence % 2) == 0;

        channels.resize (channelCount);
        for (std::uint16_t ch = 0; ch < channelCount; ++ch)
        {
            channels[ch].resize (frames);
            for (std::uint32_t i = 0; i < frames; ++i)
                channels[ch][i] = expectedSample (sequence, ch, i);
            pointers.push_back (channels[ch].data());
        }
    }

    // A whole number below 2^24 converts to float exactly, so the producer and the checker
    // get the same bits from any compiler. (A float sum can round differently where it's
    // inlined: GCC 15 on CI was 1 ULP off.) Tests use at most 2 channels and 2048 frames.
    static float expectedSample (std::uint64_t sequence, std::uint16_t ch, std::uint32_t i)
    {
        const auto whole = ((sequence % 2048U) << 12U) | (std::uint64_t{ ch } << 11U) | (i % 2048U);
        return static_cast<float> (whole);
    }
};

bool stampsEqual (const mc::BlockStamp& a, const mc::BlockStamp& b)
{
    return a.sequence == b.sequence && a.timeInSamples == b.timeInSamples
           && std::bit_cast<std::uint64_t> (a.ppqPosition)
                  == std::bit_cast<std::uint64_t> (b.ppqPosition)
           && std::bit_cast<std::uint64_t> (a.tempo) == std::bit_cast<std::uint64_t> (b.tempo)
           && a.frameCount == b.frameCount && a.channelCount == b.channelCount
           && a.isPlaying == b.isPlaying;
}

// Checks a popped block against the block Block(sequence, ...) would have pushed.
bool contentsMatch (const mc::BlockStamp& stamp, const std::vector<float>& interleaved)
{
    for (std::uint32_t i = 0; i < stamp.frameCount; ++i)
        for (std::uint16_t ch = 0; ch < stamp.channelCount; ++ch)
        {
            const auto expected = Block::expectedSample (stamp.sequence, ch, i);
            const auto actual = interleaved[static_cast<std::size_t> (i) * stamp.channelCount + ch];
            if (std::bit_cast<std::uint32_t> (expected) != std::bit_cast<std::uint32_t> (actual))
            {
                // Says where, in case a mismatch only shows up on one CI runner.
                UNSCOPED_INFO ("block " << stamp.sequence << " frame " << i << " channel " << ch
                                        << ": expected bits "
                                        << std::bit_cast<std::uint32_t> (expected) << ", got "
                                        << std::bit_cast<std::uint32_t> (actual));
                return false;
            }
        }
    return true;
}

std::vector<float> popBuffer (const mc::CaptureRing& ring)
{
    return std::vector<float> (static_cast<std::size_t> (ring.maxBlockFrames())
                               * ring.channelCount());
}
} // namespace

TEST_CASE ("an unprepared ring rejects pushes and is empty", "[ring]")
{
    mc::CaptureRing ring;
    Block block (0, 16, 2);
    mc::BlockStamp out;
    std::array<float, 32> buffer{};

    CHECK_FALSE (ring.tryPush (block.stamp, block.pointers.data()));
    CHECK_FALSE (ring.tryPop (out, buffer.data(), buffer.size()));
}

TEST_CASE ("a prepared ring reports its shape", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 512, 2);

    CHECK (ring.maxBlockFrames() == 512);
    CHECK (ring.channelCount() == 2);
    CHECK (ring.capacityBytes() >= static_cast<std::size_t> (kRate * 2.0) * 2 * sizeof (float));
    CHECK (ring.dropCount() == 0);
}

TEST_CASE ("an empty ring pops nothing", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 64, 2);
    mc::BlockStamp out;
    auto buffer = popBuffer (ring);

    CHECK_FALSE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (ring.isEmpty());
}

TEST_CASE ("isEmpty tracks pushes and pops", "[ring]")
{
    mc::CaptureRing ring;
    CHECK (ring.isEmpty());

    ring.prepare (kRate, 64, 2);
    CHECK (ring.isEmpty());

    Block first (0, 64, 2);
    Block second (1, 32, 2);
    REQUIRE (ring.tryPush (first.stamp, first.pointers.data()));
    REQUIRE (ring.tryPush (second.stamp, second.pointers.data()));
    CHECK_FALSE (ring.isEmpty());

    mc::BlockStamp out;
    auto buffer = popBuffer (ring);
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK_FALSE (ring.isEmpty());
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (ring.isEmpty());

    REQUIRE (ring.tryPush (first.stamp, first.pointers.data()));
    ring.prepare (kRate, 64, 2);
    CHECK (ring.isEmpty());
}

TEST_CASE ("push then pop returns the stamp and interleaved samples", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 128, 2);
    Block block (42, 100, 2);

    REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));

    mc::BlockStamp out;
    auto buffer = popBuffer (ring);
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (stampsEqual (out, block.stamp));
    CHECK (contentsMatch (out, buffer));
    CHECK_FALSE (ring.tryPop (out, buffer.data(), buffer.size()));
}

TEST_CASE ("samples are copied bit for bit, including special values", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 8, 1);

    const std::array<float, 8> special = {
        -0.0f,
        std::numeric_limits<float>::denorm_min(),
        std::numeric_limits<float>::infinity(),
        -std::numeric_limits<float>::infinity(),
        std::numeric_limits<float>::quiet_NaN(),
        std::numeric_limits<float>::max(),
        std::numeric_limits<float>::lowest(),
        1.0f,
    };
    const float* pointers[] = { special.data() };
    mc::BlockStamp stamp;
    stamp.frameCount = 8;
    stamp.channelCount = 1;

    REQUIRE (ring.tryPush (stamp, pointers));

    mc::BlockStamp out;
    std::array<float, 8> buffer{};
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    for (std::size_t i = 0; i < special.size(); ++i)
        CHECK (std::bit_cast<std::uint32_t> (buffer[i])
               == std::bit_cast<std::uint32_t> (special[i]));
}

TEST_CASE ("the ring holds at least two seconds at the maximum block size", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 512, 2);
    const auto blocks =
        static_cast<std::uint64_t> (std::ceil (kRate * mc::CaptureRing::kMinSeconds / 512.0));

    for (std::uint64_t i = 0; i < blocks; ++i)
    {
        Block block (i, 512, 2);
        REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));
    }
    CHECK (ring.dropCount() == 0);
}

TEST_CASE ("a full ring drops the block, counts it, and recovers after a pop", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 256, 2);

    std::uint64_t pushed = 0;
    for (;; ++pushed)
    {
        Block block (pushed, 256, 2);
        if (! ring.tryPush (block.stamp, block.pointers.data()))
            break;
        REQUIRE (pushed < 100000);
    }
    CHECK (ring.dropCount() == 1);

    Block another (pushed + 1, 256, 2);
    CHECK_FALSE (ring.tryPush (another.stamp, another.pointers.data()));
    CHECK (ring.dropCount() == 2);

    mc::BlockStamp out;
    auto buffer = popBuffer (ring);
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (out.sequence == 0);

    Block afterPop (pushed + 2, 256, 2);
    CHECK (ring.tryPush (afterPop.stamp, afterPop.pointers.data()));
}

TEST_CASE ("blocks wrap around the end of the buffer intact", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 61, 2); // odd size so records straddle the end at varied offsets
    auto buffer = popBuffer (ring);
    const auto totalBytesTarget = ring.capacityBytes() * 5;

    std::size_t bytesMoved = 0;
    std::uint64_t sequence = 0;
    while (bytesMoved < totalBytesTarget)
    {
        // Keep a few blocks in flight so the read and write positions differ.
        for (int k = 0; k < 3; ++k, ++sequence)
        {
            const auto frames = static_cast<std::uint32_t> (1 + (sequence * 7) % 61);
            Block block (sequence, frames, 2);
            REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));
            bytesMoved += static_cast<std::size_t> (frames) * 2 * sizeof (float);
        }
        for (int k = 0; k < 3; ++k)
        {
            mc::BlockStamp out;
            REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
            REQUIRE (out.sequence == sequence - 3 + static_cast<std::uint64_t> (k));
            REQUIRE (contentsMatch (out, buffer));
        }
    }
    CHECK (ring.dropCount() == 0);
}

TEST_CASE ("invalid blocks are rejected and counted", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 64, 2);

    Block tooLong (0, 65, 2);
    CHECK_FALSE (ring.tryPush (tooLong.stamp, tooLong.pointers.data()));

    Block empty (1, 1, 2);
    empty.stamp.frameCount = 0;
    CHECK_FALSE (ring.tryPush (empty.stamp, empty.pointers.data()));

    Block mono (2, 32, 1);
    CHECK_FALSE (ring.tryPush (mono.stamp, mono.pointers.data()));

    CHECK (ring.dropCount() == 3);

    mc::BlockStamp out;
    auto buffer = popBuffer (ring);
    CHECK_FALSE (ring.tryPop (out, buffer.data(), buffer.size()));
}

TEST_CASE ("a pop into a buffer that is too small consumes nothing", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 64, 2);
    Block block (5, 64, 2);
    REQUIRE (ring.tryPush (block.stamp, block.pointers.data()));

    mc::BlockStamp out;
    std::vector<float> small (127);
    CHECK_FALSE (ring.tryPop (out, small.data(), small.size()));

    auto buffer = popBuffer (ring);
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (out.sequence == 5);
    CHECK (contentsMatch (out, buffer));
}

TEST_CASE ("prepare with a larger maximum empties the ring and accepts larger blocks", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 64, 2);
    Block small (0, 64, 2);
    REQUIRE (ring.tryPush (small.stamp, small.pointers.data()));
    Block big (1, 1024, 2);
    REQUIRE_FALSE (ring.tryPush (big.stamp, big.pointers.data()));
    REQUIRE (ring.dropCount() == 1);

    ring.prepare (44100.0, 1024, 2);
    CHECK (ring.maxBlockFrames() == 1024);
    CHECK (ring.dropCount() == 0);

    mc::BlockStamp out;
    auto buffer = popBuffer (ring);
    CHECK_FALSE (ring.tryPop (out, buffer.data(), buffer.size()));

    REQUIRE (ring.tryPush (big.stamp, big.pointers.data()));
    REQUIRE (ring.tryPop (out, buffer.data(), buffer.size()));
    CHECK (stampsEqual (out, big.stamp));
    CHECK (contentsMatch (out, buffer));
}

TEST_CASE ("resetDropCount sets the counter to zero", "[ring]")
{
    mc::CaptureRing ring;
    ring.prepare (kRate, 16, 2);
    Block tooLong (0, 17, 2);
    REQUIRE_FALSE (ring.tryPush (tooLong.stamp, tooLong.pointers.data()));
    REQUIRE (ring.dropCount() == 1);

    ring.resetDropCount();
    CHECK (ring.dropCount() == 0);
}

TEST_CASE ("one producer and one consumer thread lose nothing they don't count", "[ring][stress]")
{
    constexpr std::uint64_t kBlocks = 1000000;
    constexpr std::uint32_t kMaxFrames = 64;

    mc::CaptureRing ring;
    ring.prepare (kRate, kMaxFrames, 2);

    std::atomic<bool> producerDone{ false };
    std::uint64_t producerDrops = 0;

    std::thread producer (
        [&]
        {
            for (std::uint64_t i = 0; i < kBlocks; ++i)
            {
                Block block (i, static_cast<std::uint32_t> (1 + i % kMaxFrames), 2);
                if (! ring.tryPush (block.stamp, block.pointers.data()))
                    ++producerDrops;
            }
            producerDone.store (true, std::memory_order_release);
        });

    std::uint64_t received = 0;
    std::uint64_t lastSequence = 0;
    bool ordered = true;
    bool intact = true;
    auto buffer = popBuffer (ring);
    mc::BlockStamp out;

    for (;;)
    {
        if (ring.tryPop (out, buffer.data(), buffer.size()))
        {
            if (received > 0 && out.sequence <= lastSequence)
                ordered = false;
            if (out.frameCount != 1 + out.sequence % kMaxFrames || ! contentsMatch (out, buffer))
                intact = false;
            lastSequence = out.sequence;
            ++received;
        }
        else if (producerDone.load (std::memory_order_acquire))
        {
            // Drain anything pushed after the last failed pop.
            while (ring.tryPop (out, buffer.data(), buffer.size()))
            {
                if (out.sequence <= lastSequence)
                    ordered = false;
                lastSequence = out.sequence;
                ++received;
            }
            break;
        }
    }
    producer.join();

    CHECK (ordered);
    CHECK (intact);
    CHECK (received + producerDrops == kBlocks);
    CHECK (ring.dropCount() == producerDrops);
}
