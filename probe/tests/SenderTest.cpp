// The sender thread and socket (F3 REQ-3, goals.md Decisions 1–3), against a loopback analyzer.
//
// Each test points the probe at its own ephemeral port with MC_PROBE_PORT. ctest runs the other
// processor tests with MC_PROBE_PORT=0, which keeps the sender from connecting at all.

#include "AllocationCounter.h"
#include "LoopbackServer.h"
#include "PluginProcessor.h"
#include "ProbeMessages.h"
#include "TestHelpers.h"

#include <catch2/catch_test_macros.hpp>
#include <juce_audio_processors/juce_audio_processors.h>
#include <nlohmann/json.hpp>

#include <atomic>

#if JUCE_WINDOWS
#include <winsock2.h>
#else
#include <sys/socket.h>
#include <sys/time.h>
#endif

#include <bit>
#include <chrono>
#include <memory>
#include <string>
#include <thread>
#include <vector>

using mc::test::LoopbackServer;
using mc::test::Received;
using nlohmann::json;

namespace
{
constexpr double kSampleRate = 48000.0;
constexpr int kMaxBlock = 256;
constexpr int kTimeoutMs = 3000;

template <typename Predicate>
bool waitFor (Predicate predicate, int timeoutMs = kTimeoutMs)
{
    const auto deadline = std::chrono::steady_clock::now() + std::chrono::milliseconds (timeoutMs);
    while (! predicate())
    {
        if (std::chrono::steady_clock::now() >= deadline)
            return false;
        std::this_thread::sleep_for (std::chrono::milliseconds (2));
    }
    return true;
}

json armRaw() { return { { "schema_version", "0.1.0" }, { "type", "arm" }, { "mode", "raw" } }; }
json disarm() { return { { "schema_version", "0.1.0" }, { "type", "disarm" } }; }
json reassignId() { return { { "schema_version", "0.2.0" }, { "type", "reassign_id" } }; }
json ping (std::int64_t nonce)
{
    return { { "schema_version", "0.1.0" }, { "type", "ping" }, { "nonce", nonce } };
}

// Sample i of channel ch in block `block`: distinct everywhere, so a misplaced sample shows.
float sampleValue (int block, int ch, int i)
{
    return static_cast<float> (block) * 1000.0f + static_cast<float> (ch) * 0.5f
           + static_cast<float> (i) * 1.0e-3f;
}

// A processor wired to its own loopback analyzer, as a host would set it up.
struct Session
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    LoopbackServer server;
    mc::test::ScopedEnv port{ "MC_PROBE_PORT", std::to_string (server.port()) };
    mc::test::FakePlayHead playHead;
    std::unique_ptr<ProbeAudioProcessor> processor = std::make_unique<ProbeAudioProcessor>();
    int blocksProcessed = 0;

    Session() { processor->setPlayHead (&playHead); }

    /** prepareToPlay, then accept the probe's connection and read its handshake. */
    json prepareAndConnect (double rate = kSampleRate, int maxBlock = kMaxBlock)
    {
        REQUIRE (server.isListening());
        processor->prepareToPlay (rate, maxBlock);
        REQUIRE (server.accept (kTimeoutMs));
        auto handshake = server.readFrame (kTimeoutMs);
        REQUIRE (handshake.has_value());
        REQUIRE (handshake->isJson ("handshake"));
        return handshake->message;
    }

    /** The next audio frame, skipping heartbeats. Any other message is a failure. */
    Received nextAudio()
    {
        auto frame = server.readFrame (kTimeoutMs);
        while (frame && frame->isJson ("heartbeat"))
            frame = server.readFrame (kTimeoutMs);
        REQUIRE (frame.has_value());
        REQUIRE (frame->isAudio());
        return *frame;
    }

    void arm()
    {
        REQUIRE (server.sendJson (armRaw()));
        REQUIRE (waitFor ([this] { return processor->isArmed(); }));
    }

