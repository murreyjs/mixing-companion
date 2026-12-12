// The harness host's scripted transport and play head (F3 Phase 5, goals.md Decision 10).

#include "ScriptedPlayHead.h"

#include <catch2/catch_approx.hpp>
#include <catch2/catch_test_macros.hpp>

#include <utility>
#include <vector>

using mc::harness::Loop;
using mc::harness::Script;
using mc::harness::ScriptedPlayHead;
using mc::harness::Segment;
using mc::harness::TimeMode;

namespace
{
constexpr double kRate = 48000.0;

Segment segment (std::int64_t samples, double tempo, std::vector<int> blocks, int prepare = 0)
{
    Segment s;
    s.samples = samples;
    s.tempo = tempo;
    s.blocks = std::move (blocks);
    s.prepare = prepare;
    return s;
}

Script script (std::vector<Segment> segments, std::optional<Loop> loop = std::nullopt,
               TimeMode mode = TimeMode::exact)
{
    Script s;
    s.sampleRate = kRate;
    s.maxBlock = 1024;
    s.timeMode = mode;
    s.loop = loop;
    s.segments = std::move (segments);
    return s;
}

/** One block as the processor would see it: the block and the play head's position for it. */
struct Seen
{
    ScriptedPlayHead::Block block;
    juce::AudioPlayHead::PositionInfo position;
};

std::vector<Seen> playAll (ScriptedPlayHead& head)
{
    std::vector<Seen> seen;
    while (const auto block = head.next())
    {
        const auto position = head.getPosition();
        REQUIRE (position.hasValue());
        seen.push_back ({ *block, *position });
        REQUIRE (seen.size() < 100000); // a transport that never ends
    }
    return seen;
}

std::vector<int> frames (const std::vector<Seen>& seen)
{
    std::vector<int> out;
    out.reserve (seen.size());
    for (const auto& s : seen)
        out.push_back (s.block.frames);
    return out;
}

std::vector<std::int64_t> songPositions (const std::vector<Seen>& seen)
{
    std::vector<std::int64_t> out;
    out.reserve (seen.size());
    for (const auto& s : seen)
        out.push_back (s.block.songPosition);
    return out;
}

double beats (std::int64_t samples, double tempo)
{
    return static_cast<double> (samples) * tempo / (60.0 * kRate);
}
} // namespace

TEST_CASE ("The transport is stopped before the first block and after the last",
           "[harness][playhead]")
{
    ScriptedPlayHead head (script ({ segment (100, 120.0, { 64 }) }));

    auto position = head.getPosition();
    REQUIRE (position.hasValue());
    CHECK_FALSE (position->getIsPlaying());

    REQUIRE (head.next().has_value());
    CHECK (head.getPosition()->getIsPlaying());
    REQUIRE (head.next().has_value());
    CHECK_FALSE (head.next().has_value());

    position = head.getPosition();
    REQUIRE (position.hasValue());
    CHECK_FALSE (position->getIsPlaying());
    CHECK_FALSE (head.next().has_value());
}

TEST_CASE ("Block sizes cycle within a segment and each segment ends on its sample count",
           "[harness][playhead]")
{
    ScriptedPlayHead head (
        script ({ segment (1000, 120.0, { 256, 64 }), segment (100, 120.0, { 128, 32 }) }));
    const auto seen = playAll (head);

    // The pattern restarts with each segment, and the last block is cut to fit.
    CHECK (frames (seen) == std::vector<int>{ 256, 64, 256, 64, 256, 64, 40, 100 });
    CHECK (songPositions (seen)
           == std::vector<std::int64_t>{ 0, 256, 320, 576, 640, 896, 960, 1000 });
}

