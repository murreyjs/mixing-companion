// Probe JSON messages (F3 REQ-3) against the shared contract fixtures in schemas/fixtures/.
//
// The builders must reproduce the valid fixtures exactly (compared as parsed JSON, so key order
// and number spelling don't matter). The control parser must accept every valid analyzer → probe
// fixture and reject every invalid one, so the probe obeys only what the schema allows.

#include "ProbeMessages.h"

#include <catch2/catch_test_macros.hpp>
#include <juce_core/juce_core.h>
#include <nlohmann/json.hpp>

#include <string>
#include <vector>

using nlohmann::json;
namespace msg = mc::messages;

namespace
{
juce::File probeFixtures (const char* validity)
{
    return juce::File (MC_FIXTURES_DIR).getChildFile (validity).getChildFile ("probe-protocol/v0");
}

json readJson (const juce::File& file)
{
    return json::parse (file.loadFileAsString().toStdString());
}

json parsed (const juce::String& text)
{
    REQUIRE (text.isNotEmpty());
    return json::parse (text.toStdString());
}

std::vector<juce::File> casesIn (const juce::File& folder)
{
    auto files = folder.findChildFiles (juce::File::findFiles, false, "*.json");
    files.removeIf ([] (const juce::File& f) { return f.getFileName() == "cases.json"; });
    files.sort();
    REQUIRE_FALSE (files.isEmpty());
    return { files.begin(), files.end() };
}

std::optional<msg::Control> parseFile (const juce::File& file)
{
    const auto text = file.loadFileAsString().toStdString();
    return msg::parseControl (text.data(), text.size());
}

std::optional<msg::Control> parseText (const std::string& text)
{
    return msg::parseControl (text.data(), text.size());
}
} // namespace

TEST_CASE ("the handshake matches the probe_tag fixture", "[messages]")
{
    const auto fixture =
        readJson (probeFixtures ("valid").getChildFile ("handshake/with-probe-tag.json"));

    msg::HandshakeInfo info;
    info.instanceId = juce::Uuid ("6f1c2a7e-3b9d-4e8f-a2c4-5d6e7f8a9b0c");
    info.probeTag = 0xa9b0c;
    info.pluginVersion = "0.1.0";
    info.os = "macos";
    info.format = "vst3";
    info.host = "Ableton Live 11.3.43";
    info.sampleRate = 48000.0;
    info.channelCount = 2;
    info.maxBlockSize = 512;

    CHECK (parsed (msg::handshake (info)) == fixture);
    CHECK (fixture["schema_version"] == msg::kSchemaVersion);
}

TEST_CASE ("the handshake keeps a fractional sample rate", "[messages]")
{
    msg::HandshakeInfo info;
    info.instanceId = juce::Uuid ("6f1c2a7e-3b9d-4e8f-a2c4-5d6e7f8a9b0c");
    info.pluginVersion = "0.1.0";
    info.os = "windows";
    info.format = "au";
    info.host = "Harness";
    info.sampleRate = 44100.5;
    info.channelCount = 1;
    info.maxBlockSize = 64;

    const auto message = parsed (msg::handshake (info));
    CHECK (message["sample_rate"].get<double>() == 44100.5);
    CHECK (message["probe_tag"] == 0);
    CHECK (message["os"] == "windows");
    CHECK (message["format"] == "au");
}

TEST_CASE ("pong and heartbeat match their fixtures", "[messages]")
{
    const auto valid = probeFixtures ("valid");

    auto pong = readJson (valid.getChildFile ("pong/ok.json"));
    auto armed = readJson (valid.getChildFile ("heartbeat/armed.json"));
    auto idle = readJson (valid.getChildFile ("heartbeat/idle.json"));

    // The fixtures are 0.1.0; the probe sends every message at its own schema version.
    for (auto* message : { &pong, &armed, &idle })
        (*message)["schema_version"] = msg::kSchemaVersion;

    CHECK (parsed (msg::pong (17)) == pong);
    CHECK (parsed (msg::heartbeat (true, 3, 41)) == armed);
    CHECK (parsed (msg::heartbeat (false, 0, std::nullopt)) == idle);
}

