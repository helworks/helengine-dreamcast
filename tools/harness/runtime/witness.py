"""SH-4 code identity at a real instruction stop inside a single-frame step."""
from pathlib import Path
import re
import struct

from dcsession import require, sha

MENU = '_ZN13MenuComponent6UpdateEv'
SCENE = '_ZN21HarnessSceneComponent6UpdateEv'
PRESENT = '_ZN21HarnessSceneComponent11PresentCodeEv'
RAM = 0x8C000000


def offset(address, length):
    require(length > 0 and RAM <= address < address + length <= RAM + 0x1000000,
            'outside Dreamcast P1 main RAM')
    return address - RAM


def function(full_elf_path, symbol):
    """Return (guest PC, linked bytes) for one exact ELF32 SH function."""
    return _extract(Path(full_elf_path).read_bytes(), symbol)


def _extract(data, symbol):
    require(data[:6] == b'\x7fELF\x01\x01' and struct.unpack_from('<HH', data, 16) == (2, 42),
            'expected ELF32 little-endian SuperH executable')
    table = struct.unpack_from('<I', data, 32)[0]
    stride, count = struct.unpack_from('<HH', data, 46)
    require(stride == 40 and table + count * stride <= len(data), 'bad section table')
    sections = list(struct.iter_unpack('<10I', data[table:table + count * stride]))
    names = {symbol.encode(), ('_' + symbol).encode()}
    found = []
    for section in sections:
        if section[1] != 2:  # SHT_SYMTAB
            continue
        start, length, link = section[4:7]
        require(section[9] == 16 and start + length <= len(data) and link < count, 'bad symtab')
        strings = sections[link]
        require(strings[1] == 3 and sum(strings[4:6]) <= len(data), 'bad strtab')
        names_blob = data[strings[4]:sum(strings[4:6])]
        for name, pc, size, info, _, index in struct.iter_unpack('<IIIBBH', data[start:start + length]):
            if info & 15 != 2 or not index:
                continue
            end = names_blob.find(b'\0', name)
            if end < 0 or names_blob[name:end] not in names:
                continue
            require(index < count and pc % 2 == size % 2 == 0, 'bad SH-4 function')
            offset(pc, size)
            code = sections[index]
            delta = pc - code[3]
            pos = code[4] + delta
            require(code[1] == 1 and code[2] & 6 == 6 and delta >= 0
                    and delta + size <= code[5] and pos + size <= len(data),
                    'function outside executable section')
            found.append((pc, data[pos:pos + size]))
    require(len(found) == 1, 'missing or ambiguous ELF function ' + symbol)
    return found[0]


class Witness:
    """Call step() once per frame. on_hit(phase, registers) runs while frozen."""

    def __init__(self, g, log, on_hit=None):
        self.g, self.log, self.on_hit = g, log, on_hit
        self.armed = None

    def read(self, address, size):
        return self.g.read(offset(address, size), size)

    def u32(self, address):
        return int.from_bytes(self.read(address, 4), 'little')

    def _text(self, component, field):
        # TextComponent::TextValue is a managed libstdc++ string, followed by IsNull.
        text = self.u32(component + field)
        header = self.read(text + 0x40, 25)
        ptr, length = struct.unpack_from('<II', header)
        require(header[24] == 0 and 0 < length <= 32, 'invalid HUD string header')
        raw = self.read(ptr, length + 1)
        require(raw[-1:] == b'\0' and raw[:-1].isascii() and b'\0' not in raw[:-1],
                'invalid HUD string')
        return offset(ptr, length + 1), raw

    def result(self, component):
        """Return the MCP offset and exact NUL-terminated SeenText receipt."""
        address, raw = self._text(component, 0x54)
        require(re.fullmatch(rb'RESULT [0-9]{1,10}\x00', raw), 'unexpected RESULT text')
        return address, raw

    def hud(self, component):
        held = self._text(component, 0x50)[1]
        seen = self.result(component)[1]
        return held[:-1].decode('ascii'), seen[:-1].decode('ascii')

    def elapsed(self, address):
        raw = self.read(address, 8)
        seconds, = struct.unpack('<d', raw)
        require(0 <= seconds < (1 << 53) / 1_000_000, 'invalid Core elapsed time')
        value = int(seconds * 1_000_000)
        self.log.counter('menu', self.g.frame, value, offset(address, 8), raw)
        return value

    def counter(self, phase, address):
        raw = self.read(address, 4)
        value = int.from_bytes(raw, 'little')
        self.log.counter(phase, self.g.frame, value, offset(address, 4), raw)
        return value

    def arm(self, phase, start, expected):
        require(self.armed is None and phase in ('menu', 'scene'), 'invalid witness phase')
        offset(start, len(expected))
        require(start % 2 == len(expected) % 2 == 0, 'unaligned code')
        self.g.status()
        drain = self.g.call('poll_events')
        require(drain['events'] == [] and drain['dropped'] == 0, 'stale breakpoint events')
        bp = self.g.call('set_breakpoint', dict(kind='exec', memory_type='ram', start=hex(start),
                                                end=hex(start), pause_on_hit=True))
        require(bp['set'] is True and type(bp['id']) is int and bp['id'] > 0, 'breakpoint refused')
        self.armed = (bp['id'], phase, start, bytes(expected))

    def _clear(self):
        result = self.g.call('clear_breakpoint', dict(id=self.armed[0]))
        require(result['cleared'] == 1, 'breakpoint cleanup failed')
        self.armed = None

    def close(self):
        if self.armed is not None:
            phase = self.armed[1]
            self._clear()
            raise ValueError('missing breakpoint hit for ' + phase)

    def _observe(self):
        bid, phase, start, expected = self.armed
        g = self.g
        g.status()
        poll = g.call('poll_events')
        require(poll['dropped'] == 0 and len(poll['events']) == 1, 'ambiguous breakpoint event')
        event = poll['events'][0]
        regs = g.registers()['state']
        require(event['breakpoint_id'] == bid and event['pc'] == event['registers']['pc']
                == regs['cpu.pc'] == start and event['registers']['r4'] == regs['cpu.r4'],
                'breakpoint register mismatch')
        actual = self.read(start, len(expected))
        require(actual == expected, 'guest code differs from ELF at ' + hex(start))
        self.log.pc(phase, g.frame, regs['cpu.pc'], start, start + len(expected))
        self.log.code(phase, g.frame, sha(expected), sha(actual), len(actual))
        if self.on_hit:
            self.on_hit(phase, regs)

    def step(self):
        """Advance one vblank, even if stopped before an instruction. Return whether hit."""
        g = self.g
        if self.armed is None:
            g.step(1)
            return False
        result = g.call('step', dict(unit='frames', count=1))
        if result['status'] == 'completed':
            require(result['frame'] == g.frame + 1 and result['state'] == 'frozen', 'wrong frame')
            g.frame += 1
            return False
        try:
            require(result['status'] == 'interrupted' and result['reason'] == 'breakpoint'
                    and result['frame'] == g.frame and result['state'] == 'frozen', 'wrong stop')
            self._observe()
        finally:
            self._clear()
        g.step(1)
        return True
