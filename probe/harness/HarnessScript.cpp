#include "HarnessScript.h"

#include <cmath>
#include <limits>

namespace mc::harness
{

namespace
{
/** A JSON number that is a whole number, as an int64. */
std::optional<std::int64_t> wholeNumber (const juce::var& value)
{
    if (value.isInt() || value.isInt64())
        return static_cast<juce::int64> (value);
    if (value.isDouble())
    {
        const auto number = static_cast<double> (value);
        constexpr auto limit = static_cast<double> (std::numeric_limits<std::int64_t>::max());
        if (std::isfinite (number) && std::trunc (number) == number && std::abs (number) < limit)
            return static_cast<std::int64_t> (number);
    }
    return std::nullopt;
}

std::optional<double> number (const juce::var& value)
{
    if (value.isInt() || value.isInt64() || value.isDouble())
        return static_cast<double> (value);
    return std::nullopt;
}

/** A whole number from 1 to `max`. */
std::optional<std::int64_t> positive (const juce::var& value,
                                      std::int64_t max = std::numeric_limits<int>::max())
{
    const auto n = wholeNumber (value);
    if (! n.has_value() || *n < 1 || *n > max)
        return std::nullopt;
    return n;
}

juce::Result parseSegment (const juce::var& json, int index, int& maxBlock, Segment& segment)
{
    const auto where = "segment " + juce::String (index) + ": ";
    if (! json.isObject())
        return juce::Result::fail (where + "must be an object");

    const auto samples = positive (json["samples"], std::numeric_limits<std::int64_t>::max());
    if (! samples.has_value())
        return juce::Result::fail (where + "samples must be a whole number above 0");
    segment.samples = *samples;

    const auto tempo = number (json["tempo"]);
    if (! tempo.has_value() || ! std::isfinite (*tempo) || *tempo <= 0.0)
        return juce::Result::fail (where + "tempo must be a number above 0");
    segment.tempo = *tempo;

    if (json.hasProperty ("prepare"))
    {
        const auto prepare = positive (json["prepare"]);
        if (! prepare.has_value())
            return juce::Result::fail (where + "prepare must be a whole number above 0");
        segment.prepare = static_cast<int> (*prepare);
        maxBlock = segment.prepare;
    }

    const auto* blocks = json["blocks"].getArray();
    if (blocks == nullptr || blocks->isEmpty())
        return juce::Result::fail (where + "blocks must be a non-empty list");
    for (const auto& block : *blocks)
    {
        const auto size = positive (block);
        if (! size.has_value())
            return juce::Result::fail (where + "blocks must be whole numbers above 0");
        if (*size > maxBlock)
            return juce::Result::fail (where + "a block of " + juce::String (*size)
                                       + " is larger than the prepared max block of "
                                       + juce::String (maxBlock));
        segment.blocks.push_back (static_cast<int> (*size));
    }
    return juce::Result::ok();
}
} // namespace

juce::Result parseScript (const juce::String& json, Script& script)
{
    juce::var root;
    const auto parsed = juce::JSON::parse (json, root);
    if (parsed.failed())
        return juce::Result::fail ("script is not valid JSON: " + parsed.getErrorMessage());
    if (! root.isObject())
        return juce::Result::fail ("script must be a JSON object");

    script = Script{};

    const auto rate = number (root["sample_rate"]);
    if (! rate.has_value() || ! std::isfinite (*rate) || *rate <= 0.0)
        return juce::Result::fail ("sample_rate must be a number above 0");
    script.sampleRate = *rate;

    const auto maxBlock = positive (root["max_block"]);
    if (! maxBlock.has_value())
        return juce::Result::fail ("max_block must be a whole number above 0");
    script.maxBlock = static_cast<int> (*maxBlock);

    if (root.hasProperty ("time_in_samples"))
    {
        const auto mode = root["time_in_samples"].toString();
        if (mode == "exact")
            script.timeMode = TimeMode::exact;
        else if (mode == "live")
            script.timeMode = TimeMode::live;
        else
            return juce::Result::fail (R"(time_in_samples must be "exact" or "live")");
    }

    if (root.hasProperty ("loop"))
    {
        const auto& loop = root["loop"];
        const auto start = wholeNumber (loop["start"]);
        const auto end = wholeNumber (loop["end"]);
        if (! start.has_value() || ! end.has_value() || *start < 0 || *end <= *start)
            return juce::Result::fail ("loop needs whole numbers with 0 <= start < end");
        script.loop = Loop{ *start, *end };
    }

    const auto* segments = root["segments"].getArray();
    if (segments == nullptr || segments->isEmpty())
        return juce::Result::fail ("segments must be a non-empty list");

    auto currentMax = script.maxBlock;
    for (int i = 0; i < segments->size(); ++i)
    {
        Segment segment;
        if (const auto result = parseSegment (segments->getReference (i), i, currentMax, segment);
            result.failed())
            return result;
        script.segments.push_back (std::move (segment));
    }
    return juce::Result::ok();
}

} // namespace mc::harness
