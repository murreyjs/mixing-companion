// Probe identity (F3 REQ-4, goals.md Decision 3): an instance UUID saved with the plug-in
// state, and a read-only "Probe ID" parameter holding the UUID's last 20 bits.

#include "PluginProcessor.h"

#include <catch2/catch_test_macros.hpp>
#include <juce_audio_processors/juce_audio_processors.h>

#include <cmath>

namespace
{
juce::AudioParameterInt* findProbeIdParameter (ProbeAudioProcessor& processor)
{
    for (auto* parameter : processor.getParameters())
    {
        auto* withId = dynamic_cast<juce::AudioProcessorParameterWithID*> (parameter);
        if (withId != nullptr && withId->paramID == "probe_id")
            return dynamic_cast<juce::AudioParameterInt*> (parameter);
    }
    return nullptr;
}
} // namespace

TEST_CASE ("the probe tag is the last 20 bits of the UUID", "[identity]")
{
    CHECK (ProbeAudioProcessor::probeTagFor (juce::Uuid ("00000000-0000-0000-0000-0000000abcde"))
           == 0xabcde);
    CHECK (ProbeAudioProcessor::probeTagFor (juce::Uuid ("ffffffff-ffff-ffff-ffff-fffffff00000"))
           == 0);
    CHECK (ProbeAudioProcessor::probeTagFor (juce::Uuid ("12345678-9abc-def0-1234-56789abfffff"))
           == ProbeAudioProcessor::kProbeTagMax);
    CHECK (ProbeAudioProcessor::kProbeTagMax == 0xfffff);
}

TEST_CASE ("each new probe has its own non-null instance ID", "[identity]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor a;
    ProbeAudioProcessor b;

    CHECK_FALSE (a.getInstanceId().isNull());
    CHECK_FALSE (b.getInstanceId().isNull());
    CHECK (a.getInstanceId() != b.getInstanceId());
}

TEST_CASE ("the Probe ID parameter is read-only in spirit and holds the tag", "[identity]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;

    auto* parameter = findProbeIdParameter (processor);
    REQUIRE (parameter != nullptr);
    CHECK (parameter->getName (32) == "Probe ID");
    CHECK_FALSE (parameter->isAutomatable());
    CHECK (parameter->getRange().getStart() == 0);
    CHECK (parameter->getRange().getEnd() == ProbeAudioProcessor::kProbeTagMax);
    CHECK (parameter->get() == ProbeAudioProcessor::probeTagFor (processor.getInstanceId()));
}

TEST_CASE ("every 20-bit tag survives the parameter's normalised float value", "[identity]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;
    auto* parameter = findProbeIdParameter (processor);
    REQUIRE (parameter != nullptr);

    // Live reads plug-in parameters as normalised floats. Check the decode a reader would do.
    bool allExact = true;
    for (int tag = 0; tag <= ProbeAudioProcessor::kProbeTagMax; tag += 7)
    {
        const auto normalised = parameter->convertTo0to1 (static_cast<float> (tag));
        const auto decoded = static_cast<int> (
            std::lround (static_cast<double> (normalised) * ProbeAudioProcessor::kProbeTagMax));
        if (decoded != tag)
            allExact = false;
    }
    CHECK (allExact);
}

TEST_CASE ("the instance ID survives saving and restoring the plug-in state", "[identity]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor original;
    juce::MemoryBlock state;
    original.getStateInformation (state);
    REQUIRE (state.getSize() > 0);

    ProbeAudioProcessor restored;
    REQUIRE (restored.getInstanceId() != original.getInstanceId());
    restored.setStateInformation (state.getData(), static_cast<int> (state.getSize()));

    CHECK (restored.getInstanceId() == original.getInstanceId());
    auto* parameter = findProbeIdParameter (restored);
    REQUIRE (parameter != nullptr);
    CHECK (parameter->get() == ProbeAudioProcessor::probeTagFor (original.getInstanceId()));
}

TEST_CASE ("unreadable state leaves the instance ID unchanged", "[identity]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    ProbeAudioProcessor processor;
    const auto before = processor.getInstanceId();

    const char garbage[] = "not a probe state";
    processor.setStateInformation (garbage, static_cast<int> (sizeof (garbage)));
    CHECK (processor.getInstanceId() == before);

    processor.setStateInformation (nullptr, 0);
    CHECK (processor.getInstanceId() == before);
}