    /** Runs one stereo block through processBlock, stamped at `time`. */
    /** The stereo buffer block number `block` carries. */
    static juce::AudioBuffer<float> makeBlock (int block, int frames)
    {
        juce::AudioBuffer<float> buffer (2, frames);
        for (int ch = 0; ch < 2; ++ch)
            for (int i = 0; i < frames; ++i)
                buffer.setSample (ch, i, sampleValue (block, ch, i));
        return buffer;
    }

    /** Runs a prepared block through processBlock, stamped at `time`. Allocates nothing itself. */
    void run (juce::AudioBuffer<float>& buffer, juce::int64 time)
    {
        playHead.set (time, static_cast<double> (time) / 24000.0, 120.0, true);
        processor->processBlock (buffer, midi);
        ++blocksProcessed;
    }

    /** Builds and runs the next block. */
    void processBlock (int frames, juce::int64 time)
    {
        auto buffer = makeBlock (blocksProcessed, frames);
        run (buffer, time);
    }

    juce::MidiBuffer midi;
};

// Checks an audio frame against the block processBlock(frames, time) sent as block `block`.
void checkAudio (const Received& frame, std::uint64_t sequence, int block, int frames,
                 juce::int64 time)
{
    REQUIRE (frame.isAudio());
    CHECK (frame.header.sequence == sequence);
    CHECK (frame.header.timeInSamples == time);
    CHECK (frame.header.ppqPosition == static_cast<double> (time) / 24000.0);
    CHECK (frame.header.tempo == 120.0);
    CHECK (frame.header.isPlaying);
    REQUIRE (frame.header.frameCount == static_cast<std::uint32_t> (frames));
    REQUIRE (frame.header.channelCount == 2);

    for (int i = 0; i < frames; ++i)
        for (int ch = 0; ch < 2; ++ch)
            REQUIRE (std::bit_cast<std::uint32_t> (frame.samples[static_cast<size_t> (i * 2 + ch)])
                     == std::bit_cast<std::uint32_t> (sampleValue (block, ch, i)));
}
} // namespace

TEST_CASE ("the probe doesn't connect before prepareToPlay", "[sender]")
{
    Session session;
    CHECK_FALSE (session.server.accept (500));
}

TEST_CASE ("the probe connects after prepareToPlay and sends its handshake first", "[sender]")
{
    Session session;
    const auto handshake = session.prepareAndConnect();
    const auto id = session.processor->getInstanceId();

    CHECK (handshake["schema_version"] == mc::messages::kSchemaVersion);
    CHECK (handshake["protocol_version"] == 1);
    CHECK (handshake["probe_instance_id"] == id.toDashedString().toStdString());
    CHECK (handshake["probe_tag"] == ProbeAudioProcessor::probeTagFor (id));
    CHECK (handshake["sample_rate"].get<double>() == kSampleRate);
    CHECK (handshake["channel_count"] == 2);
    CHECK (handshake["max_block_size"] == kMaxBlock);
    CHECK (handshake["supported_modes"] == json::array ({ "raw" }));
#if JUCE_MAC
    CHECK (handshake["os"] == "macos");
#elif JUCE_WINDOWS
    CHECK (handshake["os"] == "windows");
#endif
    const auto format = handshake["format"].get<std::string>();
    CHECK ((format == "vst3" || format == "au"));
    CHECK (handshake["plugin_version"] == JucePlugin_VersionString);
    CHECK (handshake.contains ("host"));
}

TEST_CASE ("a disarmed probe sends nothing after its handshake", "[sender]")
{
    Session session;
    session.prepareAndConnect();

    for (int b = 0; b < 4; ++b)
        session.processBlock (kMaxBlock, juce::int64{ b } * kMaxBlock);

    // No audio, and no heartbeat while disarmed (goals.md NFR "Idle cost").
    CHECK_FALSE (session.server.readFrame (1500).has_value());
}

