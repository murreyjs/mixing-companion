#include "PluginProcessor.h"

namespace
{
// Plug-in state: a ValueTree with these names. Bump kStateVersion on any layout change.
// Plain strings rather than juce::Identifier globals, so static initialisation can't throw.
constexpr auto kStateType = "MCProbeState";
constexpr auto kStateVersionProperty = "state_version";
constexpr auto kInstanceIdProperty = "instance_id";
constexpr int kStateVersion = 1;

// How long prepareToPlay waits for the sender to send what's left in the ring (REQ-8).
constexpr int kDrainTimeoutMs = 500;
} // namespace

ProbeAudioProcessor::ProbeAudioProcessor()
    : AudioProcessor (BusesProperties()
                          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
                          .withOutput ("Output", juce::AudioChannelSet::stereo(), true))
{
    // Probe ID: the instance tag, for the companion device to read through the Live API
    // (F3 goals.md Decision 3). It reflects the ID and is never an input. It is automatable
    // because Live 11 lists only automatable plug-in parameters (F7 goals.md Decision 2); a host
    // write, automation included, is put back by the sender thread.
    auto parameter = std::make_unique<juce::AudioParameterInt> (
        juce::ParameterID{ "probe_id", 1 }, "Probe ID", 0, kProbeTagMax, probeTagFor (instanceId_));
    probeId_ = parameter.get();
    addParameter (parameter.release());
    probeTag_.store (probeTagFor (instanceId_), std::memory_order_release);

    sender_ = std::make_unique<mc::ProbeSender> (*this, mc::ProbeSender::portFromEnvironment());
    sender_->start();
}

ProbeAudioProcessor::~ProbeAudioProcessor()
{
    // Stop the sender before anything it uses goes away.
    sender_ = nullptr;
}

bool ProbeAudioProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    return layouts.getMainInputChannelSet() == juce::AudioChannelSet::stereo()
           && layouts.getMainOutputChannelSet() == juce::AudioChannelSet::stereo();
}

void ProbeAudioProcessor::prepareToPlay (double sampleRate, int maximumExpectedSamplesPerBlock)
{
    // The host has stopped the audio thread, so the ring only empties from here. While the
    // sender is streaming, let it send the blocks already captured; prepare() discards them.
    const auto deadline = juce::Time::getMillisecondCounter() + kDrainTimeoutMs;
    while (isArmed() && sender_->isConnected() && ! ring_.isEmpty()
           && juce::Time::getMillisecondCounter() < deadline)
        juce::Thread::sleep (1);

    const auto maxBlock = juce::jmax (0, maximumExpectedSamplesPerBlock);
    const auto channels = getTotalNumInputChannels();

    const juce::ScopedLock lock (streamLock_);
    ring_.prepare (sampleRate, static_cast<std::uint32_t> (maxBlock),
                   static_cast<std::uint16_t> (channels));
    streamSpec_.sampleRate = sampleRate;
    streamSpec_.maxBlockSize = maxBlock;
    streamSpec_.channelCount = channels;
    streamSpec_.generation = streamGeneration_.load (std::memory_order_relaxed) + 1;
    streamGeneration_.store (streamSpec_.generation, std::memory_order_release);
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

    if (auto* host = getPlayHead())
    {
        if (const auto position = host->getPosition())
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
    state.setProperty (kInstanceIdProperty, getInstanceId().toDashedString(), nullptr);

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

    setInstanceId (id);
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

juce::Uuid ProbeAudioProcessor::getInstanceId() const
{
    const juce::ScopedLock lock (identityLock_);
    return instanceId_;
}

void ProbeAudioProcessor::setInstanceId (const juce::Uuid& id)
{
    {
        const juce::ScopedLock lock (identityLock_);
        instanceId_ = id;
        probeTag_.store (probeTagFor (id), std::memory_order_release);
        identityGeneration_.fetch_add (1, std::memory_order_acq_rel);
    }
    restoreProbeIdParameter();
}

bool ProbeAudioProcessor::isPrepared() const noexcept
{
    return streamGeneration_.load (std::memory_order_acquire) != 0;
}

std::uint64_t ProbeAudioProcessor::identityGeneration() const noexcept
{
    return identityGeneration_.load (std::memory_order_acquire);
}

mc::messages::HandshakeInfo ProbeAudioProcessor::handshakeInfo (const StreamSpec& spec) const
{
    mc::messages::HandshakeInfo info;
    {
        const juce::ScopedLock lock (identityLock_);
        info.instanceId = instanceId_;
        info.probeTag = probeTagFor (instanceId_);
    }
    info.pluginVersion = JucePlugin_VersionString;
#if JUCE_WINDOWS
    info.os = "windows";
#else
    info.os = "macos"; // the probe ships for macOS and Windows only
#endif
    // The schema knows only the two formats the probe ships in. Hosts without a format, such
    // as the tests and the harness host, report vst3.
    info.format = wrapperType == wrapperType_AudioUnit ? "au" : "vst3";
    info.host = juce::PluginHostType().getHostDescription();
    info.sampleRate = spec.sampleRate;
    info.channelCount = spec.channelCount;
    info.maxBlockSize = spec.maxBlockSize;
    return info;
}

void ProbeAudioProcessor::reassignInstanceId() { setInstanceId (juce::Uuid()); }

void ProbeAudioProcessor::restoreProbeIdParameter()
{
    const auto tag = probeTag_.load (std::memory_order_acquire);
    if (probeId_->get() != tag)
        *probeId_ = tag;
}

int ProbeAudioProcessor::probeTagFor (const juce::Uuid& id) noexcept
{
    const auto* raw = id.getRawData();
    const auto tag = ((static_cast<unsigned> (raw[13]) & 0x0fU) << 16U)
                     | (static_cast<unsigned> (raw[14]) << 8U) | static_cast<unsigned> (raw[15]);
    return static_cast<int> (tag);
}

// Called by the plug-in wrappers to create the processor.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new ProbeAudioProcessor(); }
