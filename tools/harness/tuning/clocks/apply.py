"""Install over the EmuCap-instrumented Flycast core in a disposable tree."""
import argparse
from pathlib import Path

NS = "helworks_dc_clocks::profile()"
HEADER = "core/helworks_dc_clocks.h"
EDITS = {
    "core/hw/sh4/sh4_cycles.h": [
        ('#include "sh4_sched.h"', '#include "sh4_sched.h"\n#include "helworks_dc_clocks.h"'),
        ('ctx->cycle_counter -= countCycles(op);',
         f'ctx->cycle_counter -= {NS}.issue(countCycles(op));'),
        ('memoryOps = static_cast<u32>(memOps);',
         f'memoryOps = static_cast<u32>(memOps);\n\t\t{NS}.pack(unit, memoryOps);'),
        ('if (unit > static_cast<u32>(CO) || memoryOps > 4) return false;',
         f'if (!{NS}.unpack(unit, memoryOps)) return false;\n\t\t'
         'if (unit > static_cast<u32>(CO) || memoryOps > 4) return false;'),
    ],
    "core/hw/sh4/interpr/sh4_interpreter.cpp": [
        ('sh4cycles.reset();', f'sh4cycles.reset();\n\t{NS}.remainder = 0;'),
    ],
    "core/emucap_state.h": [
        ('#pragma once', '#pragma once\n#include "helworks_dc_clocks.h"'),
        ('if (parsed_unit > 5 || parsed_memory > 4',
         f'if (!{NS}.valid(static_cast<std::uint32_t>(parsed_unit), static_cast<std::uint32_t>(parsed_memory))'),
    ],
    "core/hw/pvr/spg.cpp": [
        ('#include "spg.h"', '#include "spg.h"\n#include "helworks_dc_clocks.h"'),
        ('sh4_sched_request(render_end_schid, cycles);',
         f'sh4_sched_request(render_end_schid, {NS}.delay(cycles));'),
    ],
}


def apply(root):
    edits = {}
    for name, rules in EDITS.items():
        path = root / name
        if path.resolve() != path or path.stat().st_nlink != 1:
            raise ValueError(f'expected private file {path}')
        src = path.read_bytes()
        for old, new in rules:
            if src.count(old.encode()) != 1:
                raise ValueError(f'{name}: missing or ambiguous {old}')
            src = src.replace(old.encode(), new.encode())
        edits[path] = src
    with (root / HEADER).open("xb") as output:
        output.write(Path(__file__).with_name("clocks.h").read_bytes())
    for path, src in edits.items():
        path.write_bytes(src)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('flycast', type=Path)
    apply(parser.parse_args().flycast.resolve(strict=True))
