#pragma once

// Counts heap allocations made by the calling thread while a ScopedAllocationCount is alive.
// AllocationCounter.cpp replaces the global operator new in the test program, so this covers
// every `new` (including std containers and JUCE). It doesn't see direct malloc calls.

#include <cstddef>

namespace mc::test
{

class ScopedAllocationCount
{
public:
    ScopedAllocationCount();
    ~ScopedAllocationCount();

    ScopedAllocationCount (const ScopedAllocationCount&) = delete;
    ScopedAllocationCount& operator= (const ScopedAllocationCount&) = delete;
    ScopedAllocationCount (ScopedAllocationCount&&) = delete;
    ScopedAllocationCount& operator= (ScopedAllocationCount&&) = delete;

    /** Allocations this thread made since construction. */
    std::size_t count() const;

private:
    std::size_t start_;
    bool wasCounting_;
};

} // namespace mc::test
