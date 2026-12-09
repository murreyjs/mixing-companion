#pragma once

#include "CaptureRing.h"

#include <juce_audio_processors/juce_audio_processors.h>

// Pass-through probe. processBlock leaves the buffer untouched, so audio passes bit-exact, and
// the audio thread does no allocation, locks or I/O (CLAUDE.md hard rules). While armed, it
// copies each block and its play-head stamp into the capture ring for the sender thread.
class ProbeAudioProcessor final : public juce::AudioProcessor
{
public:
    /** Largest probe tag: the tag is the instance UUID's last 20 bits (goals.md Decision 3). */
    static constexpr int kProbeTagMax = (1 << 20) - 1;

    ProbeAudioProcessor();

    /** Starts or stops capture. Arming restarts the sequence at 0 and resets the drop
        counter. Any thread. */
    void setArmed (bool armed) noexcept;
    bool isArmed() const noexcept;

    /** The ring the audio thread fills. The sender thread is its only consumer. */
    mc::CaptureRing& captureRing() noexcept;

    /** This probe's instance ID, made at creation and restored from the plug-in state. */
    juce::Uuid getInstanceId() const;

    /** The UUID's last 20 bits, as shown by the Probe ID parameter. */
    static int probeTagFor (const juce::Uuid& id) noexcept;

    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;

    void prepareToPlay (double sampleRate, int maximumExpectedSamplesPerBlock) override;
    void releaseResources() override;
    void processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer& midi) override;
    using AudioProcessor::processBlock;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override;

    const juce::String getName() const override;
    bool acceptsMidi() const override;
    bool producesMidi() const override;
    bool isMidiEffect() const override;
    double getTailLengthSeconds() const override;

    int getNumPrograms() override;
    int getCurrentProgram() override;
    void setCurrentProgram (int index) override;
    const juce::String getProgramName (int index) override;
    void changeProgramName (int index, const juce::String& newName) override;

    void getStateInformation (juce::MemoryBlock& destData) override;
    void setStateInformation (const void* data, int sizeInBytes) override;

private:
    mc::CaptureRing ring_;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (ProbeAudioProcessor)
};