TEST_CASE ("pong carries nonces beyond 32 bits", "[messages]")
{
    constexpr std::int64_t nonce = std::int64_t{ 1'099'511'627'776 } + 5; // 2^40 + 5;
    CHECK (parsed (msg::pong (nonce))["nonce"].get<std::int64_t>() == nonce);
}

TEST_CASE ("the control parser reads every valid analyzer message fixture", "[messages]")
{
    const auto valid = probeFixtures ("valid");

    auto raw = parseFile (valid.getChildFile ("arm/raw.json"));
    REQUIRE (raw.has_value());
    CHECK (raw->type == msg::ControlType::arm);
    CHECK (raw->mode == msg::CaptureMode::raw);

    auto features = parseFile (valid.getChildFile ("arm/features.json"));
    REQUIRE (features.has_value());
    CHECK (features->type == msg::ControlType::arm);
    CHECK (features->mode == msg::CaptureMode::features);

    auto disarm = parseFile (valid.getChildFile ("disarm/ok.json"));
    REQUIRE (disarm.has_value());
    CHECK (disarm->type == msg::ControlType::disarm);

    const auto pingFixture = readJson (valid.getChildFile ("ping/ok.json"));
    auto ping = parseFile (valid.getChildFile ("ping/ok.json"));
    REQUIRE (ping.has_value());
    CHECK (ping->type == msg::ControlType::ping);
    CHECK (ping->nonce == pingFixture["nonce"].get<std::int64_t>());

    auto reassign = parseFile (valid.getChildFile ("reassign-id/ok.json"));
    REQUIRE (reassign.has_value());
    CHECK (reassign->type == msg::ControlType::reassignId);

    for (const auto& file : casesIn (valid.getChildFile ("analyzer-message")))
    {
        INFO (file.getFileName());
        CHECK (parseFile (file).has_value());
    }
}

TEST_CASE ("the control parser rejects every invalid analyzer message fixture", "[messages]")
{
    const auto invalid = probeFixtures ("invalid");

    for (const auto* folder : { "analyzer-message", "arm", "disarm", "ping", "reassign-id" })
        for (const auto& file : casesIn (invalid.getChildFile (folder)))
        {
            INFO (file.getFullPathName());
            CHECK_FALSE (parseFile (file).has_value());
        }
}

TEST_CASE ("the control parser rejects probe → analyzer messages", "[messages]")
{
    for (const auto& file : casesIn (probeFixtures ("valid").getChildFile ("probe-message")))
    {
        INFO (file.getFileName());
        CHECK_FALSE (parseFile (file).has_value());
    }
}

TEST_CASE ("the control parser rejects malformed input", "[messages]")
{
    CHECK_FALSE (parseText ("").has_value());
    CHECK_FALSE (parseText ("not json").has_value());
    CHECK_FALSE (parseText ("[]").has_value());
    CHECK_FALSE (parseText ("\"arm\"").has_value());
    CHECK_FALSE (parseText (R"({"type":"arm","mode":"raw"})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"1.0.0","type":"disarm"})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"0.1","type":"disarm"})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"0.1.0","type":"ping","nonce":"1"})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"0.1.0","type":"ping","nonce":1.5})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"0.1.0","type":"ping"})").has_value());
    CHECK_FALSE (parseText (R"({"schema_version":"0.1.0","type":"arm","mode":"raw","extra":1})")
                     .has_value());
    CHECK_FALSE (
        parseText (R"({"schema_version":"0.1.0","type":"arm","mode":"features"})").has_value());
    CHECK_FALSE (
        parseText (
            R"({"schema_version":"0.1.0","type":"arm","mode":"features","feature_schema_id":""})")
            .has_value());
}

TEST_CASE ("the control parser accepts any 0.x.y schema version", "[messages]")
{
    CHECK (parseText (R"({"schema_version":"0.1.0","type":"disarm"})").has_value());
    CHECK (parseText (R"({"schema_version":"0.2.0","type":"reassign_id"})").has_value());
    CHECK (parseText (R"({"schema_version":"0.17.3","type":"ping","nonce":0})").has_value());
}
