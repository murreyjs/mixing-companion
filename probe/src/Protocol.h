#pragma once

// Probe frame codec: the binary stream in schemas/probe-protocol/v0/PROTOCOL.md (F2).
//
// Header-only and JUCE-free. Nothing here allocates, locks or throws, so the sender thread (F3)
// can use it directly. Every field is read and written byte by byte as little-endian, so the code
// doesn't depend on host byte order or buffer alignment. Floats are copied as bit patterns, so NaN
// payloads and other special values pass through unchanged.
//
// The Python twin is analyzer/src/mixcompanion/contracts/probe_frame.py. Both are tested against
// the fixtures in schemas/fixtures/*/probe-protocol/v0/frame/.

#include <bit>
#include <cstddef>
#include <cstdint>
#include <cstring>

namespace mc::protocol
{
inline constexpr std::uint8_t kMagic[4] = { 'M', 'C', 'P', 'F' };
inline constexpr std::uint16_t kVersion = 1;
inline constexpr std::uint32_t kMaxLength = 16u * 1024u * 1024u;
inline constexpr std::uint16_t kMaxChannels = 32;

/** Bytes of the u32 length prefix. */
inline constexpr std::size_t kPrefixSize = 4;
/** Bytes after the prefix: magic, version, frame_type, flags. Also the smallest legal length. */
inline constexpr std::size_t kCommonSize = 8;
/** Bytes after the prefix before the first sample of an audio frame. */
inline constexpr std::size_t kAudioBodyOffset = 48;

enum class FrameType : std::uint8_t
{
    json = 1,
    audio = 2,
};

/** Decode errors, in the order PROTOCOL.md checks them. errorCode() gives the spec's names. */
enum class DecodeError : std::uint8_t
{
    none,
    truncated,
    badLength,
    badMagic,
    unsupportedVersion,
    unknownFrameType,
    reservedBitsSet,
    badFrameCount,
    badChannelCount,
};

struct AudioHeader
{
    std::uint64_t sequence = 0;
    std::int64_t timeInSamples = 0;
    double ppqPosition = 0.0;
    double tempo = 0.0;
    std::uint32_t frameCount = 0;
    std::uint16_t channelCount = 0;
    bool isPlaying = false;
};

/** A decoded frame. It points into the caller's buffer, which must outlive it. */
struct Frame
{
    FrameType type = FrameType::json;
    AudioHeader audio{};                   // audio frames only
    const std::uint8_t* payload = nullptr; // JSON bytes, or interleaved little-endian f32 samples
    std::size_t payloadSize = 0;
};

struct DecodeResult
{
    DecodeError error = DecodeError::none;
    Frame frame{};
    std::size_t consumed = 0; // bytes used, prefix included; 0 on error
};

/** The spec's name for an error: "truncated", "bad_length", ... ("none" for no error). */
constexpr const char* errorCode (DecodeError error) noexcept
{
    switch (error)
    {
    case DecodeError::none:
        return "none";
    case DecodeError::truncated:
        return "truncated";
    case DecodeError::badLength:
        return "bad_length";
    case DecodeError::badMagic:
        return "bad_magic";
    case DecodeError::unsupportedVersion:
        return "unsupported_version";
    case DecodeError::unknownFrameType:
        return "unknown_frame_type";
    case DecodeError::reservedBitsSet:
        return "reserved_bits_set";
    case DecodeError::badFrameCount:
        return "bad_frame_count";
    case DecodeError::badChannelCount:
        return "bad_channel_count";
    }
    return "unknown";
}

namespace detail
{
template <typename T>
T readLE (const std::uint8_t* p) noexcept
{
    std::uint64_t value = 0;
    for (std::size_t i = 0; i < sizeof (T); ++i)
        value |= std::uint64_t{ p[i] } << (8 * i);
    if constexpr (sizeof (T) == 8)
        return std::bit_cast<T> (value);
    else if constexpr (sizeof (T) == 4)
        return std::bit_cast<T> (static_cast<std::uint32_t> (value));
    else if constexpr (sizeof (T) == 2)
        return std::bit_cast<T> (static_cast<std::uint16_t> (value));
    else
        return std::bit_cast<T> (static_cast<std::uint8_t> (value));
}

template <typename T>
void writeLE (std::uint8_t* p, T value) noexcept
{
    std::uint64_t bits = 0;
    if constexpr (sizeof (T) == 8)
        bits = std::bit_cast<std::uint64_t> (value);
    else if constexpr (sizeof (T) == 4)
        bits = std::bit_cast<std::uint32_t> (value);
    else if constexpr (sizeof (T) == 2)
        bits = std::bit_cast<std::uint16_t> (value);
    else
        bits = std::bit_cast<std::uint8_t> (value);
    for (std::size_t i = 0; i < sizeof (T); ++i)
        p[i] = static_cast<std::uint8_t> (bits >> (8 * i));
}

constexpr DecodeResult fail (DecodeError error) noexcept
{
    return DecodeResult{ error, Frame{}, 0 };
}

/** Body length of an audio frame (after the prefix), in 64 bits so it can't overflow. */
constexpr std::uint64_t audioLength (std::uint32_t frameCount, std::uint16_t channelCount) noexcept
{
    return kAudioBodyOffset + 4u * std::uint64_t{ frameCount } * channelCount;
}

inline std::size_t writeCommon (std::uint8_t* out, std::uint32_t length, FrameType type) noexcept
{
    writeLE (out, length);
    std::memcpy (out + 4, kMagic, 4);
    writeLE (out + 8, kVersion);
    out[10] = static_cast<std::uint8_t> (type);
    out[11] = 0; // flags
    return kPrefixSize + kCommonSize;
}
} // namespace detail

/** Decodes the frame at the start of [data, data + size). Checks follow PROTOCOL.md's order. */
inline DecodeResult decodeFrame (const std::uint8_t* data, std::size_t size) noexcept
{
    using detail::fail;
    using detail::readLE;

    if (size < kPrefixSize)
        return fail (DecodeError::truncated);
    const auto length = readLE<std::uint32_t> (data);
    if (length < kCommonSize || length > kMaxLength)
        return fail (DecodeError::badLength);
    if (size - kPrefixSize < length)
        return fail (DecodeError::truncated);

    const std::uint8_t* body = data + kPrefixSize;
    if (std::memcmp (body, kMagic, 4) != 0)
        return fail (DecodeError::badMagic);
    if (readLE<std::uint16_t> (body + 4) != kVersion)
        return fail (DecodeError::unsupportedVersion);
    const std::uint8_t type = body[6];
    if (type != static_cast<std::uint8_t> (FrameType::json)
        && type != static_cast<std::uint8_t> (FrameType::audio))
        return fail (DecodeError::unknownFrameType);
    if (body[7] != 0)
        return fail (DecodeError::reservedBitsSet);

    DecodeResult result;
    result.consumed = kPrefixSize + length;

    if (type == static_cast<std::uint8_t> (FrameType::json))
    {
        if (length == kCommonSize)
            return fail (DecodeError::badLength);
        result.frame.type = FrameType::json;
        result.frame.payload = body + kCommonSize;
        result.frame.payloadSize = length - kCommonSize;
        return result;
    }

    if (length < kAudioBodyOffset)
        return fail (DecodeError::badLength);
    AudioHeader header;
    header.sequence = readLE<std::uint64_t> (body + 8);
    header.timeInSamples = readLE<std::int64_t> (body + 16);
    header.ppqPosition = readLE<double> (body + 24);
    header.tempo = readLE<double> (body + 32);
    header.frameCount = readLE<std::uint32_t> (body + 40);
    header.channelCount = readLE<std::uint16_t> (body + 44);
    const std::uint8_t isPlaying = body[46];
    const std::uint8_t reserved = body[47];

    if (isPlaying > 1 || reserved != 0)
        return fail (DecodeError::reservedBitsSet);
    if (header.frameCount == 0)
        return fail (DecodeError::badFrameCount);
    if (header.channelCount == 0 || header.channelCount > kMaxChannels)
        return fail (DecodeError::badChannelCount);
    if (detail::audioLength (header.frameCount, header.channelCount) != length)
        return fail (DecodeError::badLength);

    header.isPlaying = isPlaying == 1;
    result.frame.type = FrameType::audio;
    result.frame.audio = header;
    result.frame.payload = body + kAudioBodyOffset;
    result.frame.payloadSize = length - kAudioBodyOffset;
    return result;
}

/** Sample `index` of a decoded audio frame (interleaved), copied out bit for bit. */
inline float sample (const Frame& frame, std::size_t index) noexcept
{
    return detail::readLE<float> (frame.payload + 4 * index);
}

/** Bytes an encoded audio frame takes, prefix included. 0 if the counts are invalid. */
constexpr std::size_t audioFrameSize (std::uint32_t frameCount, std::uint16_t channelCount) noexcept
{
    if (frameCount == 0 || channelCount == 0 || channelCount > kMaxChannels)
        return 0;
    const auto length = detail::audioLength (frameCount, channelCount);
    return length > kMaxLength ? 0 : static_cast<std::size_t> (kPrefixSize + length);
}

/**
 * Encodes an audio frame from interleaved samples into `out`.
 * Returns the bytes written, or 0 if the header is invalid or `out` is too small.
 */
inline std::size_t encodeAudioFrame (const AudioHeader& header, const float* interleaved,
                                     std::uint8_t* out, std::size_t outSize) noexcept
{
    using detail::writeLE;

    const std::size_t total = audioFrameSize (header.frameCount, header.channelCount);
    if (total == 0 || total > outSize)
        return 0;

    std::size_t pos = detail::writeCommon (out, static_cast<std::uint32_t> (total - kPrefixSize),
                                           FrameType::audio);
    writeLE (out + pos, header.sequence);
    writeLE (out + pos + 8, header.timeInSamples);
    writeLE (out + pos + 16, header.ppqPosition);
    writeLE (out + pos + 24, header.tempo);
    writeLE (out + pos + 32, header.frameCount);
    writeLE (out + pos + 36, header.channelCount);
    out[pos + 38] = header.isPlaying ? 1 : 0;
    out[pos + 39] = 0; // reserved
    pos += 40;

    const std::size_t count = std::size_t{ header.frameCount } * header.channelCount;
    for (std::size_t i = 0; i < count; ++i)
        writeLE (out + pos + 4 * i, interleaved[i]);
    return total;
}

/**
 * Encodes a JSON frame around `json` (UTF-8, `length` bytes, no terminator).
 * Returns the bytes written, or 0 if `json` is empty, too long, or `out` is too small.
 */
inline std::size_t encodeJsonFrame (const char* json, std::size_t length, std::uint8_t* out,
                                    std::size_t outSize) noexcept
{
    if (length == 0 || length > kMaxLength - kCommonSize)
        return 0;
    const std::size_t total = kPrefixSize + kCommonSize + length;
    if (total > outSize)
        return 0;
    const std::size_t pos = detail::writeCommon (
        out, static_cast<std::uint32_t> (kCommonSize + length), FrameType::json);
    std::memcpy (out + pos, json, length);
    return total;
}
} // namespace mc::protocol
