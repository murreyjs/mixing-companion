#pragma once

// The probe's sender thread (F3 REQ-3, goals.md Decisions 1 and 2).
//
// It connects to the analyzer on 127.0.0.1 as a TCP client, sends the handshake, obeys arm,
// disarm, ping and reassign_id, drains the capture ring into one audio frame per block, and sends
// a heartbeat about once a second while armed. It reconnects with backoff (0.25 s doubling to
// 2 s) and disarms whenever the connection drops. It is the capture ring's only consumer.
//
// It also puts the Probe ID parameter back when a host writes to it, automation included (the
// parameter is automatable so Live 11 lists it, F7 goals.md Decision 2). That runs on this thread
// and never on the audio thread.

#include "AudioFrameWriter.h"

#include <juce_core/juce_core.h>

#include <atomic>
#include <cstdint>
#include <optional>
#include <vector>

class ProbeAudioProcessor;

namespace mc
{

/** An analyzer that stops reading for this long is dropped. */
inline constexpr int kSendTimeoutMs = 2000;

/** Sets the socket options JUCE doesn't: SO_NOSIGPIPE on macOS, so a write after the analyzer
    hangs up returns an error instead of raising SIGPIPE and killing the host, and a send timeout
    of kSendTimeoutMs, so a stalled analyzer can't block the sender (and the plug-in's
    destruction) for ever. Call it on a connected socket. */
void configureSocket (juce::StreamingSocket& socket);

class ProbeSender final : private juce::Thread
{
public:
    /** The analyzer's default port (goals.md Decision 1). */
    static constexpr int kDefaultPort = 47800;

    /** MC_PROBE_PORT if it's a valid port, else kDefaultPort. 0 means never connect. */
    static int portFromEnvironment();

    ProbeSender (ProbeAudioProcessor& processor, int port);
    ~ProbeSender() override;

    ProbeSender (const ProbeSender&) = delete;
    ProbeSender& operator= (const ProbeSender&) = delete;
    ProbeSender (ProbeSender&&) = delete;
    ProbeSender& operator= (ProbeSender&&) = delete;

    void start();

    /** True while connected to an analyzer, so ring contents will be sent. Any thread. */
    bool isConnected() const noexcept { return connected_.load (std::memory_order_acquire); }

private:
    void run() override;

    bool connect();
    void disconnect();
    void serve();

    bool readControls();
    bool handle (const std::uint8_t* json, std::size_t size);
    bool syncStreamLocked();
    bool flush();
    bool queueJson (const juce::String& json);
    bool writeAll (const std::uint8_t* data, std::size_t size);

    ProbeAudioProcessor& processor_;
    const int port_;

    juce::StreamingSocket socket_;
    std::atomic<bool> connected_{ false };

    AudioFrameWriter writer_;
    std::vector<std::uint8_t> incoming_;
    std::vector<std::uint8_t> outgoing_;

    // What the analyzer has been told: a new handshake goes out when either generation moves.
    std::uint64_t sentStreamGeneration_ = 0;
    std::uint64_t sentIdentityGeneration_ = 0;
    std::optional<std::uint64_t> lastSequence_;
    juce::uint32 lastHeartbeatMs_ = 0;
};

} // namespace mc
