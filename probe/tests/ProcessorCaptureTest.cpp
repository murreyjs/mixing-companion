// Capture on the audio thread (F3 REQ-1, REQ-2): what processBlock pushes into the ring, and
// that it never allocates.

#include "AllocationCounter.h"
#include "PluginProcessor.h"
#include "TestHelpers.h"

#include <catch2/catch_test_macros.hpp>
#include <juce_audio_processors/juce_audio_processors.h>

#include <vector>

namespace
{
constexpr double kSampleRate = 48000.0;
constexpr int kMaxBlock = 512;

struct Popped
{
    mc::BlockStamp stamp;
    std::vector<float> interleaved;
};

std::vector<Popped> drain (ProbeAudioProcessor& processor)
{
    auto& ring = processor.captureRing();
    std::vector<Popped> blocks;
    std::vector<float> buffer (static_cast<size_t> (ring.maxBlockFrames()) * ring.channelCount());
    mc::BlockStamp stamp;

    while (ring.tryPop (stamp, buffer.data(), buffer.size()))
        blocks.push_back (
            { stamp,
              std::vector<float> (buffer.begin(),
                                  buffer.begin()
                                      + static_cast<std::ptrdiff_t> (stamp.frameCount)
                                            * static_cast<std::ptrdiff_t> (stamp.channelCount)) });
    return blocks;
}

juce::AudioBuffer<float> ramp (int frames, float start)
{
    juce::AudioBuffer<float> buffer (2, frames);
    for (int ch = 0; ch < 2; ++ch)
        for (int i = 0; i < frames; ++i)
            buffer.setSample (ch, i,
                              start + static_cast<float> (i) + static_cast<float> (ch) * 0.5f);
    return buffer;
}

void process (ProbeAudioProcessor& processor, juce::AudioBuffer<float> buffer)
{
    juce::MidiBuffer midi;
    processor.processBlock (buffer, midi);
}

// A prepared processor with a fake play head, as a host would set it up.
struct Fixture
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;
    mc::test::FakePlayHead playHead;

    Fixture()
    {
        processor.setPlayHead (&playHead);
        processor.setRateAndBufferSizeDetails (kSampleRate, kMaxBlock);
        processor.prepareToPlay (kSampleRate, kMaxBlock);
    }
};
} // namespace

TEST_CASE ("prepareToPlay sizes the ring for the block size and channels", "[capture]")
{
    Fixture f;
    CHECK (f.processor.captureRing().maxBlockFrames() == kMaxBlock);
    CHECK (f.processor.captureRing().channelCount() == 2);
}

TEST_CASE ("a disarmed probe captures nothing", "[capture]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);

    CHECK_FALSE (f.processor.isArmed());
    process (f.processor, ramp (256, 0.0f));
    CHECK (drain (f.processor).empty());
}

TEST_CASE ("an armed probe captures each block with its play-head stamp", "[capture]")
{
    Fixture f;
    f.processor.setArmed (true);
    REQUIRE (f.processor.isArmed());

    f.playHead.set (48000, 2.0, 120.0, true);
    process (f.processor, ramp (256, 0.0f));
    f.playHead.set (48256, 2.0 + 256.0 / 24000.0, 120.0, true);
    process (f.processor, ramp (100, 1000.0f));
    f.playHead.set (48356, 2.5, 97.0, false);
    process (f.processor, ramp (512, 2000.0f));

    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 3);

    CHECK (blocks[0].stamp.sequence == 0);
    CHECK (blocks[0].stamp.timeInSamples == 48000);
    CHECK (blocks[0].stamp.ppqPosition == 2.0);
    CHECK (blocks[0].stamp.tempo == 120.0);
    CHECK (blocks[0].stamp.isPlaying);
    CHECK (blocks[0].stamp.frameCount == 256);
    CHECK (blocks[0].stamp.channelCount == 2);

    CHECK (blocks[1].stamp.sequence == 1);
    CHECK (blocks[1].stamp.timeInSamples == 48256);
    CHECK (blocks[1].stamp.frameCount == 100);

    CHECK (blocks[2].stamp.sequence == 2);
    CHECK (blocks[2].stamp.tempo == 97.0);
    CHECK_FALSE (blocks[2].stamp.isPlaying);
    CHECK (blocks[2].stamp.frameCount == 512);

    // Interleaved: frame i holds (left, right) = (start + i, start + i + 0.5).
    CHECK (blocks[1].interleaved[0] == 1000.0f);
    CHECK (blocks[1].interleaved[1] == 1000.5f);
    CHECK (blocks[1].interleaved[198] == 1099.0f);
    CHECK (blocks[1].interleaved[199] == 1099.5f);
}

