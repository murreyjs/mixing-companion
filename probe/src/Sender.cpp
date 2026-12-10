#include "Sender.h"

#include "PluginProcessor.h"
#include "ProbeMessages.h"
#include "Protocol.h"

#include <algorithm>
#include <string>

#if JUCE_WINDOWS
#include <winsock2.h>
#else
#include <sys/socket.h>
#include <sys/time.h>
#endif

namespace mc
{
namespace
{
constexpr int kConnectTimeoutMs = 500;
constexpr int kFirstBackoffMs = 250;
constexpr int kMaxBackoffMs = 2000;
constexpr int kIdleWaitMs = 100;    // not prepared, or MC_PROBE_PORT=0
constexpr int kArmedPollMs = 2;     // how often an armed probe drains the ring
constexpr int kDisarmedPollMs = 50; // a disarmed probe only waits for control messages
constexpr juce::uint32 kHeartbeatMs = 1000;
constexpr std::size_t kMaxBatchBytes = std::size_t{ 1 } << 20U;

juce::uint32 nowMs() { return juce::Time::getMillisecondCounter(); }

} // namespace

void configureSocket (juce::StreamingSocket& socket)
{
    const auto handle = socket.getRawSocketHandle();
#if JUCE_WINDOWS
    const DWORD timeout = kSendTimeoutMs;
    setsockopt (static_cast<SOCKET> (handle), SOL_SOCKET, SO_SNDTIMEO,
                reinterpret_cast<const char*> (&timeout), sizeof (timeout)); // NOLINT
#else
    timeval timeout{};
    timeout.tv_sec = kSendTimeoutMs / 1000;
    setsockopt (handle, SOL_SOCKET, SO_SNDTIMEO, &timeout, sizeof (timeout));
#ifdef SO_NOSIGPIPE
    const int on = 1;
    setsockopt (handle, SOL_SOCKET, SO_NOSIGPIPE, &on, sizeof (on));
#endif
#endif
}

int ProbeSender::portFromEnvironment()
{
    const auto text = juce::SystemStats::getEnvironmentVariable ("MC_PROBE_PORT", {}).trim();
    if (text.isEmpty() || ! text.containsOnly ("0123456789") || text.length() > 5)
        return kDefaultPort;

    const auto port = text.getIntValue();
    return port <= 65535 ? port : kDefaultPort;
}

ProbeSender::ProbeSender (ProbeAudioProcessor& processor, int port)
    : juce::Thread ("MC Probe sender"), processor_ (processor), port_ (port)
{
}

ProbeSender::~ProbeSender()
{
    // Every wait in run() is short or wakes on notify(), so this returns well within a second.
    stopThread (kSendTimeoutMs + 1000);
}

void ProbeSender::start() { startThread(); }

void ProbeSender::run()
{
    int backoffMs = kFirstBackoffMs;

    while (! threadShouldExit())
    {
        processor_.restoreProbeIdParameter();

        if (port_ == 0 || ! processor_.isPrepared())
        {
            wait (kIdleWaitMs);
            continue;
        }

        if (! connect())
        {
            wait (backoffMs);
            backoffMs = std::min (backoffMs * 2, kMaxBackoffMs);
            continue;
        }

        backoffMs = kFirstBackoffMs;
        serve();
        disconnect();
    }
}

bool ProbeSender::connect()
{
    socket_.close();
    if (! socket_.connect ("127.0.0.1", port_, kConnectTimeoutMs))
        return false;

    configureSocket (socket_);
    incoming_.clear();
    outgoing_.clear();
    sentStreamGeneration_ = 0;
    sentIdentityGeneration_ = 0;
    lastSequence_.reset();
    connected_.store (true, std::memory_order_release);
    return true;
}

void ProbeSender::disconnect()
{
    // Nobody is listening, so stop capturing; the analyzer re-arms after the next handshake.
    processor_.setArmed (false);
    connected_.store (false, std::memory_order_release);
    socket_.close();
}

void ProbeSender::serve()
{
    // The handshake goes out before anything is read, so it is always the first frame.
    if (! flush())
        return;

    while (! threadShouldExit())
    {
        processor_.restoreProbeIdParameter();

        if (! readControls() || ! flush())
            return;

        // Sleeps until the analyzer sends something or the poll interval passes.
        if (socket_.waitUntilReady (true, processor_.isArmed() ? kArmedPollMs : kDisarmedPollMs)
            < 0)
            return;
    }
}

bool ProbeSender::readControls()
{
    for (;;)
    {
        const auto ready = socket_.waitUntilReady (true, 0);
        if (ready < 0)
            return false;
        if (ready == 0)
            return true;

        std::uint8_t chunk[4096];
        const auto got = socket_.read (chunk, static_cast<int> (sizeof (chunk)), false);
        if (got <= 0)
            return false; // the analyzer hung up
        incoming_.insert (incoming_.end(), chunk, chunk + got);

        std::size_t offset = 0;
        while (offset < incoming_.size())
        {
            const auto result =
                protocol::decodeFrame (incoming_.data() + offset, incoming_.size() - offset);
            if (result.error == protocol::DecodeError::truncated)
                break;

            // The analyzer only sends JSON. Anything else means the stream can't be trusted.
            if (result.error != protocol::DecodeError::none
                || result.frame.type != protocol::FrameType::json
                || ! handle (result.frame.payload, result.frame.payloadSize))
                return false;

            offset += result.consumed;
        }
        incoming_.erase (incoming_.begin(),
                         incoming_.begin() + static_cast<std::ptrdiff_t> (offset));
    }
}

bool ProbeSender::handle (const std::uint8_t* json, std::size_t size)
{
    const std::string text (json, json + size);
    const auto control = messages::parseControl (text.data(), text.size());
    if (! control.has_value())
        return false; // the probe accepts nothing outside analyzer-message.schema.json

    switch (control->type)
    {
    case messages::ControlType::arm:
    {
        // F3 has raw capture only. A features arm is refused by staying disarmed.
        if (control->mode != messages::CaptureMode::raw)
            return true;

        // Blocks left over from an earlier arm are thrown away, so the stream starts at 0.
        const juce::ScopedLock lock (processor_.streamLock());
        if (! syncStreamLocked())
            return false;
        while (! writer_.next (processor_.captureRing()).empty())
        {
        }
        lastSequence_.reset();
        lastHeartbeatMs_ = nowMs();
        processor_.setArmed (true);
        return true;
    }
    case messages::ControlType::disarm:
        processor_.setArmed (false);
        return true;
    case messages::ControlType::ping:
        return queueJson (messages::pong (control->nonce));
    case messages::ControlType::reassignId:
        // flush() sees the new identity and sends the fresh handshake.
        processor_.reassignInstanceId();
        return true;
    }
    return false;
}

bool ProbeSender::syncStreamLocked()
{
    const auto& spec = processor_.streamSpecLocked();
    const auto identity = processor_.identityGeneration();
    if (spec.generation == sentStreamGeneration_ && identity == sentIdentityGeneration_)
        return true;

    if (spec.generation != sentStreamGeneration_)
        writer_.prepare (static_cast<std::uint32_t> (spec.maxBlockSize),
                         static_cast<std::uint16_t> (spec.channelCount));

    sentStreamGeneration_ = spec.generation;
    sentIdentityGeneration_ = identity;
    return queueJson (messages::handshake (processor_.handshakeInfo (spec)));
}

bool ProbeSender::flush()
{
    const bool armed = processor_.isArmed();
    {
        // The ring is re-prepared under this lock, so it can't change while blocks are popped.
        const juce::ScopedLock lock (processor_.streamLock());
        if (! syncStreamLocked())
            return false;

        if (armed)
        {
            for (auto frame = writer_.next (processor_.captureRing()); ! frame.empty();
                 frame = writer_.next (processor_.captureRing()))
            {
                outgoing_.insert (outgoing_.end(), frame.begin(), frame.end());
                lastSequence_ = writer_.lastStamp().sequence;
                if (outgoing_.size() >= kMaxBatchBytes)
                    break;
            }
        }
    }

    if (armed && nowMs() - lastHeartbeatMs_ >= kHeartbeatMs)
    {
        lastHeartbeatMs_ = nowMs();
        if (! queueJson (
                messages::heartbeat (true, processor_.captureRing().dropCount(), lastSequence_)))
            return false;
    }

    if (outgoing_.empty())
        return true;

    const bool sent = writeAll (outgoing_.data(), outgoing_.size());
    outgoing_.clear();
    return sent;
}

bool ProbeSender::queueJson (const juce::String& json)
{
    const auto text = json.toStdString();
    const auto start = outgoing_.size();
    outgoing_.resize (start + protocol::kPrefixSize + protocol::kCommonSize + text.size());
    const auto written = protocol::encodeJsonFrame (
        text.data(), text.size(), outgoing_.data() + start, outgoing_.size() - start);
    outgoing_.resize (start + written);
    return written != 0;
}

bool ProbeSender::writeAll (const std::uint8_t* data, std::size_t size)
{
    std::size_t sent = 0;
    auto lastProgressMs = nowMs();
    while (sent < size)
    {
        if (threadShouldExit())
            return false;

        const auto ready = socket_.waitUntilReady (false, kDisarmedPollMs);
        if (ready < 0)
            return false;
        if (ready == 0)
        {
            if (nowMs() - lastProgressMs >= static_cast<juce::uint32> (kSendTimeoutMs))
                return false; // the analyzer stopped reading
            continue;
        }

        const auto chunk = static_cast<int> (std::min<std::size_t> (size - sent, 65536));
        const auto written = socket_.write (data + sent, chunk);
        if (written <= 0)
            return false; // hung up, or stalled past the send timeout
        sent += static_cast<std::size_t> (written);
        lastProgressMs = nowMs();
    }
    return true;
}

} // namespace mc
