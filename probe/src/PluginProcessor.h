#pragma once

#include "CaptureRing.h"
#include "ProbeMessages.h"
#include "Sender.h"

#include <juce_audio_processors/juce_audio_processors.h>

// Pass-through probe. processBlock leaves the buffer untouched, so audio passes bit-exact, and
// the audio thread does no allocation, locks or I/O (CLAUDE.md hard rules). While armed, it
// copies each block and its play-head stamp into the capture ring for the sender thread
// (mc::ProbeSender), which streams it to the analyzer.
class ProbeAudioProcessor final : public juce::AudioProcessor
{
public:
    /** Largest probe tag: the tag is the instance UUID's last 20 bits (goals.md Decision 3). */
    static constexpr int kProbeTagMax = 0xfffff;

    /** What prepareToPlay set up. generation counts prepares, so 0 means not prepared yet. */
    struct StreamSpec
    {
        double sampleRate = 0.0;
        int maxBlockSize = 0;
        int channelCount = 0;
        std::uint64_t generation = 0;
    };

    ProbeAudioProcessor();
    ~ProbeAudioProcessor() override;
    ProbeAudioProcessor (ProbeAudioProcessor&&) = delete;
    ProbeAudioProcessor& operator= (ProbeAudioProcessor&&) = delete;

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

    //==============================================================================
    // For the sender thread. None of these are called on the audio thread.

    /** Held by prepareToPlay while it re-prepares the ring, and by the sender while it pops. */
    juce::CriticalSection& streamLock() noexcept { return streamLock_; }

    /** Call with streamLock() held. */
    const StreamSpec& streamSpecLocked() const noexcept { return streamSpec_; }

    bool isPrepared() const noexcept;

    /** Moves on whenever the instance ID changes, so the sender knows to send a new handshake. */
    std::uint64_t identityGeneration() const noexcept;

    /** The handshake fields for the current identity and the given stream. */
    mc::messages::HandshakeInfo handshakeInfo (const StreamSpec& spec) const;

    /** Makes a new instance UUID and tag (reassign_id, goals.md Decision 3). */
    void reassignInstanceId();

    /** Puts the Probe ID parameter back to the tag if a host wrote to it. */
    void restoreProbeIdParameter();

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

    void setInstanceId (const juce::Uuid& id);

    // Arming state, shared between the audio thread and the sender. resetPending_ asks the audio
    // thread to restart the sequence at its next block.
    std::atomic<bool> armed_{ false };
    std::atomic<bool> resetPending_{ false };
    std::uint64_t sequence_ = 0; // audio thread only

    juce::CriticalSection streamLock_;
    StreamSpec streamSpec_; // guarded by streamLock_
    std::atomic<std::uint64_t> streamGeneration_{ 0 };

    // The instance ID is read and changed by the message thread and the sender thread, never
    // by the audio thread, so a lock is fine. The tag is kept beside it for lock-free reads.
    mutable juce::CriticalSection identityLock_;
    juce::Uuid instanceId_;
    std::atomic<int> probeTag_{ 0 };
    std::atomic<std::uint64_t> identityGeneration_{ 1 };
    juce::AudioParameterInt* probeId_ = nullptr; // owned by the processor

    // Last, and stopped first in the destructor: the sender uses everything above.
    std::unique_ptr<mc::ProbeSender> sender_;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (ProbeAudioProcessor)
};
