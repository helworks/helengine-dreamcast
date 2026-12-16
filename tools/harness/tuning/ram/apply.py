"""Install the optional DC bank window in a disposable EmuCap Flycast source tree."""
from pathlib import Path
import argparse

HEADER = 'helworks_ram.h'
INCLUDE = '#include "hw/sh4/helworks_ram.h"\n'


def insert(text, anchor, addition):
    if text.count(anchor) != 1 or anchor + addition in text:
        raise ValueError(f'unexpected or previously patched source: {anchor!r}')
    return text.replace(anchor, anchor + addition)


def apply(fly):
    core = Path(fly).resolve(strict=True) / 'core'
    sh4 = core / 'hw/sh4/sh4_mem.cpp'
    state = core / 'serialize.cpp'
    bridge = core / 'emucap.cpp'
    header = sh4.with_name(HEADER)
    for path in (sh4, state, bridge, header):
        if path.resolve() != path or path.is_symlink():
            raise ValueError(f'not a regular copy: {path}')
    if header.exists():
        raise ValueError('already patched')
    sources = {p: insert(p.read_text(encoding='utf8'), anchor, INCLUDE) for p, anchor in (
        (sh4, '#include "sh4_mem.h"\n'),
        (state, '#include "serialize.h"\n'),
        (bridge, '#include "emucap_state.h"\n'),
    )}
    mem = sources[sh4]
    mem = insert(mem, 'T DYNACALL ReadMem_extdev_T(u32 addr)\n{\n',
                 '\tif (helworks_dc::expansion().handles(addr))\n'
                 '\t\treturn helworks_dc::expansion().read<T>(addr);\n')
    mem = insert(mem, 'void DYNACALL WriteMem_extdev_T(u32 addr,T data)\n{\n',
                 '\tif (helworks_dc::expansion().handles(addr))\n'
                 '\t\treturn helworks_dc::expansion().write<T>(addr, data);\n')
    mem = insert(mem, 'void mem_Reset(bool hard)\n{\n', '''\tif (hard)
\t{
\t\tauto& banks = helworks_dc::expansion();
\t\tif (!banks.open(std::getenv("HELWORKS_DC_RAM")))
\t\t\tthrow FlycastException("Invalid HELWORKS_DC_RAM or failed allocation");
\t\tif (banks.active() && (!settings.platform.isConsole() || RAM_SIZE != (16u << 20)))
\t\t{
\t\t\tbanks.close();
\t\t\tthrow FlycastException("Banked RAM requires a 16 MiB Dreamcast");
\t\t}
\t}
''')
    sources[sh4] = insert(mem, 'void mem_Term()\n{\n', '\thelworks_dc::expansion().close();\n')
    for fn in ('dc_serialize(Serializer& ser)', 'dc_deserialize(Deserializer& deser)'):
        sources[state] = insert(sources[state], f'void {fn}\n{{\n',
                                '\tif (helworks_dc::expansion().active())\n'
                                '\t\tthrow SerializeBase::Exception("Banked RAM requires cold boot");\n')
    for op in ('save', 'load'):
        sources[bridge] = insert(sources[bridge],
            'void handle_' + op + '_state(long id, const std::string& line) {\n',
            '\tif (helworks_dc::expansion().active()) {\n'
            '\t\treply_err(id, "unsupported", "Banked RAM requires cold boot"); return;\n\t}\n')
    with header.open('xb') as output:
        output.write(Path(__file__).with_name(HEADER).read_bytes())
    for path, content in sources.items():
        path.write_bytes(content.encode())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('flycast', type=Path)
    apply(parser.parse_args().flycast)
