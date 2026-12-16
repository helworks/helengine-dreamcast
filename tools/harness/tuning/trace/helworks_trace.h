#pragma once
// Private Linux Flycast tracing. Calls from the SH4 and renderer can overlap.
// Keep the lock local to the observer. Never invoke renderer or scheduler code under it.
#include <cstdio>
#include <cstdlib>
#include <cstdint>
#include <mutex>
#include <fcntl.h>
#include <unistd.h>

namespace hw_dc_trace {
class Writer {
    static constexpr unsigned Limit = 256u * 1024u * 1024u;
    std::mutex mutex;
    FILE *file = nullptr;
    unsigned bytes = 0, events = 0, blocks = 0, blanks = 0;
    bool failed = false;

    void line(const char *fields, bool flush = false) {
        if (failed)
            return;
        if (bytes > Limit - 1024) {
            std::fputs("{\"type\":\"error\",\"reason\":\"size_limit\"}\n", file);
            std::fflush(file);
            failed = true;
            return;
        }
        int n = std::fprintf(file, "{\"n\":%u,%s}\n", ++events, fields);
        if (n < 0 || (flush && std::fflush(file)) || std::ferror(file)) {
            failed = true;
            return;
        }
        bytes += unsigned(n);
    }

public:
    Writer() {
        const char *path = std::getenv("HELWORKS_DC_TRACE");
        if (path == nullptr || !*path)
            return;
        int fd = *path == '/' ? ::open(path, O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC, 0600) : -1;
        if (fd < 0 || (file = ::fdopen(fd, "w")) == nullptr) {
            if (fd >= 0)
                ::close(fd);
            std::fputs("HELWORKS_DC_TRACE requires an unused absolute path\n", stderr);
            return;
        }
        line("\"type\":\"start\",\"format\":\"helworks-dc-pvr/1\"", true);
    }

    ~Writer() {
        if (!file)
            return;
        std::lock_guard<std::mutex> guard(mutex);
        totals("end", 0);
        if (std::fclose(file) || failed)
            std::fputs("HELWORKS_DC_TRACE incomplete\n", stderr);
    }

    bool enabled() const { return file != nullptr; }

    void ta(const void *data, unsigned state, unsigned list) {
        static constexpr char hex[] = "0123456789abcdef";
        const auto *p = static_cast<const unsigned char *>(data);
        char raw[65], fields[160];
        for (unsigned i = 0; i < 32; ++i) {
            raw[i*2] = hex[p[i] >> 4];
            raw[i*2+1] = hex[p[i] & 15];
        }
        raw[64] = 0;
        std::snprintf(fields, sizeof(fields),
                "\"type\":\"ta\",\"state\":%u,\"list\":%u,\"hex\":\"%s\"", state, list, raw);
        std::lock_guard<std::mutex> guard(mutex);
        ++blocks;
        line(fields);
    }

    void event(const char *fields) {
        std::lock_guard<std::mutex> guard(mutex);
        line(fields);
    }

    template<typename... Args>
    void event(const char *format, Args... args) {
        char fields[384];
        int n = std::snprintf(fields, sizeof(fields), format, args...);
        std::lock_guard<std::mutex> guard(mutex);
        if (n < 0 || unsigned(n) >= sizeof(fields))
            failed = true;
        else
            line(fields);
    }

    void vblank(unsigned long long ticks) {
        std::lock_guard<std::mutex> guard(mutex);
        ++blanks;
        totals("vblank", ticks);
    }

private:
    void totals(const char *kind, unsigned long long ticks) {
        char fields[192];
        std::snprintf(fields, sizeof(fields),
                 "\"type\":\"%s\",\"vblank\":%u,\"blocks\":%u,\"ticks\":%llu",
                 kind, blanks, blocks, ticks);
        line(fields, true);
    }
};

// One instance across translation units, including threaded renderer builds.
inline Writer *get() {
    static Writer writer;
    return writer.enabled() ? &writer : nullptr;
}
} // namespace hw_dc_trace
