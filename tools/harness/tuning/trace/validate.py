"""Check a Flycast PVR trace without starting Flycast. Input bytes are little endian."""
import argparse
from collections import Counter
from hashlib import sha256
import json
from pathlib import Path
import re

LIMIT = 256 * 1024 * 1024
LISTS = ('opaque', 'opaque_modifier', 'translucent', 'translucent_modifier', 'punch_through')
FIELDS = {
    'init': ('base', 'pass', 'continuation'),
    'reset': (), 'ignored': (), 'overflow': (),
    'start_render': ('ticks', 'passes', 'context', 'base', 'fb'),
    'queued': (), 'process': ('base', 'width', 'height', 'rtt'),
    'render': (), 'framebuffer': (), 'present': (),
    'render_done': ('ticks', 'cycles', 'jitter'),
    'vblank': ('ticks', 'blocks', 'vblank'),
    'end': ('ticks', 'blocks', 'vblank'),
}


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


class Parser:
    """Mirror ta.cpp's 8-state FIFO parser using the PCW and the preceding list."""
    def __init__(self):
        self.state = 0
        self.list = 7
        self.raw = sha256()
        self.params = Counter()
        self.lists = Counter()
        self.ends = 0
        self.textured = 0

    def block(self, row):
        require(type(row['state']) is int and type(row['list']) is int
                and (row['state'],row['list']) == (self.state,self.list), 'TA state/list mismatch')
        require(re.fullmatch('[0-9a-f]{64}',row['hex']), 'invalid TA data')
        raw = bytes.fromhex(row['hex'])
        self.raw.update(raw)
        if self.state >= 4:
            # A second half has no PCW. It may begin with any bit pattern.
            self.state = (1,2,2,3)[self.state-4]
            return
        pcw = int.from_bytes(raw[:4], 'little')
        kind = pcw >> 29
        if kind in (0,4,5) and self.list == 7:
            self.list = (pcw >> 24) & 7
            require(self.list < len(LISTS), 'reserved TA list')
        if kind == 0:
            self.params['end'] += 1
            self.lists[LISTS[self.list]] += 1
            self.list = 7
            self.state = 0
        elif kind == 1:
            self.params['clip'] += 1
        elif kind == 2:
            self.params['object_list'] += 1
        elif kind == 4:
            if self.list in (1,3):
                self.params['modifier'] += 1
                self.state = 3
            else:
                self.params['polygon'] += 1
                textured = bool(pcw & 8)
                volume = bool(pcw & 64)
                color = (pcw >> 4) & 3
                self.textured += textured
                require(not (volume and color == 1), 'invalid two-volume floating color')
                long_vertex = textured and (volume or color == 1)
                long_header = color == 2 and (volume or (textured and pcw & 4))
                self.state = (4 if long_header else 1) + int(long_vertex)
        elif kind == 5:
            require(self.list not in (1,3), 'sprite in modifier list')
            self.params['sprite'] += 1
            self.state = 2
        elif kind == 7:
            require(self.state, 'vertex without header')
            self.params['vertex'] += 1
            self.ends += (pcw >> 28) & 1
            if self.state > 1:
                self.state += 4
        else:
            raise ValueError('reserved TA parameter')


def validate(path, partial=False):
    require(path.stat().st_size <= LIMIT, 'trace exceeds 256 MiB')
    counts = dict.fromkeys(['blocks', *(k for k in FIELDS if k not in ('vblank','end'))], 0)
    previous = counts.copy()
    intervals = []
    parser = Parser()
    closed = False
    sequence = 0
    with path.open('rb') as stream:
        while line := stream.readline(1024):
            sequence += 1
            require(not closed and line.endswith(b'\n'), 'truncated or trailing data')
            row = json.loads(line)
            kind = row['type']
            require(kind != 'error', 'tracer reported loss')
            require(type(row['n']) is int and row['n'] == sequence, 'event sequence mismatch')
            if sequence == 1:
                require(kind == 'start' and row['format'] == 'helworks-dc-pvr/1', 'bad header')
                continue
            if kind == 'ta':
                parser.block(row)
                counts['blocks'] += 1
                continue
            require(kind in FIELDS, 'unknown event type')
            for field in FIELDS[kind]:
                value = row[field]
                lo, hi = 0, 0xffffffff
                if field == 'ticks':
                    hi = 0xffffffffffffffff
                elif field in ('context','continuation','rtt'):
                    hi = 1
                elif field in ('cycles','jitter'):
                    lo, hi = -0x80000000, 0x7fffffff
                require(type(value) is int and lo <= value <= hi, f'invalid {field}')
            if kind in ('vblank','end'):
                closed = kind == 'end'
                require(row['blocks'] == counts['blocks'] and row['vblank'] == len(intervals)+int(not closed),
                        'counter mismatch')
                if not closed:
                    delta = {k: v-previous[k] for k,v in counts.items()}
                    intervals.append(dict(vblank=row['vblank'], ticks=row['ticks'], **delta))
                    previous = counts.copy()
                continue
            counts[kind] += 1
            if kind == 'init':
                parser.state, parser.list = 0, 7
            elif kind == 'reset':
                parser.state = 0
            elif kind == 'render':
                require(counts['render'] <= counts['process'], 'render without process')
    require(intervals, 'no VBlank observed')
    require(closed or (partial and kind == 'vblank'), 'missing end or incomplete interval')
    require(not counts['overflow'], 'TA buffer overflow')
    require(not (closed and parser.state >= 4), 'truncated 64-byte parameter')
    return dict(**counts, closed=closed, vblanks=len(intervals), taBytes=32*counts['blocks'],
                taSha256=parser.raw.hexdigest(), parameters=dict(parser.params),
                endedLists=dict(parser.lists), texturedPolygons=parser.textured,
                endOfStripFlags=parser.ends, pendingSecondHalf=parser.state >= 4,
                intervals=intervals, afterLastVblank={k:v-previous[k] for k,v in counts.items()})


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('log', type=Path)
    cli.add_argument('--partial', action='store_true', help='accept an open trace ending at VBlank')
    args = cli.parse_args()
    try:
        print(json.dumps(validate(args.log, args.partial), indent=2))
    except (OSError, KeyError, TypeError, ValueError) as exc:
        cli.error(str(exc))
