// The probe's pass-through must be bit-exact (CLAUDE.md hard rule), armed or not (F3 REQ-2).
// Feeds random and edge-case samples through processBlock at several block sizes and compares
// the output bit for bit with the input.

#include "PluginProcessor.h"
#include "TestHelpers.h"

#include <catch2/catch_test_macros.hpp>
#include <juce_audio_processors/juce_audio_processors.h>

#include <limits>

namespace
{
constexpr double kSampleRate = 48000.0;
constexpr int kMaxBlockSize = 4096;
constexpr int kBlockSizes[] = { 1, 2, 37, 64, 128, 480, 512, 1024, 4096 };

// Values that an `==` comparison or a gain stage would mangle.
const float kEdgeCases[] = {
    0.0f,
    -0.0f,
    1.0f,
    -1.0f,
    std::numeric_limits<float>::denorm_min(),
    -std::numeric_limits<float>::denorm_min(),
    std::numeric_limits<float>::min(),
    std::numeric_limits<float>::max(),
    std::numeric_limits<float>::lowest(),
    std::numeric_limits<float>::infinity(),
    -std::numeric_limits<float>::infinity(),
    std::numeric_limits<float>::quiet_NaN(),
};

void fill (juce::AudioBuffer<float>& buffer, juce::Random& random)
{
    constexpr auto numEdgeCases = static_cast<int> (std::size (kEdgeCases));

    for (int ch = 0; ch < buffer.getNumChannels(); ++ch)
        for (int i = 0; i < buffer.getNumSamples(); ++i)
            buffer.setSample (ch, i,
                              i < numEdgeCases ? kEdgeCases[(i + ch) % numEdgeCases]
                                               : random.nextFloat() * 4.0f - 2.0f);
}

void checkPassThrough (ProbeAudioProcessor& processor)
{
    juce::Random random (0x4d435062); // fixed seed: "MCPb"

    for (const auto blockSize : kBlockSizes)
    {
        juce::AudioBuffer<float> input (2, blockSize);
        fill (input, random);

        juce::AudioBuffer<float> buffer;
        buffer.makeCopyOf (input);

        juce::MidiBuffer midi;
        processor.processBlock (buffer, midi);

        INFO ("block size " << blockSize);
        CHECK (mc::test::bitExact (input, buffer));
    }
}
} // namespace

TEST_CASE ("the probe is stereo in and out", "[passthrough]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;

    CHECK (processor.getTotalNumInputChannels() == 2);
    CHECK (processor.getTotalNumOutputChannels() == 2);
}

TEST_CASE ("pass-through is bit-exact while disarmed", "[passthrough]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;
    processor.setRateAndBufferSizeDetails (kSampleRate, kMaxBlockSize);
    processor.prepareToPlay (kSampleRate, kMaxBlockSize);

    checkPassThrough (processor);
    processor.releaseResources();
}

TEST_CASE ("pass-through is bit-exact while armed and capturing", "[passthrough]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;
    mc::test::FakePlayHead playHead;
    playHead.set (0, 0.0, 120.0, true);
    processor.setPlayHead (&playHead);
    processor.setRateAndBufferSizeDetails (kSampleRate, kMaxBlockSize);
    processor.prepareToPlay (kSampleRate, kMaxBlockSize);
    processor.setArmed (true);

    checkPassThrough (processor);
    CHECK (processor.captureRing().dropCount() == 0);
    processor.releaseResources();
}
