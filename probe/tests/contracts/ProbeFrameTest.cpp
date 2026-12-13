// Protocol.h agrees with every binary frame fixture (F2, schemas/probe-protocol/v0/PROTOCOL.md).
//
// Fixtures are schemas/fixtures/{valid,invalid}/probe-protocol/v0/frame/<case>.bin, each with a
// <case>.expected.json sidecar written by tools/gen_probe_fixtures.py. The Python codec tests
// (analyzer/tests/contracts/test_probe_frames.py) check the same fixtures, so the two decoders
// agree with each other through the sidecars.

#include "Protocol.h"

#include <catch2/catch_test_macros.hpp>
#include <nlohmann/json.hpp>

#include <algorithm>
#include <bit>
#include <cstdint>
#include <cstdio>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace fs = std::filesystem;
namespace proto = mc::protocol;
using nlohmann::json;

namespace
{
std::vector<std::uint8_t> readBytes (const fs::path& path)
{
    std::ifstream in (path, std::ios::binary);
    return { std::istreambuf_iterator<char> (in), std::istreambuf_iterator<char>() };
}

json readSidecar (const fs::path& bin)
{
    std::ifstream in (bin.parent_path() / (bin.stem().string() + ".expected.json"));
    return json::parse (in);
}

std::vector<fs::path> cases (const char* kind)
{
    std::vector<fs::path> found;
    for (const auto& entry : fs::directory_iterator (fs::path (MC_FIXTURES_DIR) / kind
                                                     / "probe-protocol" / "v0" / "frame"))
        if (entry.path().extension() == ".bin")
            found.push_back (entry.path());
    std::sort (found.begin(), found.end());
    return found;
}

std::string hex64 (double value)
{
    char text[17];
    std::snprintf (text, sizeof text, "%016llx",
                   static_cast<unsigned long long> (std::bit_cast<std::uint64_t> (value)));
    return text;
}

std::string hex32 (float value)
{
    char text[9];
    std::snprintf (text, sizeof text, "%08x",
                   static_cast<unsigned> (std::bit_cast<std::uint32_t> (value)));
    return text;
}

/** A JSON payload's bytes as chars. Byte-to-char is the one well-defined reinterpret_cast. */
const char* asChars (const std::uint8_t* bytes)
{
    // NOLINTNEXTLINE(cppcoreguidelines-pro-type-reinterpret-cast)
    return reinterpret_cast<const char*> (bytes);
}

json describe (const proto::Frame& frame)
{
    if (frame.type == proto::FrameType::json)
        return { { "type", "json" },
                 { "payload", std::string (asChars (frame.payload), frame.payloadSize) } };

    const auto& a = frame.audio;
    json samples = json::array();
    for (std::size_t i = 0; i < std::size_t{ a.frameCount } * a.channelCount; ++i)
        samples.push_back (hex32 (proto::sample (frame, i)));
    return { { "type", "audio" },
             { "sequence", a.sequence },
             { "time_in_samples", a.timeInSamples },
             { "ppq_position", hex64 (a.ppqPosition) },
             { "tempo", hex64 (a.tempo) },
             { "is_playing", a.isPlaying },
             { "frame_count", a.frameCount },
             { "channel_count", a.channelCount },
             { "samples", samples } };
}

/** Re-encodes a decoded frame into a fresh buffer. */
std::vector<std::uint8_t> encode (const proto::Frame& frame)
{
    std::vector<std::uint8_t> out (frame.payloadSize + 64);
    std::size_t written = 0;
    if (frame.type == proto::FrameType::json)
    {
        written = proto::encodeJsonFrame (asChars (frame.payload), frame.payloadSize, out.data(),
                                          out.size());
    }
    else
    {
        std::vector<float> samples (std::size_t{ frame.audio.frameCount }
                                    * frame.audio.channelCount);
        for (std::size_t i = 0; i < samples.size(); ++i)
            samples[i] = proto::sample (frame, i);
        written = proto::encodeAudioFrame (frame.audio, samples.data(), out.data(), out.size());
    }
    out.resize (written);
    return out;
}
} // namespace

