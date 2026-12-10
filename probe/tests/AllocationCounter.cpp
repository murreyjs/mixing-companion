#include "AllocationCounter.h"

#include <cstdlib>
#include <new>

// This file replaces the global allocation functions, so it must use malloc and free, and its
// per-thread counters must be mutable globals.
// NOLINTBEGIN(cppcoreguidelines-no-malloc, cppcoreguidelines-avoid-non-const-global-variables)

namespace
{
thread_local bool counting = false;
thread_local std::size_t allocations = 0;

void* allocate (std::size_t size)
{
    if (counting)
        ++allocations;

    if (void* p = std::malloc (size == 0 ? 1 : size))
        return p;

    throw std::bad_alloc();
}

void* allocateAligned (std::size_t size, std::align_val_t alignment)
{
    if (counting)
        ++allocations;

    const auto align = static_cast<std::size_t> (alignment);
    const auto rounded = ((size == 0 ? 1 : size) + align - 1) / align * align;

#ifdef _MSC_VER
    if (void* p = _aligned_malloc (rounded, align))
        return p;
#else
    // posix_memalign rather than aligned_alloc, which needs macOS 10.15 (the probe targets 10.13).
    void* p = nullptr;
    if (posix_memalign (&p, align < sizeof (void*) ? sizeof (void*) : align, rounded) == 0)
        return p;
#endif

    throw std::bad_alloc();
}

void freeAligned (void* p) noexcept
{
#ifdef _MSC_VER
    _aligned_free (p);
#else
    std::free (p);
#endif
}
} // namespace

namespace mc::test
{
ScopedAllocationCount::ScopedAllocationCount() : start_ (allocations), wasCounting_ (counting)
{
    counting = true;
}

ScopedAllocationCount::~ScopedAllocationCount() { counting = wasCounting_; }

std::size_t ScopedAllocationCount::count() const { return allocations - start_; }
} // namespace mc::test

// Replacements for the global allocation functions. The array and nothrow forms forward here
// in the standard library, but are replaced too so no form escapes the count.
void* operator new (std::size_t size) { return allocate (size); }
void* operator new[] (std::size_t size) { return allocate (size); }
void* operator new (std::size_t size, const std::nothrow_t&) noexcept
{
    try
    {
        return allocate (size);
    }
    catch (...)
    {
        return nullptr;
    }
}
void* operator new[] (std::size_t size, const std::nothrow_t&) noexcept
{
    return operator new (size, std::nothrow);
}
void* operator new (std::size_t size, std::align_val_t alignment)
{
    return allocateAligned (size, alignment);
}
void* operator new[] (std::size_t size, std::align_val_t alignment)
{
    return allocateAligned (size, alignment);
}

void operator delete (void* p) noexcept { std::free (p); }
void operator delete[] (void* p) noexcept { std::free (p); }
void operator delete (void* p, std::size_t) noexcept { std::free (p); }
void operator delete[] (void* p, std::size_t) noexcept { std::free (p); }
void operator delete (void* p, std::align_val_t) noexcept { freeAligned (p); }
void operator delete[] (void* p, std::align_val_t) noexcept { freeAligned (p); }
void operator delete (void* p, std::size_t, std::align_val_t) noexcept { freeAligned (p); }
void operator delete[] (void* p, std::size_t, std::align_val_t) noexcept { freeAligned (p); }

// NOLINTEND(cppcoreguidelines-no-malloc, cppcoreguidelines-avoid-non-const-global-variables)
