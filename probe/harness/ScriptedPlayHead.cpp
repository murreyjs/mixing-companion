#include "ScriptedPlayHead.h"

#include <algorithm>
#include <cmath>
#include <utility>

namespace mc::harness
{

ScriptedPlayHead::ScriptedPlayHead (Script script) : script_ (std::move (script)) {}

std::optional<ScriptedPlayHead::Block> ScriptedPlayHead::next()
{
    if (segment_ >= script_.segments.size())
    {
        position_.setIsPlaying (false);
        return std::nullopt;
    }

    const auto& segment = script_.segments[segment_];
    const auto& loop = script_.loop;

    // Each block takes the next size in the pattern, cut short at the segment's end and at a
    // loop point.
    auto frames = static_cast<std::int64_t> (segment.blocks[pattern_ % segment.blocks.size()]);
    frames = std::min (frames, segment.samples - segmentDone_);
    if (loop.has_value())
    {
        if (song_ < loop->start)
            frames = std::min (frames, loop->start - song_);
        else if (song_ < loop->end)
            frames = std::min (frames, loop->end - song_);

        if (song_ == loop->start && ! loopStartPpq_.has_value())
            loopStartPpq_ = ppq_;
    }

    Block block;
    block.frames = static_cast<int> (frames);
    block.songPosition = song_;
    block.prepare = segmentDone_ == 0 ? segment.prepare : 0;

    const auto time = script_.timeMode == TimeMode::exact
                          ? song_
                          : std::llround (ppq_ * 60.0 / segment.tempo * script_.sampleRate);
    position_ = PositionInfo{};
    position_.setTimeInSamples (time);
    position_.setTimeInSeconds (static_cast<double> (time) / script_.sampleRate);
    position_.setPpqPosition (ppq_);
    position_.setBpm (segment.tempo);
    position_.setIsPlaying (true);
    position_.setIsLooping (loop.has_value());

    // Move on to the next block.
    song_ += frames;
    ppq_ += static_cast<double> (frames) * segment.tempo / (60.0 * script_.sampleRate);
    ++pattern_;
    segmentDone_ += frames;

    if (loop.has_value() && song_ == loop->end && loopStartPpq_.has_value())
    {
        song_ = loop->start;
        ppq_ = *loopStartPpq_;
    }
    if (segmentDone_ == segment.samples)
    {
        ++segment_;
        segmentDone_ = 0;
        pattern_ = 0;
    }
    return block;
}

juce::Optional<juce::AudioPlayHead::PositionInfo> ScriptedPlayHead::getPosition() const
{
    return position_;
}

} // namespace mc::harness
