#include "ProbeMessages.h"

#include <initializer_list>

namespace mc::messages
{
namespace
{
juce::var newMessage (const char* type)
{
    juce::var message (new juce::DynamicObject());
    message.getDynamicObject()->setProperty ("schema_version", kSchemaVersion);
    message.getDynamicObject()->setProperty ("type", type);
    return message;
}

juce::String toJson (const juce::var& message)
{
    return juce::JSON::toString (
        message, juce::JSON::FormatOptions{}.withSpacing (juce::JSON::Spacing::none));
}

// "^0\.\d+\.\d+$": the v0 schema_version pattern.
bool isV0Version (const juce::var& value)
{
    if (! value.isString())
        return false;

    const auto text = value.toString();
    if (! text.startsWith ("0."))
        return false;

    const auto parts = juce::StringArray::fromTokens (text.substring (2), ".", "");
    return parts.size() == 2 && parts[0].isNotEmpty() && parts[1].isNotEmpty()
           && parts[0].containsOnly ("0123456789") && parts[1].containsOnly ("0123456789");
}

// True when every property of `object` is one of `allowed` (additionalProperties: false).
bool onlyHas (const juce::DynamicObject& object, std::initializer_list<const char*> allowed)
{
    for (const auto& property : object.getProperties())
    {
        bool known = false;
        for (const auto* name : allowed)
            known = known || property.name.toString() == name;
        if (! known)
            return false;
    }
    return true;
}

bool isNonNegativeInteger (const juce::var& value)
{
    // juce::JSON gives whole numbers as int or int64, and anything with a '.' or 'e' as double.
    return (value.isInt() || value.isInt64()) && static_cast<juce::int64> (value) >= 0;
}

std::optional<Control> parseArm (const juce::DynamicObject& object)
{
    if (! onlyHas (object, { "schema_version", "type", "mode", "feature_schema_id" }))
        return std::nullopt;

    const auto& mode = object.getProperty ("mode");
    if (! mode.isString())
        return std::nullopt;

    const bool hasSchemaId = object.hasProperty ("feature_schema_id");
    const auto& schemaId = object.getProperty ("feature_schema_id");
    if (hasSchemaId && (! schemaId.isString() || schemaId.toString().isEmpty()))
        return std::nullopt;

    Control control;
    control.type = ControlType::arm;

    if (mode.toString() == "raw")
        control.mode = CaptureMode::raw;
    else if (mode.toString() == "features" && hasSchemaId)
        control.mode = CaptureMode::features;
    else
        return std::nullopt;

    return control;
}

std::optional<Control> parsePing (const juce::DynamicObject& object)
{
    if (! onlyHas (object, { "schema_version", "type", "nonce" }))
        return std::nullopt;

    const auto& nonce = object.getProperty ("nonce");
    if (! isNonNegativeInteger (nonce))
        return std::nullopt;

    Control control;
    control.type = ControlType::ping;
    control.nonce = static_cast<juce::int64> (nonce);
    return control;
}

std::optional<Control> parseBare (const juce::DynamicObject& object, ControlType type)
{
    if (! onlyHas (object, { "schema_version", "type" }))
        return std::nullopt;

    Control control;
    control.type = type;
    return control;
}
} // namespace

juce::String handshake (const HandshakeInfo& info)
{
    auto message = newMessage ("handshake");
    auto* object = message.getDynamicObject();
    object->setProperty ("protocol_version", 1);
    object->setProperty ("probe_instance_id", info.instanceId.toDashedString());
    object->setProperty ("probe_tag", info.probeTag);
    object->setProperty ("plugin_version", info.pluginVersion);
    object->setProperty ("os", info.os);
    object->setProperty ("format", info.format);
    object->setProperty ("host", info.host);
    object->setProperty ("sample_rate", info.sampleRate);
    object->setProperty ("channel_count", info.channelCount);
    object->setProperty ("max_block_size", info.maxBlockSize);
    object->setProperty ("supported_modes", juce::Array<juce::var>{ "raw" });
    return toJson (message);
}

juce::String pong (std::int64_t nonce)
{
    auto message = newMessage ("pong");
    message.getDynamicObject()->setProperty ("nonce", static_cast<juce::int64> (nonce));
    return toJson (message);
}

juce::String heartbeat (bool armed, std::uint64_t droppedFrames,
                        std::optional<std::uint64_t> lastSequence)
{
    auto message = newMessage ("heartbeat");
    auto* object = message.getDynamicObject();
    object->setProperty ("armed", armed);
    object->setProperty ("dropped_frames", static_cast<juce::int64> (droppedFrames));
    if (lastSequence.has_value())
        object->setProperty ("last_sequence", static_cast<juce::int64> (*lastSequence));
    return toJson (message);
}

std::optional<Control> parseControl (const char* utf8, std::size_t size)
{
    if (utf8 == nullptr || size == 0)
        return std::nullopt;

    // juce::JSON stops after the root value, so trailing text is ignored rather than rejected.
    // That can't make the probe act on a message the schema rejects: the root object is checked
    // field by field below.
    juce::var parsed;
    if (juce::JSON::parse (juce::String::fromUTF8 (utf8, static_cast<int> (size)), parsed).failed())
        return std::nullopt;

    const auto* object = parsed.getDynamicObject();
    if (object == nullptr || parsed.isArray()
        || ! isV0Version (object->getProperty ("schema_version")))
        return std::nullopt;

    const auto& type = object->getProperty ("type");
    if (! type.isString())
        return std::nullopt;

    const auto name = type.toString();
    if (name == "arm")
        return parseArm (*object);
    if (name == "disarm")
        return parseBare (*object, ControlType::disarm);
    if (name == "ping")
        return parsePing (*object);
    if (name == "reassign_id")
        return parseBare (*object, ControlType::reassignId);
    return std::nullopt;
}

} // namespace mc::messages
