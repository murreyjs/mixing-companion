#pragma once

// JSON messages between the probe and the analyzer (schemas/probe-protocol/v0, F3 REQ-3).
//
// The builders make the probe → analyzer messages, and parseControl reads the analyzer → probe
// ones. They're kept apart from the socket so they can be tested on their own. They allocate, so
// they run on the sender thread, never on the audio thread.

#include <juce_core/juce_core.h>

#include <cstddef>
#include <cstdint>
#include <optional>

namespace mc::messages
{
/** schema_version of the messages the probe sends: 0.2.0 adds probe_tag (goals.md Decision 3). */
inline constexpr const char* kSchemaVersion = "0.2.0";

struct HandshakeInfo
{
    juce::Uuid instanceId;
    int probeTag = 0;
    juce::String pluginVersion;
    juce::String os;     ///< "macos" or "windows"
    juce::String format; ///< "vst3" or "au"
    juce::String host;
    double sampleRate = 0.0;
    int channelCount = 0;
    int maxBlockSize = 0;
};

/** The handshake, the first message after connecting. supported_modes is ["raw"] in F3. */
juce::String handshake (const HandshakeInfo& info);

/** The answer to a ping. */
juce::String pong (std::int64_t nonce);

/** The periodic status message. last_sequence is left out before the first audio frame. */
juce::String heartbeat (bool armed, std::uint64_t droppedFrames,
                        std::optional<std::uint64_t> lastSequence);

enum class ControlType : std::uint8_t
{
    arm,
    disarm,
    ping,
    reassignId,
};

enum class CaptureMode : std::uint8_t
{
    raw,
    features,
};

struct Control
{
    ControlType type = ControlType::ping;
    CaptureMode mode = CaptureMode::raw; ///< arm only
    std::int64_t nonce = 0;              ///< ping only
};

/** Parses one analyzer → probe message (analyzer-message.schema.json). Returns nothing for
    anything the schema rejects: bad JSON, an unknown type, a missing or extra field, or a value
    out of range. Two juce::JSON leniencies remain: text after the root object is ignored, and a
    nonce beyond 64 bits wraps. */
std::optional<Control> parseControl (const char* utf8, std::size_t size);

} // namespace mc::messages
