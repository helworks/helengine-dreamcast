#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>

// Per-process, single emulation thread. Counters are observational only.
namespace helworks_dc_clocks {

inline unsigned percent(const char *s)
{
    if (!s) return 100;
    if (*s == '0') return 0;
    unsigned p = 0;
    for (; *s; ++s) {
        if (*s < '0' || *s > '9') return 0;
        p = p * 10 + unsigned(*s - '0');
        if (p > 8000) return 0;
    }
    return p >= 100 ? p : 0;
}

struct Totals {
    unsigned long long calls = 0, base = 0, adjusted = 0;
    bool add(unsigned before, unsigned after)
    {
        base += before;
        adjusted += after;
        ++calls;
        return (calls & (calls - 1)) == 0;
    }
};

struct Profile {
    unsigned sh4, pvr;
    bool active;
    Totals cpu, render;
    unsigned remainder = 0;

    Profile(const char *s, const char *p)
        : sh4(percent(s)), pvr(percent(p)), active((s || p) && sh4 && pvr)
    {
        if (s || p) report(active ? "config" : "invalid");
    }

    void report(const char *phase) const
    {
        std::fprintf(stderr, "HELWORKS_DC_CLOCKS {\"phase\":\"%s\",\"sh4\":%u,\"pvr\":%u,"
            "\"cpu\":[%llu,%llu,%llu],\"render\":[%llu,%llu,%llu]}\n", phase, sh4, pvr,
            cpu.calls, cpu.base, cpu.adjusted, render.calls, render.base, render.adjusted);
    }

    int delay(int ticks)
    {
        if (!active || ticks <= 0) return ticks;
        int adjusted = int((std::uint64_t(ticks) * 100 + pvr - 1) / pvr);
        if (render.add(ticks, adjusted)) report("render");
        return adjusted;
    }

    // Preserve sub-cycle costs across instructions, including delay slots.
    // Cache, exception and peripheral timing remain in scheduler units.
    int issue(int cost)
    {
        if (!active || cost <= 0) return cost;
        unsigned adjusted = unsigned(cost);
        if (sh4 != 100) {
            const std::uint64_t value = std::uint64_t(cost) * 100 + remainder;
            adjusted = unsigned(value / sh4);
            remainder = unsigned(value % sh4);
        }
        if (cpu.add(cost, adjusted)) report("cpu");
        return int(adjusted);
    }

    // Keep the 24-byte managed envelope. Stock decoders reject tagged fields.
    bool tuned() const { return active && (sh4 != 100 || pvr != 100); }

    void pack(std::uint32_t& unit, std::uint32_t& mem) const
    {
        if (tuned()) {
            unit |= sh4 << 16;
            mem |= (pvr << 16) | (remainder << 3);
        }
    }

    bool valid(std::uint32_t unit, std::uint32_t mem) const
    {
        if (!tuned()) return unit <= 5 && mem <= 4;
        return (unit >> 16) == sh4 && (mem >> 16) == pvr
            && (unit & 65535) <= 5 && (mem & 7) <= 4
            && ((mem & 65535) >> 3) < sh4;
    }

    bool unpack(std::uint32_t& unit, std::uint32_t& mem)
    {
        if (!valid(unit, mem)) return false;
        remainder = (mem & 65535) >> 3;
        mem &= 7;
        unit &= 65535;
        return true;
    }
};

inline Profile& profile()
{
    static Profile state(std::getenv("HELWORKS_DC_SH4"), std::getenv("HELWORKS_DC_PVR"));
    return state;
}

} // namespace helworks_dc_clocks
