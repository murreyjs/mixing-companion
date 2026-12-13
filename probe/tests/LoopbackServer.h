#pragma once

// A stand-in analyzer for the sender tests: a TCP listener on 127.0.0.1 with an ephemeral port,
// which accepts one probe at a time and reads and writes PROTOCOL.md frames.

#include "Protocol.h"

#include <juce_core/juce_core.h>
#include <nlohmann/json.hpp>

#include <cstdint>
#include <cstdlib>
#include <memory>
#include <optional>
#include <string>
#include <vector>

namespace mc::test
{

/** Sets an environment variable for its lifetime, then restores the old value. */
class ScopedEnv
{
public:
    ScopedEnv (const char* name, const std::string& value) : name_ (name)
    {
        // Tests set the environment from the test thread only, before any processor reads it.
        if (const char* old = std::getenv (name)) // NOLINT(concurrency-mt-unsafe)
            old_ = old;
        set (value.c_str());
    }

    ~ScopedEnv() { set (old_ ? old_->c_str() : nullptr); }

    ScopedEnv (const ScopedEnv&) = delete;
    ScopedEnv& operator= (const ScopedEnv&) = delete;
    ScopedEnv (ScopedEnv&&) = delete;
    ScopedEnv& operator= (ScopedEnv&&) = delete;

private:
    void set (const char* value)
    {
#ifdef _WIN32
        _putenv_s (name_, value != nullptr ? value : "");
#else
        if (value != nullptr)
            setenv (name_, value, 1); // NOLINT(concurrency-mt-unsafe)
        else
            unsetenv (name_); // NOLINT(concurrency-mt-unsafe)
#endif
    }

    const char* name_;
    std::optional<std::string> old_;
};

/** One received frame, copied out of the stream. */
struct Received
{
    mc::protocol::FrameType type = mc::protocol::FrameType::json;
    nlohmann::json message;           // JSON frames
    mc::protocol::AudioHeader header; // audio frames
    std::vector<float> samples;       // audio frames, interleaved

    bool isJson (const char* messageType) const
    {
        return type == mc::protocol::FrameType::json && message.value ("type", "") == messageType;
    }
    bool isAudio() const { return type == mc::protocol::FrameType::audio; }
};

class LoopbackServer
{
public:
    LoopbackServer() { listening_ = listener_.createListener (0, "127.0.0.1"); }

    bool isListening() const { return listening_; }
    int port() const { return listener_.getBoundPort(); }

    /** Waits for the next probe to connect, replacing any current one. */
    bool accept (int timeoutMs)
    {
        if (listener_.waitUntilReady (true, timeoutMs) != 1)
            return false;
        client_.reset (listener_.waitForNextConnection());
        buffer_.clear();
        return client_ != nullptr && client_->isConnected();
    }

    /** Closes the current connection, as an analyzer that quits would. */
    void dropClient()
    {
        client_.reset();
        buffer_.clear();
    }

    /** Closes the listener too, so new connections are refused. */
    void close()
    {
        dropClient();
        listener_.close();
        listening_ = false;
    }

    /** Reads the next frame, waiting up to timeoutMs. Nothing on timeout, close or a bad frame. */
    std::optional<Received> readFrame (int timeoutMs)
    {
        const auto deadline =
            juce::Time::getMillisecondCounter() + static_cast<juce::uint32> (timeoutMs);

        for (;;)
        {
            if (! buffer_.empty())
            {
                const auto result = mc::protocol::decodeFrame (buffer_.data(), buffer_.size());
                if (result.error == mc::protocol::DecodeError::none)
                {
                    auto frame = copy (result.frame);
                    buffer_.erase (buffer_.begin(),
                                   buffer_.begin() + static_cast<std::ptrdiff_t> (result.consumed));
                    return frame;
                }
                if (result.error != mc::protocol::DecodeError::truncated)
                    return std::nullopt;
            }

            const auto now = juce::Time::getMillisecondCounter();
            if (client_ == nullptr || now >= deadline)
                return std::nullopt;

            const auto ready = client_->waitUntilReady (true, static_cast<int> (deadline - now));
            if (ready != 1)
                return std::nullopt;

            std::uint8_t chunk[65536];
            const auto got = client_->read (chunk, static_cast<int> (sizeof (chunk)), false);
            if (got <= 0)
                return std::nullopt; // closed
            buffer_.insert (buffer_.end(), chunk, chunk + got);
        }
    }

    /** Reads frames until a JSON message of `messageType`, skipping heartbeats (and audio frames
        when skipAudio is set). Anything else first is a failure. */
    std::optional<Received> readMessage (const char* messageType, int timeoutMs,
                                         bool skipAudio = false)
    {
        const auto deadline =
            juce::Time::getMillisecondCounter() + static_cast<juce::uint32> (timeoutMs);
        for (;;)
        {
            const auto now = juce::Time::getMillisecondCounter();
            if (now >= deadline)
                return std::nullopt;
            auto frame = readFrame (static_cast<int> (deadline - now));
            if (! frame)
                return std::nullopt;
            if (frame->isJson (messageType))
                return frame;
            if (frame->isJson ("heartbeat") || (skipAudio && frame->isAudio()))
                continue;
            return std::nullopt;
        }
    }

    bool sendJson (const nlohmann::json& message) { return sendRaw (encode (message.dump())); }

    bool sendRaw (const std::vector<std::uint8_t>& bytes)
    {
        return client_ != nullptr
               && client_->write (bytes.data(), static_cast<int> (bytes.size()))
                      == static_cast<int> (bytes.size());
    }

    static std::vector<std::uint8_t> encode (const std::string& json)
    {
        std::vector<std::uint8_t> out (json.size() + 12);
        out.resize (
            mc::protocol::encodeJsonFrame (json.data(), json.size(), out.data(), out.size()));
        return out;
    }

private:
    static Received copy (const mc::protocol::Frame& frame)
    {
        Received out;
        out.type = frame.type;
        if (frame.type == mc::protocol::FrameType::json)
        {
            out.message = nlohmann::json::parse (
                std::string (frame.payload, frame.payload + frame.payloadSize), nullptr, false);
            return out;
        }
        out.header = frame.audio;
        out.samples.resize (frame.payloadSize / sizeof (float));
        for (std::size_t i = 0; i < out.samples.size(); ++i)
            out.samples[i] = mc::protocol::sample (frame, i);
        return out;
    }

    juce::StreamingSocket listener_;
    std::unique_ptr<juce::StreamingSocket> client_;
    std::vector<std::uint8_t> buffer_;
    bool listening_ = false;
};

} // namespace mc::test
