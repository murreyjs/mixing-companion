// The probe's pass-through must be bit-exact (CLAUDE.md hard rule). Feeds random and
// edge-case samples through processBlock at several block sizes and compares the output
// bit for bit with the input. Plain CTest executable: Catch2 arrives in F3.

#include "PluginProcessor.h"

#include <juce_audio_processors/juce_audio_processors.h>

#include <cmath>
#include <cstdio>
#include <cstring>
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

bool bitExact (const juce::AudioBuffer<float>& a, const juce::AudioBuffer<float>& b)
{
    if (a.getNumChannels() != b.getNumChannels() || a.getNumSamples() != b.getNumSamples())
        return false;

    const auto bytes = sizeof (float) * static_cast<size_t> (a.getNumSamples());

    for (int ch = 0; ch < a.getNumChannels(); ++ch)
        if (std::memcmp (a.getReadPointer (ch), b.getReadPointer (ch), bytes) != 0)
            return false;

    return true;
}
} // namespace

int main()
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    juce::Random random (0x4d435062); // fixed seed: "MCPb"

    ProbeAudioProcessor processor;

    if (processor.getTotalNumInputChannels() != 2 || processor.getTotalNumOutputChannels() != 2)
    {
        std::printf ("FAIL: expected stereo in and out, got %d in and %d out\n",
                     processor.getTotalNumInputChannels(), processor.getTotalNumOutputChannels());
        return 1;
    }

    processor.setRateAndBufferSizeDetails (kSampleRate, kMaxBlockSize);
    processor.prepareToPlay (kSampleRate, kMaxBlockSize);

    int failures = 0;

    for (const auto blockSize : kBlockSizes)
    {
        juce::AudioBuffer<float> input (2, blockSize);
        fill (input, random);

        juce::AudioBuffer<float> buffer;
        buffer.makeCopyOf (input);

        juce::MidiBuffer midi;
        processor.processBlock (buffer, midi);

        if (! bitExact (input, buffer))
        {
            std::printf ("FAIL: output differs from input at block size %d\n", blockSize);
            ++failures;
        }
    }

    processor.releaseResources();

    if (failures == 0)
        std::printf ("PASS: pass-through is bit-exact at %d block sizes\n",
                     static_cast<int> (std::size (kBlockSizes)));

    return failures == 0 ? 0 : 1;
}