TEST_CASE ("disarming stops capture and re-arming restarts the sequence at zero", "[capture]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);

    f.processor.setArmed (true);
    process (f.processor, ramp (64, 0.0f));
    process (f.processor, ramp (64, 0.0f));

    f.processor.setArmed (false);
    CHECK_FALSE (f.processor.isArmed());
    process (f.processor, ramp (64, 0.0f));
    REQUIRE (drain (f.processor).size() == 2);

    f.processor.setArmed (true);
    process (f.processor, ramp (64, 0.0f));
    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 1);
    CHECK (blocks[0].stamp.sequence == 0);
}

TEST_CASE ("arming resets the drop counter", "[capture]")
{
    Fixture f;
    f.processor.setArmed (true);
    process (f.processor, ramp (kMaxBlock + 1, 0.0f)); // too long: dropped
    REQUIRE (f.processor.captureRing().dropCount() == 1);

    f.processor.setArmed (true);
    CHECK (f.processor.captureRing().dropCount() == 0);
}

TEST_CASE ("a block without a play-head position is captured as not playing", "[capture]")
{
    Fixture f;
    f.processor.setArmed (true);

    f.playHead.position.reset();
    process (f.processor, ramp (64, 0.0f));

    f.processor.setPlayHead (nullptr);
    process (f.processor, ramp (64, 0.0f));

    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 2);
    for (const auto& block : blocks)
    {
        CHECK_FALSE (block.stamp.isPlaying);
        CHECK (block.stamp.timeInSamples == 0);
        CHECK (block.stamp.frameCount == 64);
    }
    CHECK (blocks[1].stamp.sequence == 1);
}

TEST_CASE ("empty blocks are skipped without counting", "[capture]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);
    f.processor.setArmed (true);

    process (f.processor, juce::AudioBuffer<float> (2, 0));
    process (f.processor, ramp (32, 0.0f));

    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 1);
    CHECK (blocks[0].stamp.sequence == 0);
    CHECK (f.processor.captureRing().dropCount() == 0);
}

TEST_CASE ("a block longer than the prepared maximum is dropped but still numbered", "[capture]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);
    f.processor.setArmed (true);

    auto input = ramp (kMaxBlock * 2, 0.0f);
    auto buffer = input;
    juce::MidiBuffer midi;
    f.processor.processBlock (buffer, midi);
    CHECK (mc::test::bitExact (input, buffer));

    process (f.processor, ramp (64, 0.0f));

    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 1);
    CHECK (blocks[0].stamp.sequence == 1); // the gap at 0 shows the drop
    CHECK (f.processor.captureRing().dropCount() == 1);
}

TEST_CASE ("a new prepareToPlay with a larger maximum accepts larger blocks", "[capture]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);
    f.processor.releaseResources();
    f.processor.setRateAndBufferSizeDetails (44100.0, 2048);
    f.processor.prepareToPlay (44100.0, 2048);
    f.processor.setArmed (true);

    process (f.processor, ramp (2048, 0.0f));

    const auto blocks = drain (f.processor);
    REQUIRE (blocks.size() == 1);
    CHECK (blocks[0].stamp.frameCount == 2048);
}

TEST_CASE ("processBlock doesn't allocate, armed or disarmed", "[capture][realtime]")
{
    Fixture f;
    f.playHead.set (0, 0.0, 120.0, true);
    juce::AudioBuffer<float> buffer (2, kMaxBlock);
    buffer.clear();
    juce::MidiBuffer midi;

    SECTION ("disarmed")
    {
        mc::test::ScopedAllocationCount allocations;
        for (int i = 0; i < 100; ++i)
            f.processor.processBlock (buffer, midi);
        CHECK (allocations.count() == 0);
    }

    SECTION ("armed, including when the ring is full")
    {
        f.processor.setArmed (true);
        mc::test::ScopedAllocationCount allocations;
        for (int i = 0; i < 1000; ++i) // more than the ring holds, so some blocks drop
            f.processor.processBlock (buffer, midi);
        CHECK (allocations.count() == 0);
        CHECK (f.processor.captureRing().dropCount() > 0);
    }
}