TEST_CASE ("arm streams one bit-exact audio frame per block from sequence 0", "[sender]")
{
    Session session;
    session.prepareAndConnect();

    // Blocks before arm are never sent.
    session.processBlock (kMaxBlock, 0);
    session.arm();

    const std::vector<int> sizes{ kMaxBlock, 1, 100, kMaxBlock, 37 };
    std::vector<juce::int64> times;
    std::vector<juce::AudioBuffer<float>> buffers;
    juce::int64 time = 1000;
    for (size_t n = 0; n < sizes.size(); ++n)
    {
        times.push_back (time);
        buffers.push_back (Session::makeBlock (static_cast<int> (n) + 1, sizes[n]));
        time += sizes[n];
    }

    {
        // The sender runs on its own thread; the audio thread still never allocates.
        mc::test::ScopedAllocationCount allocations;
        for (size_t n = 0; n < sizes.size(); ++n)
            session.run (buffers[n], times[n]);
        CHECK (allocations.count() == 0);
    }

    for (size_t n = 0; n < sizes.size(); ++n)
        checkAudio (session.nextAudio(), n, static_cast<int> (n) + 1, sizes[n], times[n]);
}

TEST_CASE ("disarm stops the stream", "[sender]")
{
    Session session;
    session.prepareAndConnect();
    session.arm();
    session.processBlock (kMaxBlock, 0);
    checkAudio (session.nextAudio(), 0, 0, kMaxBlock, 0);

    REQUIRE (session.server.sendJson (disarm()));
    REQUIRE (waitFor ([&] { return ! session.processor->isArmed(); }));
    for (int b = 0; b < 3; ++b)
        session.processBlock (kMaxBlock, juce::int64{ b + 1 } * kMaxBlock);

    // The next thing after any heartbeat is the pong: no audio frame in between.
    REQUIRE (session.server.sendJson (ping (9)));
    const auto pong = session.server.readMessage ("pong", kTimeoutMs);
    REQUIRE (pong.has_value());
    CHECK (pong->message["nonce"] == 9);
}

TEST_CASE ("ping gets a pong with the same nonce", "[sender]")
{
    Session session;
    session.prepareAndConnect();

    constexpr std::int64_t nonce = std::int64_t{ 1'099'511'627'776 } + 3; // 2^40 + 3;
    REQUIRE (session.server.sendJson (ping (nonce)));
    const auto pong = session.server.readMessage ("pong", kTimeoutMs);
    REQUIRE (pong.has_value());
    CHECK (pong->message["nonce"].get<std::int64_t>() == nonce);
    CHECK (pong->message["schema_version"] == mc::messages::kSchemaVersion);
}

TEST_CASE ("an armed probe sends a heartbeat about once a second", "[sender]")
{
    Session session;
    session.prepareAndConnect();
    session.arm();
    session.processBlock (kMaxBlock, 0);
    session.processBlock (kMaxBlock, kMaxBlock);

    // Two heartbeats, roughly a second apart, the later one after both audio frames.
    std::vector<json> heartbeats;
    std::vector<std::chrono::steady_clock::time_point> when;
    while (heartbeats.size() < 2)
    {
        auto frame = session.server.readFrame (2500);
        REQUIRE (frame.has_value());
        if (frame->isJson ("heartbeat"))
        {
            heartbeats.push_back (frame->message);
            when.push_back (std::chrono::steady_clock::now());
        }
    }

    const auto gap = std::chrono::duration_cast<std::chrono::milliseconds> (when[1] - when[0]);
    CHECK (gap.count() >= 700);
    CHECK (gap.count() <= 1500);

    const auto& latest = heartbeats[1];
    CHECK (latest["schema_version"] == mc::messages::kSchemaVersion);
    CHECK (latest["armed"] == true);
    CHECK (latest["dropped_frames"] == 0);
    CHECK (latest["last_sequence"] == 1);
}

TEST_CASE ("an arm in features mode is refused", "[sender]")
{
    Session session;
    session.prepareAndConnect();

    REQUIRE (session.server.sendJson ({ { "schema_version", "0.1.0" },
                                        { "type", "arm" },
                                        { "mode", "features" },
                                        { "feature_schema_id", "f11-v1" } }));
    REQUIRE (session.server.sendJson (ping (1)));
    REQUIRE (session.server.readMessage ("pong", kTimeoutMs).has_value());
    CHECK_FALSE (session.processor->isArmed());
}

