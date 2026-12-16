#include "helworks_media.h"
#include <cassert>
#include <string>

int main()
{
    using namespace helworks_media;
    assert(factor(nullptr) == 1);
    for (auto s : {"", "0", "-1", "02", "17", "16x", " 2", "100"})
        assert(factor(s) == 1);
    for (unsigned n = 1; n <= 16; ++n) {
        assert(factor(std::to_string(n).c_str()) == n);
        assert(delay(0, n) == 0);
        assert(delay(1, n) == 1);
        assert(delay(1600, n) == (1600 + n - 1) / n);
        const unsigned lastLba = 45000 + n * 504150 - 1;
        assert(fits(n, lastLba, 32, 2080, 2048));
        assert(!fits(n, lastLba + 1, 0, 2048, 2048));
    }
    assert(delay(0xffffffff, 16) == 0x10000000);
    assert(!fits(16, 0xffffffff, 0, 2048, 2048));
    assert(!fits(16, 45000, -1, 2352, 2352));
    assert(!fits(16, 45000, 0, 2049, 2048));
    assert(!fits(16, 45000, 0, 0x80000000, 2048));
    assert(!fits(16, 45000, 0, 0, 2048));
}
