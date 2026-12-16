"""Exercise the patched Flycast Area 5 handlers, without starting the emulator."""
import argparse
import os
from pathlib import Path
import subprocess

PREAMBLE = r'''
#include "helworks_ram.h"
#include <cassert>
using u32 = std::uint32_t;
using u16 = std::uint16_t;
using u8 = std::uint8_t;
#define DYNACALL
static unsigned missing;
#define INFO_LOG(...) (++missing)
'''

TEST = r'''
#include "probe.hpp"
struct Bus {
    struct Word {
        u32 address;
        operator u32() const { return ReadMem_extdev_T<u32>(address); }
        void operator=(u32 value) const { WriteMem_extdev_T<u32>(address, value); }
    };
    u32 base;
    Word operator[](unsigned index) const { return Word{base + index*4}; }
};

int main() {
    auto& ram = helworks_dc::expansion();
    constexpr u32 window = 0xb6000000u;
    constexpr u32 control = 0xb7000000u;
    auto get = ReadMem_extdev_T<u32>;
    auto put = WriteMem_extdev_T<u32>;
    assert(ram.open(nullptr) && !ram.active());
    assert(ram.open("16") && !ram.active());
    assert(!ram.open("0256") && !ram.open("128") && !ram.open(""));
    assert(get(control) == 0 && missing == 1);
    assert(ram.open("256") && ram.active());
    assert(get(control) == 0x48323536 && get(control+8) == 256);
    assert(get(control+4) == 0);
    put(window, 0x12345678);
    assert(get(window) == 0);
    assert(get(window-4) == 0 && get(control+12) == 0 && missing == 3);
    for (u32 bank = 1; bank <= 15; ++bank) {
        put(control+4, bank);
        assert(get(control+4) == bank);
        assert(get(window) == 0);
        for (u32 offset = 0; offset < (1u<<24); offset += 4)
            put(window+offset, (bank << 24) | offset);
    }
    for (u32 bank = 15; bank != 0; --bank) {
        put(control+4, bank);
        for (u32 offset = 0; offset < (1u<<24); offset += 4)
            assert(get(window+offset) == ((bank << 24) | offset));
    }
    WriteMem_extdev_T<u8>(window+1, 0xfe);
    WriteMem_extdev_T<u16>(window+2, 0xadbc);
    assert(get(0x16000000u) == 0xadbcfe00u);
    assert(ReadMem_extdev_T<u16>(window+2) == 0xadbc);
    assert(ReadMem_extdev_T<u8>(window+1) == 0xfe);
    WriteMem_extdev_T<u16>(control+4, 15);
    assert(get(control+4) == 1);
    put(control+4, 16);
    assert(get(window) == 0 && get(control+4) == 0);
    put(control+4, 1);
    assert(get(window) == 0xadbcfe00u);
    put(control+4, 0);
    assert(get(window) == 0);
    assert(ram.open("256") && !get(control+4));
    put(control+4, 15);
    assert(get(control-4) == 0);
    using namespace dc_ram_probe;
    const auto initial = dc_ram_report.digest;
    sample_bus(1, Bus{control}, Bus{window});
    sample_bus(1, Bus{control}, Bus{window});
    assert(dc_ram_report.status == 1 && dc_ram_report.digest == initial);
    sample_bus(2, Bus{control}, Bus{window});
    assert(dc_ram_report.status == 2 && dc_ram_report.errors == 0);
    assert(dc_ram_report.digest == 1150411573u && dc_ram_report.words == 120);
    assert(dc_ram_report.written == 65534 && dc_ram_report.bankMask == 65534);
    ram.close();
    assert(!ram.active());
    dc_ram_report.status = 0;
    sample_bus(3, Bus{control}, Bus{window});
    assert(dc_ram_report.status == 3);
    std::puts("PASS: 62914560 distinct 32-bit words, byte and halfword lanes, selector and reset");
}
'''


def test(core):
    source = core / 'core/hw/sh4'
    text = (source/'sh4_mem.cpp').read_text(encoding='utf8')
    start = text.index('template <class T>\nT DYNACALL ReadMem_extdev_T')
    handlers = text[start:text.index('addrspace::handler area5_handler;', start)]
    if handlers.count('helworks_dc::expansion().handles') != 2:
        raise ValueError('apply the RAM patch to the private source tree first')
    temp = Path(os.environ['HELWORKS_SWEET_TEMP']).resolve(strict=True)
    if temp.parent != Path('/mnt/c/sweet-temp'):
        raise ValueError('use a verified WSL Sweet Storage lease')
    out = temp/'test_dc_ram'
    subprocess.run(['g++', '-std=c++17', '-O2', '-Wall', '-Wextra', '-Werror',
                    '-I', str(source), '-I', str(Path(__file__).resolve().parent), '-x', 'c++', '-', '-o', str(out)],
                   input=(PREAMBLE + handlers + TEST).encode(),
                   env=dict(os.environ, TMPDIR=str(temp)), check=True)
    subprocess.run([str(out)], check=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('flycast', type=Path)
    test(parser.parse_args().flycast)