TEST_CASE ("valid frame fixtures decode to their sidecars and re-encode bit for bit")
{
    const auto valid = cases ("valid");
    REQUIRE (! valid.empty());

    for (const auto& path : valid)
    {
        DYNAMIC_SECTION (path.filename().string())
        {
            const auto bytes = readBytes (path);
            const auto expected = readSidecar (path)["frames"];

            json decoded = json::array();
            std::vector<std::uint8_t> reencoded;
            std::size_t offset = 0;
            while (offset < bytes.size())
            {
                const auto result =
                    proto::decodeFrame (bytes.data() + offset, bytes.size() - offset);
                REQUIRE (result.error == proto::DecodeError::none);
                REQUIRE (result.consumed > 0);
                decoded.push_back (describe (result.frame));
                const auto frameBytes = encode (result.frame);
                REQUIRE (frameBytes.size() == result.consumed);
                reencoded.insert (reencoded.end(), frameBytes.begin(), frameBytes.end());
                offset += result.consumed;
            }

            CHECK (decoded == expected);
            CHECK (reencoded == bytes);
        }
    }
}

TEST_CASE ("invalid frame fixtures report their sidecar error")
{
    const auto invalid = cases ("invalid");
    REQUIRE (! invalid.empty());

    for (const auto& path : invalid)
    {
        DYNAMIC_SECTION (path.filename().string())
        {
            const auto bytes = readBytes (path);
            const auto expected = readSidecar (path)["error"].get<std::string>();

            // Decode as a stream: the error may come after good frames.
            std::size_t offset = 0;
            proto::DecodeError error = proto::DecodeError::none;
            while (offset < bytes.size())
            {
                const auto result =
                    proto::decodeFrame (bytes.data() + offset, bytes.size() - offset);
                if (result.error != proto::DecodeError::none)
                {
                    error = result.error;
                    break;
                }
                offset += result.consumed;
            }
            CHECK (std::string (proto::errorCode (error)) == expected);
        }
    }
}

TEST_CASE ("encoder refuses frames the decoder would reject")
{
    std::vector<std::uint8_t> out (1024);
    const std::vector<float> samples (64, 0.0f);
    proto::AudioHeader header{};
    header.tempo = 120.0;
    header.frameCount = 4;
    header.channelCount = 2;

    SECTION ("valid header encodes to the spec's size")
    {
        CHECK (proto::encodeAudioFrame (header, samples.data(), out.data(), out.size())
               == proto::audioFrameSize (4, 2));
        CHECK (proto::audioFrameSize (4, 2) == 4 + 48 + 4 * 4 * 2);
    }
    SECTION ("zero frames")
    {
        header.frameCount = 0;
        CHECK (proto::encodeAudioFrame (header, samples.data(), out.data(), out.size()) == 0);
    }
    SECTION ("zero channels")
    {
        header.channelCount = 0;
        CHECK (proto::encodeAudioFrame (header, samples.data(), out.data(), out.size()) == 0);
    }
    SECTION ("33 channels")
    {
        header.channelCount = 33;
        CHECK (proto::encodeAudioFrame (header, samples.data(), out.data(), out.size()) == 0);
    }
    SECTION ("output buffer too small")
    {
        CHECK (proto::encodeAudioFrame (header, samples.data(), out.data(),
                                        proto::audioFrameSize (4, 2) - 1)
               == 0);
    }
    SECTION ("empty JSON") { CHECK (proto::encodeJsonFrame ("", 0, out.data(), out.size()) == 0); }
}

TEST_CASE ("error codes are the spec's names")
{
    CHECK (std::string (proto::errorCode (proto::DecodeError::none)) == "none");
    CHECK (std::string (proto::errorCode (proto::DecodeError::truncated)) == "truncated");
    CHECK (std::string (proto::errorCode (proto::DecodeError::badLength)) == "bad_length");
    CHECK (std::string (proto::errorCode (proto::DecodeError::badMagic)) == "bad_magic");
    CHECK (std::string (proto::errorCode (proto::DecodeError::unsupportedVersion))
           == "unsupported_version");
    CHECK (std::string (proto::errorCode (proto::DecodeError::unknownFrameType))
           == "unknown_frame_type");
    CHECK (std::string (proto::errorCode (proto::DecodeError::reservedBitsSet))
           == "reserved_bits_set");
    CHECK (std::string (proto::errorCode (proto::DecodeError::badFrameCount)) == "bad_frame_count");
    CHECK (std::string (proto::errorCode (proto::DecodeError::badChannelCount))
           == "bad_channel_count");
}
