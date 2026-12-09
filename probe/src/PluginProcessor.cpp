#include "PluginProcessor.h"

ProbeAudioProcessor::ProbeAudioProcessor()
    : AudioProcessor (BusesProperties()
                          .withInput ("Input", juce::AudioChannelSet::stereo(), true)
                          .withOutput ("Output", juce::AudioChannelSet::stereo(), true))
{
}

bool ProbeAudioProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    return layouts.getMainInputChannelSet() == juce::AudioChannelSet::stereo()
           && layouts.getMainOutputChannelSet() == juce::AudioChannelSet::stereo();
}

void ProbeAudioProcessor::prepareToPlay (double, int) {}

void ProbeAudioProcessor::releaseResources() {}

void ProbeAudioProcessor::processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&)
{
    // Pass-through: the host's buffer already holds the input, so output it unchanged.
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

void ProbeAudioProcessor::getStateInformation (juce::MemoryBlock&) {}

void ProbeAudioProcessor::setStateInformation (const void*, int) {}

// TDD RED stubs: replaced by the implementation in GREEN.
void ProbeAudioProcessor::setArmed (bool) noexcept {}

bool ProbeAudioProcessor::isArmed() const noexcept { return false; }

mc::CaptureRing& ProbeAudioProcessor::captureRing() noexcept { return ring_; }

juce::Uuid ProbeAudioProcessor::getInstanceId() const { return juce::Uuid::null(); }

int ProbeAudioProcessor::probeTagFor (const juce::Uuid&) noexcept { return -1; }

// Called by the plug-in wrappers to create the processor.
juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter() { return new ProbeAudioProcessor(); }
