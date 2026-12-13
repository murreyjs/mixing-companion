#pragma once

// The harness host's transport and play head (F3 Phase 5, goals.md Decision 10).
//
// next() moves to the script's next host block and returns it. getPosition() then reports that
// block's position, as a host's play head does during processBlock. Before the first block and
// after the last one, the transport is stopped.
//
// Like Live, the transport never lets a block cross a loop point: a block that would reach the
// loop start or end is cut short there, and the next block starts after the wrap.

#include "HarnessScript.h"

#include <juce_audio_processors/juce_audio_processors.h>

#include <cstdint>
#include <optional>

namespace mc::harness
{

class ScriptedPlayHead final : public juce::AudioPlayHead
{
public:
    struct Block
    {
        int frames = 0;
        /** The song position of the block's first sample, which indexes the input signal. */
        std::int64_t songPosition = 0;
        /** When nonzero, call prepareToPlay with this maximum before processing the block. */
        int prepare = 0;
    };

    explicit ScriptedPlayHead (Script script);

    /** Moves to the next block. Returns nullopt, and stops the transport, after the last one. */
    std::optional<Block> next();

    juce::Optional<PositionInfo> getPosition() const override;

    const Script& script() const noexcept { return script_; }

private:
    Script script_;

    std::size_t segment_ = 0;
    std::int64_t segmentDone_ = 0; // samples played in the current segment
    std::size_t pattern_ = 0;      // index into the current segment's block sizes

    std::int64_t song_ = 0; // song position of the next block
    double ppq_ = 0.0;      // beat position of the next block
    std::optional<double> loopStartPpq_;

    PositionInfo position_;
};

} // namespace mc::harness