TEST_CASE ("when the analyzer goes away the probe disarms and reconnects", "[sender]")
{
    Session session;
    const auto first = session.prepareAndConnect();
    session.arm();

    session.server.dropClient();
    REQUIRE (waitFor ([&] { return ! session.processor->isArmed(); }));

    REQUIRE (session.server.accept (kTimeoutMs));
    const auto again = session.server.readFrame (kTimeoutMs);
    REQUIRE (again.has_value());
    REQUIRE (again->isJson ("handshake"));
    CHECK (again->message["probe_instance_id"] == first["probe_instance_id"]);
}

TEST_CASE ("the probe's socket can't raise SIGPIPE and can't block for ever", "[sender]")
{
    // On macOS a write to a socket the analyzer closed raises SIGPIPE, which would kill the host.
    // The race is too narrow to hit reliably from outside, so the options are checked directly.
    juce::ScopedJuceInitialiser_GUI juceInit;
    LoopbackServer server;
    REQUIRE (server.isListening());

    juce::StreamingSocket socket;
    REQUIRE (socket.connect ("127.0.0.1", server.port(), 1000));
    mc::configureSocket (socket);
    const auto handle = socket.getRawSocketHandle();

#if JUCE_WINDOWS
    DWORD timeout = 0;
    int length = sizeof (timeout);
    REQUIRE (getsockopt (static_cast<SOCKET> (handle), SOL_SOCKET, SO_SNDTIMEO,
                         reinterpret_cast<char*> (&timeout), &length) // NOLINT
             == 0);
    CHECK (static_cast<int> (timeout) == mc::kSendTimeoutMs);
#else
    timeval timeout{};
    socklen_t length = sizeof (timeout);
    REQUIRE (getsockopt (handle, SOL_SOCKET, SO_SNDTIMEO, &timeout, &length) == 0);
    CHECK (timeout.tv_sec * 1000 + timeout.tv_usec / 1000 == mc::kSendTimeoutMs);
#endif

#if JUCE_MAC
    int noSigPipe = 0;
    length = sizeof (noSigPipe);
    REQUIRE (getsockopt (handle, SOL_SOCKET, SO_NOSIGPIPE, &noSigPipe, &length) == 0);
    CHECK (noSigPipe != 0);
#endif
}

TEST_CASE ("an invalid frame from the analyzer drops the connection", "[sender]")
{
    Session session;
    session.prepareAndConnect();

    auto bad = LoopbackServer::encode (R"({"schema_version":"0.1.0","type":"disarm"})");
    bad[4] = 'X'; // magic
    REQUIRE (session.server.sendRaw (bad));

    // The probe hangs up and comes back with a fresh handshake.
    REQUIRE (session.server.accept (kTimeoutMs));
    const auto again = session.server.readFrame (kTimeoutMs);
    REQUIRE (again.has_value());
    CHECK (again->isJson ("handshake"));
}

TEST_CASE ("an unknown control message drops the connection", "[sender]")
{
    Session session;
    session.prepareAndConnect();
    session.arm();

    REQUIRE (session.server.sendJson ({ { "schema_version", "0.1.0" }, { "type", "set_volume" } }));

    REQUIRE (session.server.accept (kTimeoutMs));
    const auto again = session.server.readFrame (kTimeoutMs);
    REQUIRE (again.has_value());
    CHECK (again->isJson ("handshake"));
    CHECK_FALSE (session.processor->isArmed());
}

TEST_CASE ("reassign_id gives the probe a new UUID, tag and handshake", "[sender]")
{
    Session session;
    const auto first = session.prepareAndConnect();
    const auto oldId = session.processor->getInstanceId();

    REQUIRE (session.server.sendJson (reassignId()));
    const auto handshake = session.server.readMessage ("handshake", kTimeoutMs);
    REQUIRE (handshake.has_value());

    const auto newId = session.processor->getInstanceId();
    CHECK (newId != oldId);
    CHECK_FALSE (newId.isNull());
    CHECK (handshake->message["probe_instance_id"] == newId.toDashedString().toStdString());
    CHECK (handshake->message["probe_tag"] == ProbeAudioProcessor::probeTagFor (newId));

    auto* parameter = mc::test::probeIdParameter (*session.processor);
    REQUIRE (parameter != nullptr);
    CHECK (waitFor ([&] { return parameter->get() == ProbeAudioProcessor::probeTagFor (newId); }));

    // The new ID is what the plug-in state saves.
    juce::MemoryBlock state;
    session.processor->getStateInformation (state);
    mc::test::ScopedEnv noSender ("MC_PROBE_PORT", "0");
    ProbeAudioProcessor restored;
    restored.setStateInformation (state.getData(), static_cast<int> (state.getSize()));
    CHECK (restored.getInstanceId() == newId);
}

