#pragma once
#include <cstdint>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <memory>

// The stock SH-4 address map and mem_b keep the original 16 MiB.
// These bytes are deliberately private to the optional expansion.
namespace helworks_dc {
class Banks {
    using u32 = std::uint32_t;
    static constexpr u32 bytes = 1u << 24;
    static constexpr u32 count = 15;
    std::unique_ptr<unsigned char, decltype(&std::free)> data{nullptr, &std::free};
    u32 selected = 0;
    u32 reads = 0, writes = 0;

    unsigned char* pointer(u32 address, u32 width) {
        if (!selected || address < window || address > window + bytes - width)
            return nullptr;
        return data.get() + (selected - 1) * bytes + (address - window);
    }

public:
    static constexpr u32 window = 0x16000000;
    static constexpr u32 control = 0x17000000;
    static constexpr u32 magic = 0x48323536; // H256

    void close() {
        data.reset();
        selected = reads = writes = 0;
    }

    bool open(const char* mode) {
        close();
        if (!mode || std::strcmp(mode, "16") == 0) return true;
        if (std::strcmp(mode, "256") != 0) return false;
        data.reset(static_cast<unsigned char*>(std::calloc(count, bytes)));
        if (!data) return false;
        std::fprintf(stderr, "HELWORKS_DC_RAM {\"event\":\"active\",\"native_mib\":16,"
                             "\"banks\":15,\"bank_mib\":16,\"total_mib\":256}\n");
        return true;
    }

    bool handles(u32 address) const {
        address &= 0x1fffffffu;
        return active() && address >= window && address < control + 12;
    }

    bool active() const { return data != nullptr; }

    template <class T> T read(u32 address) {
        static_assert(sizeof(T) == 1 || sizeof(T) == 2 || sizeof(T) == 4, "SH-4 bus width");
        if (!active()) return 0;
        address &= 0x1fffffffu;
        if (sizeof(T) == 4) {
            if (address == control) return static_cast<T>(magic);
            if (address == control + 4) return static_cast<T>(selected);
            if (address == control + 8) return static_cast<T>(256);
        }
        auto* p = pointer(address, sizeof(T));
        if (!p) return 0;
        reads |= 1u << selected;
        u32 value = 0;
        for (unsigned i = 0; i < sizeof(T); ++i)
            value |= u32(p[i]) << (8*i);
        return static_cast<T>(value);
    }

    template <class T> void write(u32 address, T value) {
        static_assert(sizeof(T) == 1 || sizeof(T) == 2 || sizeof(T) == 4, "SH-4 bus width");
        if (!active()) return;
        address &= 0x1fffffffu;
        if (sizeof(T) == 4 && address == control + 4) {
            selected = u32(value) <= count ? u32(value) : 0;
            if (!selected && (reads || writes)) {
                std::fprintf(stderr, "HELWORKS_DC_RAM {\"event\":\"deselect\","
                             "\"read_mask\":%u,\"write_mask\":%u}\n", unsigned(reads), unsigned(writes));
                reads = writes = 0;
            }
            return;
        }
        auto* p = pointer(address, sizeof(T));
        if (!p) return;
        writes |= 1u << selected;
        for (unsigned i = 0; i < sizeof(T); ++i)
            p[i] = static_cast<unsigned char>(u32(value) >> (8*i));
    }
};

inline Banks& expansion() {
    static Banks instance;
    return instance;
}
}