TEST_CASE ("Each block reports its segment's tempo and the beat position at its start",
           "[harness][playhead]")
{
    ScriptedPlayHead head (
        script ({ segment (48000, 120.0, { 12000 }), segment (24000, 60.0, { 12000 }) }));
    const auto seen = playAll (head);
    REQUIRE (seen.size() == 6);

    for (std::size_t i = 0; i < 4; ++i)
    {
        CHECK (*seen[i].position.getBpm() == 120.0);
        CHECK (*seen[i].position.getPpqPosition()
               == Catch::Approx (beats (12000 * static_cast<std::int64_t> (i), 120.0)));
    }
    // Two beats in at 120 BPM, then half as fast at 60 BPM.
    CHECK (*seen[4].position.getBpm() == 60.0);
    CHECK (*seen[4].position.getPpqPosition() == Catch::Approx (2.0));
    CHECK (*seen[5].position.getPpqPosition() == Catch::Approx (2.25));
}

TEST_CASE ("A segment's prepare is reported on its first block only", "[harness][playhead]")
{
    ScriptedPlayHead head (
        script ({ segment (128, 120.0, { 64 }), segment (256, 120.0, { 128 }, 1024) }));
    const auto seen = playAll (head);
    REQUIRE (seen.size() == 4);

    CHECK (seen[0].block.prepare == 0);
    CHECK (seen[1].block.prepare == 0);
    CHECK (seen[2].block.prepare == 1024);
    CHECK (seen[3].block.prepare == 0);
}

TEST_CASE ("Blocks never cross a loop point, and the wrap restores the loop start's position",
           "[harness][playhead]")
{
    SECTION ("Loop from the song start")
    {
        ScriptedPlayHead head (script ({ segment (2500, 120.0, { 300 }) }, Loop{ 0, 1000 }));
        const auto seen = playAll (head);
        REQUIRE (seen.size() == 10);

        CHECK (frames (seen)
               == std::vector<int>{ 300, 300, 300, 100, 300, 300, 300, 100, 300, 200 });
        CHECK (songPositions (seen)
               == std::vector<std::int64_t>{ 0, 300, 600, 900, 0, 300, 600, 900, 0, 300 });
        CHECK (*seen[4].position.getPpqPosition() == 0.0);
        CHECK (*seen[8].position.getPpqPosition() == 0.0);
        CHECK (seen[0].position.getIsLooping());
    }

    SECTION ("Loop that starts later in the song")
    {
        ScriptedPlayHead head (script ({ segment (2000, 120.0, { 300 }) }, Loop{ 500, 1000 }));
        const auto seen = playAll (head);
        REQUIRE (seen.size() == 8);

        CHECK (frames (seen) == std::vector<int>{ 300, 200, 300, 200, 300, 200, 300, 200 });
        CHECK (songPositions (seen)
               == std::vector<std::int64_t>{ 0, 300, 500, 800, 500, 800, 500, 800 });
        const auto loopStartPpq = beats (500, 120.0);
        CHECK (*seen[2].position.getPpqPosition() == Catch::Approx (loopStartPpq));
        CHECK (*seen[4].position.getPpqPosition() == Catch::Approx (loopStartPpq));
        CHECK (*seen[6].position.getPpqPosition() == Catch::Approx (loopStartPpq));
    }
}

TEST_CASE ("time_in_samples is the song position, or the beat position at the current tempo",
           "[harness][playhead]")
{
    const std::vector<Segment> segments{ segment (48000, 120.0, { 48000 }),
                                         segment (48000, 60.0, { 48000 }) };

    SECTION ("exact")
    {
        ScriptedPlayHead head (script (segments));
        const auto seen = playAll (head);
        REQUIRE (seen.size() == 2);
        CHECK (*seen[0].position.getTimeInSamples() == 0);
        CHECK (*seen[1].position.getTimeInSamples() == 48000);
    }

    SECTION ("live")
    {
        // Two beats at 120 BPM take 48000 samples. At 60 BPM, Live 11 reports those two beats
        // as 96000 samples, so time_in_samples jumps ahead while the audio runs on.
        ScriptedPlayHead head (script (segments, std::nullopt, TimeMode::live));
        const auto seen = playAll (head);
        REQUIRE (seen.size() == 2);
        CHECK (*seen[0].position.getTimeInSamples() == 0);
        CHECK (*seen[1].position.getTimeInSamples() == 96000);
        CHECK (seen[1].block.songPosition == 48000);
    }
}
