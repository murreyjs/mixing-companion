// ProbeHarness: a console host for the probe with a scripted play head (F3 Phase 5,
// goals.md Decision 10).
//
//   ProbeHarness --script PLAY.json --signal SIGNAL.wav [--timeout SECONDS]
//
// It hosts the probe's processor directly, with no plug-in format, so the processor and its
// sender stream to a real analyzer (set MC_PROBE_PORT). It waits until the analyzer arms the
// probe, plays the script once in real time, feeding each block the stereo signal at the block's
// song position, then waits for the analyzer to disarm the probe. Every block's output must equal
// its input bit for bit.
//
// Exit status: 0 on success, 1 on a pass-through mismatch or a timeout, 2 for bad input.

#include "HarnessScript.h"
#include "PluginProcessor.h"
#include "ScriptedPlayHead.h"

#include <juce_audio_formats/juce_audio_formats.h>

#include <cstring>
#include <exception>
#include <iostream>
#include <limits>
#include <memory>

namespace
{
constexpr int kChannels = 2;
constexpr double kDefaultTimeoutSeconds = 60.0;
constexpr int kPollMs = 5;

int fail (int status, const juce::String& message)
{
    std::cerr << "ProbeHarness: " << message << '\n';
    return status;
}

/** The argument after `option`, or an empty string. Accepts `--option value` and
    `--option=value`. */
juce::String optionValue (const juce::ArgumentList& args, const juce::String& option)
{
    const auto index = args.indexOfOption (option);
    if (index >= 0 && index + 1 < args.size() && args[index].text == option)
        return args[index + 1].text;
    return args.getValueForOption (option);
}

/** Reads a stereo WAV into `signal`. */
juce::Result readSignal (const juce::File& file, double sampleRate,
                         juce::AudioBuffer<float>& signal)
{
    juce::WavAudioFormat wav;
    const std::unique_ptr<juce::AudioFormatReader> reader (
        wav.createReaderFor (file.createInputStream().release(), true));
    if (reader == nullptr)
        return juce::Result::fail ("can't read " + file.getFullPathName() + " as WAV");
    if (reader->numChannels != kChannels)
        return juce::Result::fail ("the signal must be stereo");
    if (! juce::approximatelyEqual (reader->sampleRate, sampleRate))
        return juce::Result::fail ("the signal's sample rate doesn't match the script");
    if (reader->lengthInSamples > std::numeric_limits<int>::max())
        return juce::Result::fail ("the signal is too long");

    const auto length = static_cast<int> (reader->lengthInSamples);
    signal.setSize (kChannels, length);
    if (! reader->read (&signal, 0, length, 0, true, true))
        return juce::Result::fail ("can't read the signal's samples");
    return juce::Result::ok();
}

/** Waits until `done` returns true, or the timeout runs out. */
template <typename Predicate>
bool waitFor (Predicate done, double timeoutSeconds)
{
    const auto deadline = juce::Time::getMillisecondCounterHiRes() + timeoutSeconds * 1000.0;
    while (! done())
    {
        if (juce::Time::getMillisecondCounterHiRes() > deadline)
            return false;
        juce::Thread::sleep (kPollMs);
    }
    return true;
}

/** The largest block the script asks for, so the block buffer never reallocates. */
int largestBlock (const mc::harness::Script& script)
{
    auto largest = script.maxBlock;
    for (const auto& segment : script.segments)
        for (const auto size : segment.blocks)
            largest = juce::jmax (largest, size);
    return largest;
}

int run (const juce::ArgumentList& args)
{
    const auto scriptPath = optionValue (args, "--script");
    const auto signalPath = optionValue (args, "--signal");
    if (scriptPath.isEmpty() || signalPath.isEmpty())
        return fail (2, "usage: ProbeHarness --script PLAY.json --signal SIGNAL.wav "
                        "[--timeout SECONDS]");
    const auto timeoutText = optionValue (args, "--timeout");
    const auto timeout =
        timeoutText.isEmpty() ? kDefaultTimeoutSeconds : timeoutText.getDoubleValue();
    if (timeout <= 0.0)
        return fail (2, "--timeout must be above 0");

    const auto scriptFile = juce::File::getCurrentWorkingDirectory().getChildFile (scriptPath);
    mc::harness::Script script;
    if (const auto result = mc::harness::parseScript (scriptFile.loadFileAsString(), script);
        result.failed())
        return fail (2, scriptFile.getFullPathName() + ": " + result.getErrorMessage());

    juce::AudioBuffer<float> signal;
    if (const auto result =
            readSignal (juce::File::getCurrentWorkingDirectory().getChildFile (signalPath),
                        script.sampleRate, signal);
        result.failed())
        return fail (2, result.getErrorMessage());

    const auto sampleRate = script.sampleRate;
    mc::harness::ScriptedPlayHead head (script);
    ProbeAudioProcessor processor;
    processor.setPlayHead (&head);
    processor.setRateAndBufferSizeDetails (sampleRate, script.maxBlock);
    processor.prepareToPlay (sampleRate, script.maxBlock);

    std::cout << "ProbeHarness: probe " << processor.getInstanceId().toDashedString()
              << " waiting to be armed\n";
    if (! waitFor ([&] { return processor.isArmed(); }, timeout))
        return fail (1, "timed out waiting for the analyzer to arm the probe");

    juce::AudioBuffer<float> buffer (kChannels, largestBlock (script));
    juce::MidiBuffer midi;
    const auto bytesPerSample = sizeof (float);
    const auto start = juce::Time::getMillisecondCounterHiRes();
    std::int64_t played = 0;
    int blocks = 0;

    while (const auto block = head.next())
    {
        if (block->prepare != 0)
        {
            processor.setRateAndBufferSizeDetails (sampleRate, block->prepare);
            processor.prepareToPlay (sampleRate, block->prepare);
        }
        if (block->songPosition + block->frames > signal.getNumSamples())
            return fail (2, "the signal is shorter than the script's song positions");

        const auto from = static_cast<int> (block->songPosition);
        const auto frames = block->frames;
        buffer.setSize (kChannels, frames, false, false, true);
        for (int ch = 0; ch < kChannels; ++ch)
            buffer.copyFrom (ch, 0, signal, ch, from, frames);

        processor.processBlock (buffer, midi);

        for (int ch = 0; ch < kChannels; ++ch)
            if (std::memcmp (buffer.getReadPointer (ch), signal.getReadPointer (ch, from),
                             bytesPerSample * static_cast<std::size_t> (frames))
                != 0)
                return fail (1, "pass-through changed block " + juce::String (blocks));

        ++blocks;
        played += frames;

        // Real-time pacing, as a host's audio callback, so the sender has to keep up.
        const auto due = start + static_cast<double> (played) * 1000.0 / sampleRate;
        const auto wait = due - juce::Time::getMillisecondCounterHiRes();
        if (wait >= 1.0)
            juce::Thread::sleep (static_cast<int> (wait));
    }

    std::cout << "ProbeHarness: played " << blocks << " blocks (" << played
              << " samples), pass-through bit-exact\n";
    if (! waitFor ([&] { return ! processor.isArmed(); }, timeout))
        return fail (1, "timed out waiting for the analyzer to disarm the probe");
    return 0;
}
} // namespace

int main (int argc, char* argv[])
{
    try
    {
        return run (juce::ArgumentList (argc, argv));
    }
    catch (const std::exception& error)
    {
        std::cerr << "ProbeHarness: " << error.what() << '\n';
    }
    catch (...)
    {
        std::cerr << "ProbeHarness: unknown error\n";
    }
    return 1;
}
