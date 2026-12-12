#pragma once

// The harness host's play script (F3 Phase 5, goals.md Decision 10).
//
// A script is JSON:
//
//   {
//     "sample_rate": 48000,
//     "max_block": 512,                       // the first prepareToPlay's maximum
//     "time_in_samples": "exact" | "live",    // optional, default "exact"
//     "loop": { "start": 0, "end": 96000 },   // optional, in samples
//     "segments": [
//       { "samples": 96000, "tempo": 120, "blocks": [512] },
//       { "samples": 48000, "tempo": 97, "blocks": [64, 480], "prepare": 1024 }
//     ]
//   }
//
// Segments play one after another. Each lasts "samples" samples at its tempo, with host blocks
// cycling through "blocks". "prepare" calls prepareToPlay with a new maximum before the segment.
// "live" reports time_in_samples the way Live 11 does: from the beat position at the current
// tempo, so it jumps when the tempo changes (phase-4-results.md).

#include <juce_core/juce_core.h>

#include <cstdint>
#include <optional>
#include <vector>

namespace mc::harness
{

enum class TimeMode : std::uint8_t
{
    exact, // time_in_samples is the song position
    live   // time_in_samples is the beat position at the current tempo, as in Live 11
};

struct Loop
{
    std::int64_t start = 0;
    std::int64_t end = 0;
};

struct Segment
{
    std::int64_t samples = 0;
    double tempo = 0.0;
    std::vector<int> blocks;
    int prepare = 0; // 0: no prepareToPlay before this segment
};

struct Script
{
    double sampleRate = 0.0;
    int maxBlock = 0;
    TimeMode timeMode = TimeMode::exact;
    std::optional<Loop> loop;
    std::vector<Segment> segments;
};

/** Parses and checks a script. On failure, returns the reason and leaves `script` unspecified. */
juce::Result parseScript (const juce::String& json, Script& script);

} // namespace mc::harness
