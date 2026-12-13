#pragma once

// Shared helpers for the processor tests.

#include <juce_audio_processors/juce_audio_processors.h>

#include <cstring>

namespace mc::test
{

/** Play head whose position the test sets directly. An empty `position` means the host
    reports no position for the block. */
class FakePlayHead final : public juce::AudioPlayHead
{
public:
    juce::Optional<PositionInfo> position;

    juce::Optional<PositionInfo> getPosition() const override { return position; }

    void set (juce::int64 timeInSamples, double ppq, double bpm, bool playing)
    {
        PositionInfo info;
        info.setTimeInSamples (timeInSamples);
        info.setPpqPosition (ppq);
        info.setBpm (bpm);
        info.setIsPlaying (playing);
        position = info;
    }
};

/** True when both buffers have the same shape and identical bits in every sample. */
inline bool bitExact (const juce::AudioBuffer<float>& a, const juce::AudioBuffer<float>& b)
{
    if (a.getNumChannels() != b.getNumChannels() || a.getNumSamples() != b.getNumSamples())
        return false;

    const auto bytes = sizeof (float) * static_cast<size_t> (a.getNumSamples());

    for (int ch = 0; ch < a.getNumChannels(); ++ch)
        if (std::memcmp (a.getReadPointer (ch), b.getReadPointer (ch), bytes) != 0)
            return false;

    return true;
}

/** The processor's "Probe ID" parameter, or nullptr if it has none. */
inline juce::AudioParameterInt* probeIdParameter (juce::AudioProcessor& processor)
{
    for (auto* parameter : processor.getParameters())
    {
        auto* withId = dynamic_cast<juce::AudioProcessorParameterWithID*> (parameter);
        if (withId != nullptr && withId->paramID == "probe_id")
            return dynamic_cast<juce::AudioParameterInt*> (parameter);
    }
    return nullptr;
}

} // namespace mc::test