TEST_CASE ("re-preparing while armed sends every block, a new handshake, then new blocks",
           "[sender]")
{
    Session session;
    session.prepareAndConnect();
    session.arm();

    for (int b = 0; b < 4; ++b)
        session.processBlock (kMaxBlock, juce::int64{ b } * kMaxBlock);

    // The host stops audio and re-prepares with a larger block, then carries on.
    session.processor->prepareToPlay (kSampleRate, 1024);
    session.processBlock (1024, juce::int64{ 4 } * kMaxBlock);
    session.processBlock (1024, juce::int64{ 4 } * kMaxBlock + 1024);

    for (std::uint64_t n = 0; n < 4; ++n)
        checkAudio (session.nextAudio(), n, static_cast<int> (n), kMaxBlock,
                    static_cast<juce::int64> (n) * kMaxBlock);

    const auto handshake = session.server.readMessage ("handshake", kTimeoutMs);
    REQUIRE (handshake.has_value());
    CHECK (handshake->message["max_block_size"] == 1024);
    CHECK (session.processor->isArmed());

    for (std::uint64_t n = 4; n < 6; ++n)
        checkAudio (session.nextAudio(), n, static_cast<int> (n), 1024,
                    juce::int64{ 4 } * kMaxBlock + static_cast<juce::int64> (n - 4) * 1024);
}

TEST_CASE ("a host write to Probe ID is put back", "[sender]")
{
    juce::ScopedJuceInitialiser_GUI juceInit;
    mc::test::ScopedEnv noSender ("MC_PROBE_PORT", "0");
    ProbeAudioProcessor processor;

    auto* parameter = mc::test::probeIdParameter (processor);
    REQUIRE (parameter != nullptr);
    const auto tag = ProbeAudioProcessor::probeTagFor (processor.getInstanceId());

    // The sender may put the tag back before this thread can read the write back, so a
    // listener records that the write happened.
    struct WriteSeen final : juce::AudioProcessorParameter::Listener
    {
        float target = 0.0f;
        std::atomic<bool> seen{ false };
        void parameterValueChanged (int, float value) override
        {
            if (juce::exactlyEqual (value, target))
                seen.store (true);
        }
        void parameterGestureChanged (int, bool) override {}
    } listener;

    const auto wrong = tag == 0 ? 1 : 0;
    listener.target = parameter->convertTo0to1 (static_cast<float> (wrong));
    parameter->addListener (&listener);
    parameter->setValueNotifyingHost (listener.target);
    CHECK (listener.seen.load());

    CHECK (waitFor ([&] { return parameter->get() == tag; }, 1500));
    parameter->removeListener (&listener);
}

TEST_CASE ("the probe shuts down promptly whatever the sender is doing", "[sender]")
{
    using clock = std::chrono::steady_clock;
    const auto destroyTime = [] (std::unique_ptr<ProbeAudioProcessor>& processor)
    {
        const auto start = clock::now();
        processor = nullptr;
        return std::chrono::duration_cast<std::chrono::milliseconds> (clock::now() - start).count();
    };

    SECTION ("connected and armed")
    {
        Session session;
        session.prepareAndConnect();
        session.arm();
        CHECK (destroyTime (session.processor) < 1000);
    }

    SECTION ("waiting to reconnect")
    {
        Session session;
        session.prepareAndConnect();
        session.server.close();
        std::this_thread::sleep_for (std::chrono::milliseconds (300));
        CHECK (destroyTime (session.processor) < 1000);
    }
}
