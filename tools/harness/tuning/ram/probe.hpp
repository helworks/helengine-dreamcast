#pragma once
#include <cstdint>

namespace dc_ram_probe {
using u32 = std::uint32_t;
struct alignas(16) Report {
    u32 magic, version, status, completed, errors, digest, words, bankMask;
    u32 written, firstBank, firstOffset, expected, actual, gameTick, capacityMiB, nativeMarker;
};
static_assert(sizeof(Report) == 64);

extern "C" {
volatile Report dc_ram_report = {
    0x32524344u, 0x214d3635u, 0, 0, 0, 2166136261u, 0, 0,
    0, 0xffffffffu, 0, 0, 0, 0, 16, 0
};
}

static constexpr u32 offsets[] = {0, 4, 0xfffc, 0x10000, 0x7ffffc, 0x800000, 0xfffff8, 0xfffffc};

static u32 marker(u32 bank, u32 offset) {
    return ((bank << 24) | offset) * 0x9e3779b1u ^ 0x613cfd17u;
}

static void check(u32 bank, u32 offset, u32 expected, u32 actual) {
    auto& r = dc_ram_report;
    if (actual != expected) {
        if (!r.errors) {
            r.firstBank = bank;
            r.firstOffset = offset;
            r.expected = expected;
            r.actual = actual;
        }
        r.errors = r.errors + 1;
    }
}

template <typename Bus>
static void sample_bus(u32 tick, Bus control, Bus window) {
    auto& r = dc_ram_report;
    if (r.status >= 2 || r.gameTick == tick) return;
    r.gameTick = tick;
    if (control[0] != 0x48323536u || control[2] != 256) {
        r.status = 3; // Unmodified console. Do not write the expansion aperture.
        return;
    }
    if (!r.status) {
        r.capacityMiB = control[2];
        r.nativeMarker = marker(0, 0);
        for (u32 bank = 1; bank <= 15; ++bank) {
            control[1] = bank;
            check(bank, 0xffffffffu, bank, control[1]);
            for (u32 offset : offsets) window[offset / 4] = marker(bank, offset);
            r.written = r.written | (1u << bank);
        }
        control[1] = 0;
        r.status = 1;
        return;
    }
    // All writes precede all reads, including across one game update.
    for (u32 bank = 15; bank != 0; --bank) {
        control[1] = bank;
        check(bank, 0xffffffffu, bank, control[1]);
        for (u32 offset : offsets) {
            u32 actual = window[offset / 4];
            check(bank, offset, marker(bank, offset), actual);
            r.digest = (r.digest ^ actual) * 16777619u;
            r.words = r.words + 1;
        }
        r.completed = r.completed + 1;
        r.bankMask = r.bankMask | (1u << bank);
    }
    control[1] = 0;
    check(0, 0, marker(0, 0), r.nativeMarker);
    check(0, 0xffffffffu, 0, control[1]);
    r.status = r.errors ? 4 : 2;
}

inline void sample(u32 tick) {
    sample_bus(tick, reinterpret_cast<volatile u32*>(0xb7000000u),
               reinterpret_cast<volatile u32*>(0xb6000000u));
}
}
