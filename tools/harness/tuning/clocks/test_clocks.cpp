#include "emucap_state.h"
#include <cassert>
#include <climits>
#include <string>

using namespace helworks_dc_clocks;

int main()
{
    Profile control(nullptr, nullptr);
    assert(!control.active && control.delay(1500000) == 1500000 && control.issue(8) == 8);
    assert(control.render.calls == 0);
    for (const char *v : {"", "099", "0100", "-100", "+100", "99", "100 ", "8001", "9999999999999"})
        assert(percent(v) == 0);
    Profile invalid("200", "8001");
    assert(!invalid.active && invalid.delay(1000) == 1000 && invalid.issue(8) == 8);
    Profile single("8000", nullptr);
    assert(single.delay(3000) == 3000);
    for (int i = 0; i < 9; ++i) assert(single.issue(8) == 0);
    assert(single.issue(8) == 1);
    Profile p(nullptr, "8000");
    assert(p.sh4 == 100 && p.delay(3000) == 38);
    assert(p.issue(8) == 8);
    assert(p.delay(-1) == -1 && p.delay(0) == 0 && p.render.calls == 1);

    for (unsigned pct = 100; pct <= 8000; ++pct) {
        p.pvr = percent(std::to_string(pct).c_str());
        p.sh4 = 8100 - pct;
        p.remainder = 0;
        std::uint64_t total = 0, adjusted = 0;
        assert(p.pvr == pct);
        for (int base : {1, 2, 99, 100, 1000, 50000, 1500000, INT_MAX}) {
            std::uint64_t ticks = p.delay(base);
            auto nominal = std::uint64_t(base) * 100;
            assert(ticks >= 1 && ticks <= unsigned(base));
            assert(ticks * pct >= nominal && ticks * pct - nominal < pct);
            total += nominal;
            adjusted += p.issue(base);
            assert(adjusted == total / p.sh4 && p.remainder == total % p.sh4);
        }
    }

    std::vector<std::uint8_t> state(EMUCAP_FLYCAST_STATE_HEADER + 8);
    std::uint32_t unit = 5, mem = 4;
    auto& runtime = profile();
    runtime = Profile("100", "100");
    runtime.pack(unit, mem);
    assert(unit == 5 && mem == 4);
    emucap_state_header(state, unit, mem);
    assert(emucap_state_parse(state, unit, mem));
    runtime = Profile("337", "400");
    assert(!emucap_state_parse(state, unit, mem));
    assert(runtime.issue(8) == 2);
    runtime.pack(unit, mem);
    emucap_state_header(state, unit, mem);
    int expected = runtime.issue(32);
    unsigned next = runtime.remainder;
    runtime = Profile("337", "300");
    assert(!emucap_state_parse(state, unit, mem));
    runtime = Profile("338", "400");
    assert(!emucap_state_parse(state, unit, mem));
    runtime = control;
    assert(!emucap_state_parse(state, unit, mem));
    runtime = Profile("337", "400");
    assert(emucap_state_parse(state, unit, mem));
    assert(runtime.remainder == 0);
    assert(runtime.unpack(unit, mem) && unit == 5 && mem == 4);
    assert(runtime.issue(32) == expected && runtime.remainder == next);
    emucap_state_put(state.data() + 12, (400u << 16) | (337u << 3), 4);
    assert(!emucap_state_parse(state, unit, mem));
}
