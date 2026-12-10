#include "ProbeMessages.h"

namespace mc::messages
{
// TDD RED stubs: replaced by the implementation in GREEN.
juce::String handshake (const HandshakeInfo&) { return {}; }

juce::String pong (std::int64_t) { return {}; }

juce::String heartbeat (bool, std::uint64_t, std::optional<std::uint64_t>) { return {}; }

std::optional<Control> parseControl (const char*, std::size_t) { return std::nullopt; }

} // namespace mc::messages
