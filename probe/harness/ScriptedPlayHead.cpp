#include "ScriptedPlayHead.h"

#include <utility>

namespace mc::harness
{

ScriptedPlayHead::ScriptedPlayHead (Script script) : script_ (std::move (script)) {}

std::optional<ScriptedPlayHead::Block> ScriptedPlayHead::next()
{
    return std::nullopt; // TDD RED stub
}

juce::Optional<juce::AudioPlayHead::PositionInfo> ScriptedPlayHead::getPosition() const
{
    return position_;
}

} // namespace mc::harness
