#pragma once
#include <cstdlib>
#include <cstdio>
#include <cstdint>

namespace helworks_media {
inline unsigned factor(const char *value)
{
    if (!value) return 1;
    if (value[0] >= '1' && value[0] <= '9' && !value[1])
        return value[0] - '0';
    if (value[0] == '1' && value[1] >= '0' && value[1] <= '6' && !value[2])
        return 10 + value[1] - '0';
    std::fprintf(stderr, "HELWORKS_DC_MEDIA invalid multiplier, using 1\n");
    return 1;
}

struct Profile {
    unsigned read, seek, vmuRead, vmuWrite, capacity;
};

inline const Profile& profile()
{
    static const Profile p {
        factor(std::getenv("HELWORKS_DC_GD_READ")),
        factor(std::getenv("HELWORKS_DC_GD_SEEK")),
        factor(std::getenv("HELWORKS_DC_VMU_READ")),
        factor(std::getenv("HELWORKS_DC_VMU_WRITE")),
        factor(std::getenv("HELWORKS_DC_GD_CAPACITY"))
    };
    return p;
}

inline unsigned delay(unsigned cycles, unsigned speed)
{
    // Zero terminates a chain of scheduler callbacks.
    return cycles ? (cycles - 1) / speed + 1 : 0;
}

inline unsigned readDelay(unsigned cycles) { return delay(cycles, profile().read); }
inline unsigned seekDelay(unsigned cycles) { return delay(cycles, profile().seek); }

// Leave track 1, track 2 and the session gap unchanged. Keep each file
// within signed 32-bit fseek range even on Windows.
inline bool fits(unsigned capacity, unsigned lba, int offset, std::uint64_t bytes, unsigned sector)
{
    constexpr unsigned start = 45150, stock = 549300;
    return offset >= 0 && bytes <= 0x7fffffff && bytes >= unsigned(offset) + std::uint64_t(sector)
        && (bytes - offset) % sector == 0
        && std::uint64_t(lba) + 150 + (bytes - offset) / sector <= start + (stock - start) * capacity;
}
} // namespace helworks_media
