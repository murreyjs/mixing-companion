// Harness script parsing (F3 Phase 5, goals.md Decision 10).

#include "HarnessScript.h"

#include <catch2/catch_test_macros.hpp>

using mc::harness::parseScript;
using mc::harness::Script;
using mc::harness::TimeMode;

namespace
{
Script parsed (const char* json)
{
    Script script;
    const auto result = parseScript (json, script);
    INFO (result.getErrorMessage());
    REQUIRE (result.wasOk());
    return script;
}

juce::String failure (const char* json)
{
    Script script;
    const auto result = parseScript (json, script);
    REQUIRE (result.failed());
    return result.getErrorMessage();
}
} // namespace

TEST_CASE ("A full script parses", "[harness][script]")
{
    const auto script = parsed (R"({
        "sample_rate": 48000,
        "max_block": 512,
        "time_in_samples": "live",
        "loop": { "start": 0, "end": 96000 },
        "segments": [
            { "samples": 96000, "tempo": 120, "blocks": [512] },
            { "samples": 48000, "tempo": 97.5, "blocks": [64, 1024], "prepare": 1024 }
        ]
    })");

    CHECK (script.sampleRate == 48000.0);
    CHECK (script.maxBlock == 512);
    CHECK (script.timeMode == TimeMode::live);
    REQUIRE (script.loop.has_value());
    CHECK (script.loop->start == 0);
    CHECK (script.loop->end == 96000);
    REQUIRE (script.segments.size() == 2);
    CHECK (script.segments[0].samples == 96000);
    CHECK (script.segments[0].tempo == 120.0);
    CHECK (script.segments[0].blocks == std::vector<int>{ 512 });
    CHECK (script.segments[0].prepare == 0);
    CHECK (script.segments[1].tempo == 97.5);
    CHECK (script.segments[1].blocks == std::vector<int>{ 64, 1024 });
    CHECK (script.segments[1].prepare == 1024);
}

TEST_CASE ("Optional script fields have defaults", "[harness][script]")
{
    const auto script = parsed (R"({
        "sample_rate": 44100, "max_block": 256,
        "segments": [ { "samples": 1000, "tempo": 120, "blocks": [256] } ]
    })");

    CHECK (script.timeMode == TimeMode::exact);
    CHECK_FALSE (script.loop.has_value());
}

TEST_CASE ("Bad scripts are refused with a reason", "[harness][script]")
{
    CHECK (failure ("not json").isNotEmpty());
    CHECK (failure ("[]").isNotEmpty());

    // Missing or out-of-range top-level fields.
    CHECK (failure (R"({ "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("sample_rate"));
    CHECK (failure (R"({ "sample_rate": 0, "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("sample_rate"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 0,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("max_block"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256, "segments": [] })")
               .contains ("segments"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256, "time_in_samples": "beats",
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("time_in_samples"));

    // Loops.
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256, "loop": { "start": 10, "end": 10 },
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("loop"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256, "loop": { "start": -1, "end": 10 },
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1] } ] })")
               .contains ("loop"));

    // Segments.
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 0, "tempo": 120, "blocks": [1] } ] })")
               .contains ("samples"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 0, "blocks": [1] } ] })")
               .contains ("tempo"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [] } ] })")
               .contains ("blocks"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [0] } ] })")
               .contains ("blocks"));
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 1, "tempo": 120, "blocks": [1], "prepare": 0 } ] })")
               .contains ("prepare"));
}

TEST_CASE ("A block may not exceed the maximum the processor was prepared with",
           "[harness][script]")
{
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 256,
        "segments": [ { "samples": 1000, "tempo": 120, "blocks": [512] } ] })")
               .contains ("max"));

    // A prepare raises the maximum for its own segment and the ones after it...
    const auto script = parsed (R"({ "sample_rate": 48000, "max_block": 256, "segments": [
        { "samples": 1000, "tempo": 120, "blocks": [256] },
        { "samples": 1000, "tempo": 120, "blocks": [1024], "prepare": 1024 },
        { "samples": 1000, "tempo": 120, "blocks": [1024] } ] })");
    CHECK (script.segments.size() == 3);

    // ...and can lower it again.
    CHECK (failure (R"({ "sample_rate": 48000, "max_block": 1024, "segments": [
        { "samples": 1000, "tempo": 120, "blocks": [64], "prepare": 64 },
        { "samples": 1000, "tempo": 120, "blocks": [128] } ] })")
               .contains ("max"));
}

TEST_CASE ("The end-to-end scripts parse", "[harness][script]")
{
    const juce::File dir (MC_E2E_SCRIPTS_DIR);
    const auto files = dir.findChildFiles (juce::File::findFiles, false, "*.json");
    REQUIRE (files.size() >= 2);

    for (const auto& file : files)
    {
        INFO (file.getFileName());
        Script script;
        const auto result = parseScript (file.loadFileAsString(), script);
        INFO (result.getErrorMessage());
        CHECK (result.wasOk());
    }
}
