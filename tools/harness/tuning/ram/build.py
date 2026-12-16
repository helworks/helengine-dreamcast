"""Build the optional bank probe using the staged DC Code A variant and KOS object kit."""
import json
from pathlib import Path
import re
import shutil
import struct
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]/'iteration'))
import dc_native as native

DEST = native.OUTPUT.parent/'tuning-20261216/ram-guest'
FIELDS = ('magic version status completed errors digest words bankMask written firstBank '
          'firstOffset expected actual gameTick capacityMiB nativeMarker').split()
OFFSETS = (0, 4, 0xfffc, 0x10000, 0x7ffffc, 0x800000, 0xfffff8, 0xfffffc)
MARKER = b'DCR256M!'


def expected(enabled=True):
    digest = 2166136261
    if enabled:
        for bank in range(15, 0, -1):
            for offset in OFFSETS:
                value = ((bank << 24 | offset) * 0x9e3779b1) ^ 0x613cfd17
                digest = ((digest ^ value) * 16777619) & 0xffffffff
    mask = 0xfffe if enabled else 0
    magic, version = struct.unpack('<II', MARKER)
    return dict(magic=magic, version=version, status=2 if enabled else 3, completed=15 if enabled else 0,
                errors=0, digest=digest, words=120 if enabled else 0, bankMask=mask, written=mask,
                firstBank=0xffffffff, firstOffset=0, expected=0, actual=0, gameTick=2 if enabled else 1,
                capacityMiB=256 if enabled else 16, nativeMarker=0x613cfd17 if enabled else 0)


def report_address(elf):
    data = elf.read_bytes()
    if data[:7] != b'\x7fELF\x01\x01\x01' or struct.unpack_from('<HH', data, 16) != (2, 42):
        raise ValueError('expected little-endian SH-4 ELF32')
    table, = struct.unpack_from('<I', data, 32)
    stride, count = struct.unpack_from('<HH', data, 46)
    if stride != 40 or table + count*40 > len(data):
        raise ValueError('invalid section table')
    sections = [struct.unpack_from('<10I', data, table+40*i) for i in range(count)]
    found = []
    for section in sections:
        if section[1] != 2:
            continue
        strings = sections[section[6]][4]
        for start in range(section[4], section[4]+section[5], 16):
            key, addr, length, info, _, segment = struct.unpack_from('<3IBBH', data, start)
            if not data.startswith((b'dc_ram_report\0', b'_dc_ram_report\0'), strings+key):
                continue
            target = sections[segment]
            pos = target[4]+addr-target[3]
            if (info & 15 != 1 or length != 64 or not 0x8c000000 <= addr <= 0x8cffffc0
                    or addr % 16 or data[pos:pos+8] != MARKER or target[2] & 3 != 3):
                raise ValueError('invalid report layout')
            found.append(addr)
    address, = found
    return address


def instrument(folder):
    base = native.PAIR/'A/generated-core'
    for name in native.GENERATED:
        shutil.copyfile(base/name, folder/name)
    component = folder/'HarnessSceneComponent.cpp'
    original = component.read_bytes()
    match, = re.finditer(rb'void HarnessSceneComponent::PresentCode\(\)\r?\n\{', original)
    hook = b'\nif (this->StateValue->Tick) dc_ram_probe::sample(this->StateValue->Tick);\n'
    probe = HERE/'probe.hpp'
    component.write_bytes(probe.read_bytes().replace(b'#pragma once', b'', 1) + b'\n' +
                          original[:match.end()] + hook + original[match.end():])
    return dict(baseline=native.sha(base/component.name), instrumented=native.sha(component),
                probe=native.sha(probe))


def main():
    if DEST.exists():
        raise FileExistsError(DEST)
    folder = native.slot_dir()/'input'
    sources = instrument(folder)
    with native.Compiler(native.PRESET, rom_only=False) as compiler:
        built = compiler.build(0, folder)
    address = report_address(built/'helengine_dc.elf')
    if not any(va <= address <= va+size-64 and flags & 2
               for va, _, size, _, flags, _ in compiler.layout[1]):
        raise ValueError('missing writable report in runtime image')
    DEST.mkdir(parents=True)
    for name in (native.RUNTIME, 'helengine_dc.elf', 'helengine_dc.map', 'log'):
        shutil.copyfile(built/name, DEST/name)
    info = dict(sources=sources, imageSha256=native.sha(DEST/native.RUNTIME),
                elfSha256=native.sha(DEST/'helengine_dc.elf'), kit=native.sha(native.PRESET/'manifest.json'),
                marker=MARKER.decode(), virtualAddress=address, ramOffset=address-0x8c000000,
                fieldsLE32=FIELDS, offsets=OFFSETS, expected=expected(), unexpanded=expected(False))
    (DEST/'manifest.json').write_text(json.dumps(info, indent=2)+'\n', encoding='utf8')
    print(json.dumps(info))


if __name__ == '__main__':
    main()
