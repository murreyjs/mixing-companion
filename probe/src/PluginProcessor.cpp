#include "PluginProcessor.h"

namespace
{
// Plug-in state: a ValueTree with these names. Bump kStateVersion on any layout change.
// Plain strings rather than juce::Identifier globals, so static initialisation can't throw.
constexpr auto kStateType = "MCProbeState";
constexpr auto kStateVersionProperty = "state_version";
constexpr auto kInstanceIdProperty = "instance_id";
constexpr int kStateVersion = 1;
} // namespace

ProbeAudioProcessor::ProbeAudioProcessor()
    : AudioProcessor (BusesProperties()
                          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
                          .withOutput ("Output", juce::AudioChannelSet::stereo(), true))
{
    // Probe ID: the instance tag, for the companion device to read through the Live API
    // (goals.md Decision 3). Not automatable; it reflects the ID and is never an input.
    auto parameter = std::make_unique<juce::AudioParameterInt> (
        juce::ParameterID{ "probe_id", 1 }, "Probe ID", 0, kProbeTagMax, probeTagFor (instanceId_),
        juce::AudioParameterIntAttributes().withAutomatable (false));
    probeId_ = parameter.get();
    addParameter (parameter.release());
}

bool ProbeAudioProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    return layouts.getMainInputChannelSet() == juce::AudioChannelSet::stereo()
           && layouts.getMainOutputChannelSet() == juce::AudioChannelSet::stereo();
}

void ProbeAudioProcessor::prepareToPlay (double sampleRate, int maximumExpectedSamplesPerBlock)
{
    ring_.prepare (sampleRate,
                   static_cast<std::uint32_t> (juce::jmax (0, maximumExpectedSamplesPerBlock)),
                   static_cast<std::uint16_t> (getTotalNumInputChannels()));
}

void ProbeAudioProcessor::releaseResources() {}

void ProbeAudioProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    // Pass-through: the host's buffer already holds the input, so it's output unchanged. Capture
    // only reads it. Nothing here allocates, locks or does I/O (CLAUDE.md hard rule).
    if (! armed_.load (std::memory_order_acquire))
        return;

    const auto frames = buffer.getNumSamples();
    if (frames <= 0)
        return;

    if (resetPending_.exchange (false, std::memory_order_acq_rel))
        sequence_ = 0;

    // A block takes a sequence number even if the ring drops it, so the gap shows downstream.
    mc::BlockStamp stamp;
    stamp.sequence = sequence_++;
    stamp.frameCount = static_cast<std::uint32_t> (frames);
    stamp.channelCount = static_cast<std::uint16_t> (getTotalNumInputChannels());

    if (auto* playHead = getPlayHead())
    {
        if (const auto position = playHead->getPosition())
        {
            stamp.timeInSamples = position->getTimeInSamples().orFallback (0);
            stamp.ppqPosition = position->getPpqPosition().orFallback (0.0);
            stamp.tempo = position->getBpm().orFallback (0.0);
            stamp.isPlaying = position->getIsPlaying();
        }
    }

    ring_.tryPush (stamp, buffer.getArrayOfReadPointers());
}

juce::AudioProcessorEditor* ProbeAudioProcessor::createEditor() { return nullptr; }

bool ProbeAudioProcessor::hasEditor() const { return false; }

const juce::String ProbeAudioProcessor::getName() const { return JucePlugin_Name; }

bool ProbeAudioProcessor::acceptsMidi() const { return false; }

bool ProbeAudioProcessor::producesMidi() const { return false; }

bool ProbeAudioProcessor::isMidiEffect() const { return false; }

double ProbeAudioProcessor::getTailLengthSeconds() const { return 0.0; }

int ProbeAudioProcessor::getNumPrograms() { return 1; }

int ProbeAudioProcessor::getCurrentProgram() { return 0; }

void ProbeAudioProcessor::setCurrentProgram (int) {}

const juce::String ProbeAudioProcessor::getProgramName (int) { return {}; }

void ProbeAudioProcessor::changeProgramName (int, const juce::String&) {}

void ProbeAudioProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    juce::ValueTree state (kStateType);
    state.setProperty (kStateVersionProperty, kStateVersion, nullptr);
    state.setProperty (kInstanceIdProperty, instanceId_.toDashedString(), nullptr);

    juce::MemoryOutputStream stream (destData, false);
    state.writeToStream (stream);
}

void ProbeAudioProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    if (data == nullptr || sizeInBytes <= 0)
        return;

    const auto state = juce::ValueTree::readFromData (data, static_cast<size_t> (sizeInBytes));
    if (! state.hasType (kStateType))
        return;

    // Accept only a well-formed UUID: juce::Uuid parses whatever hex it finds in a string.
    const auto text = state.getProperty (kInstanceIdProperty).toString();
    const juce::Uuid id (text);
    if (id.isNull() || ! id.toDashedString().equalsIgnoreCase (text))
        return;

    instanceId_ = id;
    *probeId_ = probeTagFor (id);
}

void ProbeAudioProcessor::setArmed (bool armed) noexcept
{
    if (armed)
    {
        ring_.resetDropCount();
        resetPending_.store (true, std::memory_order_release);
    }

    armed_.store (armed, std::memory_order_release);
}

bool ProbeAudioProcessor::isArmed() const noexcept
{
    return armed_.load (std::memory_order_acquire);
}

mc::CaptureRing& ProbeAudioProcessor::captureRing() noexcept { return ring_; }

juce::Uuid ProbeAudioProcessor::getInstanceId() const { return instanceId_; }

int ProbeAudioProcessor::probeTagFor (const juce::Uuid& id) noexcept
{
    const auto* raw = id.getRawData();
    const auto tag = ((static_cast<unsigned> (raw[13]) & 0x0fU) << 16U)
                     | (static_cast<unsigned> (raw[14]) << 8U) | static_cast<unsigned> (raw[15]);
    return static_cast<int> (tag);
}

// Called by the plug-in wrappers to create the processor.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new ProbeAudioProcessor(); }
