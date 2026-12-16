"""Local Dreamcast development builds from the staged Demo Disc Harness pair."""
import argparse
import hashlib
import io
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
from time import perf_counter

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
OUTPUT = ROOT.parent/'builds/helengine-dc/code-iteration-20261216'
PAIR = OUTPUT.parent/'code-pair-20261216'
PRESET = OUTPUT/'kit'
RUNTIME = 'helengine_dc.runtime.elf'
MODULE = Path('assets/codebase/Harness')
GENERATED = tuple(name+ext for name in ('HarnessSceneComponent', 'HarnessState') for ext in ('.cpp', '.hpp'))


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def tree(root):
    files = {}
    for path in sorted(root.rglob('*')):
        if path.is_symlink():
            raise ValueError(f'linked source: {path.name}')
        if path.is_file():
            files[path.relative_to(root).as_posix()] = sha(path)
    if not files:
        raise ValueError(f'no inputs in {root}')
    return files


def slot_dir():
    base = Path(os.environ['HELWORKS_SWEET_TEMP'])
    if base.parent != Path('C:/sweet-temp') or base.resolve(strict=True) != base:
        raise ValueError('expected an absolute verified Sweet Storage lease')
    slot = Path(tempfile.mkdtemp(dir=base, prefix='dc-native-'))
    for name in ('ram', 'input'):
        (slot/name).mkdir()
    return slot


def lock():
    fields = dict(line.split('=', 1) for line in (ROOT/'toolchain-lock.txt').read_text().splitlines()
                  if '=' in line and not line.startswith('#'))
    image = subprocess.check_output(['docker', 'image', 'inspect', fields['LocalImageTag'],
                                     '--format', '{{.Id}}'], text=True).strip()
    if image != fields['LocalImageId']:
        raise ValueError('the installed Dreamcast SDK differs from toolchain-lock.txt')
    return image, fields['KosCommit']


def inputs(base):
    units = split((base/'generated-core/helengine_core_unity.cpp').read_bytes())
    return dict(source=tree(ROOT/'src'), generated=tree(base/'generated-core'),
                unity=[hashlib.sha256(unit).hexdigest() for unit in units],
                content=tree(base/'content'), catalog=tree(base/'catalog'),
                make=sha(ROOT/'Makefile'), worker=sha(HERE/'dc_worker.sh'),
                rules=sha(HERE/'dc_iteration.mk'), toolchain=sha(ROOT/'toolchain-lock.txt'))


def split(unity):
    names = (b'HarnessSceneComponent', b'HarnessState', b'GeneratedRuntimeHarnessSceneComponentDeserializer')
    selected = {b'#include "'+name+b'.cpp"' for name in names}
    lines = unity.splitlines(keepends=True)
    body = [line for line in lines if line.strip() in selected]
    if len(body) != 3 or {line.strip() for line in body} != selected:
        raise ValueError('missing or duplicate finalized gameplay units')
    return b''.join(line for line in lines if line.strip() not in selected), b''.join(body)


def stage(slot, base):
    snapshot = inputs(base)
    core = base/'generated-core'
    engine, game = split((core/'helengine_core_unity.cpp').read_bytes())
    with tarfile.open(slot/'source.tar', 'w') as archive:
        for path, name in [(ROOT/'Makefile','Makefile'), (ROOT/'src','src'), (core,'generated'),
                           (base/'content','content'), (base/'catalog','catalog'),
                           (HERE/'dc_iteration.mk','dc_iteration.mk')]:
            archive.add(path, name)
        for name, data in (('dc_engine.cpp', engine), ('dc_gameplay.cpp', game)):
            entry = tarfile.TarInfo(name)
            entry.size = len(data)
            archive.addfile(entry, io.BytesIO(data))
    if snapshot != inputs(base):
        raise RuntimeError('Dreamcast inputs changed during staging')
    return snapshot


def command(slot, mode, debug=False):
    image, kos = lock()
    (slot/'worker.sh').write_bytes((HERE/'dc_worker.sh').read_bytes().replace(b'\r\n', b'\n'))
    return ['docker', 'run', '--rm', '-i', '--pull=never', '--network=none',
            '--cpus=4', '--memory=4g', '-v', f'{slot}:/slot', '--tmpfs', '/slot/ram:rw,size=1g',
            '-e', f'EXPECTED_KOS={kos}', '-e', f'DEBUG_PRODUCTS={int(debug)}',
            '--entrypoint', '/bin/bash', image, '/slot/worker.sh', mode]


def prepare(kit=PRESET):
    if kit.exists():
        raise FileExistsError(kit)
    slot = slot_dir()
    source = PAIR/'A'
    start = perf_counter()
    snapshot = stage(slot, source)
    print('Preparing KOS objects in', slot, flush=True)
    result = subprocess.run(command(slot, 'prepare'), stdin=subprocess.DEVNULL)
    if result.returncode:
        log = slot/'fixed.log'
        if log.exists():
            print(log.read_text(errors='replace')[-2500:], file=sys.stderr)
        result.check_returncode()
    if inputs(source) != snapshot:
        raise RuntimeError('Dreamcast inputs changed during compilation')
    with tarfile.open(slot/'fixed.tar') as archive:
        objects = archive.extractfile('out/objects.txt').read().decode().splitlines()
        if 'out/obj/generated/generated_unity.o' not in objects or len(objects) != len(set(objects)):
            raise ValueError('incomplete or duplicate KOS objects')
        if any(archive.getmember(name).size == 0 for name in objects):
            raise ValueError('empty object')
    kit.mkdir(parents=True)
    for name in ('fixed.tar','fixed.log'):
        shutil.copyfile(slot/name, kit/name)
    manifest = dict(inputs=snapshot, objects=objects, sha256=sha(kit/'fixed.tar'), setup_s=perf_counter()-start)
    (kit/'manifest.json').write_text(json.dumps(manifest, indent=2)+'\n')
    print('Prepared', len(objects), 'objects in', round(manifest['setup_s'],3), 's', flush=True)


def loads(path):
    data = path.read_bytes()
    if data[:7] != b'\x7fELF\x01\x01\x01' or struct.unpack_from('<HH', data, 16) != (2,42):
        raise ValueError('expected SH-4 little-endian ELF32')
    entry, start = struct.unpack_from('<II', data, 24)
    stride, count = struct.unpack_from('<HH', data, 42)
    if stride != 32 or start+stride*count > len(data):
        raise ValueError('invalid program headers')
    segments = []
    for i in range(count):
        kind, pos, vaddr, paddr, size, mem, flags, _ = struct.unpack_from('<8I', data, start+stride*i)
        if kind == 1:
            if pos+size > len(data) or size > mem:
                raise ValueError('truncated PT_LOAD')
            segments.append((vaddr,paddr,size,mem,flags,hashlib.sha256(data[pos:pos+size]).hexdigest()))
    if not segments or not any(va <= entry < va+size and flags & 1 for va,_,size,_,flags,_ in segments):
        raise ValueError('entry outside executable load segments')
    return entry, segments


class Compiler:
    def __init__(self, kit=PRESET, *, rom_only=True):
        self.slot = slot_dir()
        self.rom_only = rom_only
        self.snapshot = stage(self.slot, PAIR/'A')
        meta = json.loads((kit/'manifest.json').read_bytes())
        if self.snapshot != meta['inputs']:
            raise ValueError('KOS inputs changed, prepare a new kit')
        shutil.copyfile(kit/'fixed.tar', self.slot/'fixed.tar')
        if sha(self.slot/'fixed.tar') != meta['sha256']:
            raise ValueError('corrupt KOS kit')
        self.cmd = command(self.slot, 'session', not rom_only)

    def __enter__(self):
        self.proc = subprocess.Popen(self.cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        if self.proc.stdout.readline().strip() != b'ready':
            self.close()
            log = self.slot/'warm.log'
            detail = log.read_text(errors='replace')[-1500:] if log.exists() else ''
            raise RuntimeError(f'KOS container failed to initialize {detail}')
        return self

    def close(self):
        self.proc.stdin.close()
        self.proc.wait(timeout=30)
        self.proc.stdout.close()

    def __exit__(self, *exc):
        self.close()

    def build(self, index, emitted):
        if type(index) is not int or index < 0:
            raise ValueError('invalid request index')
        begin = perf_counter()
        for name in GENERATED:
            shutil.copyfile(emitted/name, self.slot/'input'/name)
        request = f'{index}\n'.encode()
        self.proc.stdin.write(request)
        self.proc.stdin.flush()
        if self.proc.stdout.readline() != request:
            raise RuntimeError((self.slot/'log').read_text(errors='replace')[-2400:])
        runtime = self.slot/RUNTIME
        expected = {f'generated/{key}':sha(emitted/key) for key in GENERATED}
        expected['out/'+RUNTIME] = sha(runtime)
        received = {}
        for line in (self.slot/'hashes').read_text().splitlines():
            digest, name = line.split()
            received[name] = digest
        if expected != received or runtime.stat().st_size > 16<<20:
            raise ValueError('runtime too large or container transfer mismatch')
        self.layout = loads(runtime)
        if not self.rom_only and self.layout != loads(self.slot/'helengine_dc.elf'):
            raise ValueError('debug stripping changed load image')
        start, compiled, linked, stripped = map(float, (self.slot/'phases').read_text().split())
        self.timing = dict(compile_s=compiled-start, link_s=linked-compiled, strip_s=stripped-linked,
                           native_s=perf_counter()-begin)
        return self.slot


class QuickCompiler(Compiler):
    """Precompile invariant gameplay headers once, using the same fixed kit."""
    rules = 'dc_quick.mk'
    prefix = b'dc_prefix.hpp.gch'

    def __init__(self, kit=PRESET, *, rom_only=True):
        super().__init__(kit, rom_only=rom_only)
        shutil.copyfile(HERE/self.rules, self.slot/'dc_quick.mk')
        script = self.slot/'worker.sh'
        data = script.read_bytes()
        if data.count(b'echo ready') != 1:
            raise ValueError('unexpected KOS startup')
        script.write_bytes(data.replace(b'echo ready',
            b'cat /slot/dc_quick.mk >> dc_iteration.mk\nbuild warm > /slot/warm.log 2>&1\necho ready'))

    def build(self, index, emitted):
        folder = super().build(index, emitted)
        if b'! /slot/ram/'+self.prefix not in (folder/'log').read_bytes():
            raise ValueError('KOS skipped precompiled header')
        return folder


class RapidCompiler(QuickCompiler):
    """Reuse explicit runtime template instantiations for the pinned Harness ABI."""
    rules = 'dc_rapid.mk'
    prefix = b'dc_fast.hpp.gch'

    def __init__(self, kit=PRESET, *, rom_only=True):
        super().__init__(kit, rom_only=rom_only)
        shutil.copyfile(HERE/'dc_templates.inc', self.slot/'templates.cpp')


def require_pair(base, variant):
    """Check every native file outside the four regenerated gameplay units."""
    original, current = inputs(base), inputs(variant)
    ignored = {*GENERATED, 'generated_windows_handoff.cmake', 'cpp-conversion-report.json'}
    for snapshot in (original, current):
        for key in ignored:
            snapshot['generated'].pop(key, None)
    if original != current:
        raise ValueError('variant changes assets, engine, catalog or another generated module')


def run(run_id, variants, kit, rom_only=False, managed=False, quick=False):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}', run_id):
        raise ValueError('invalid run name')
    dest = OUTPUT/run_id
    dest.mkdir(parents=True)
    start = perf_counter()
    from contextlib import nullcontext
    converter = nullcontext()
    if managed:
        sys.path.insert(0, str(HERE.parent/'prepare'))
        import gameplay
        converter = gameplay.Compiler()
    native = RapidCompiler if quick == 'rapid' else QuickCompiler if quick else Compiler
    with native(kit, rom_only=rom_only) as compiler, converter as worker:
        setup = perf_counter()-start
        seen = {}
        for index, variant in enumerate(variants):
            known = variant in ('A', 'B')
            if not known and not worker:
                raise ValueError('arbitrary source directories require --managed')
            if variant == 'B':
                require_pair(PAIR/'A', PAIR/'B')
            source = PAIR/variant/MODULE if known else Path(variant)
            baseline = PAIR/variant/'generated-core' if known else None
            before = tree(source)
            begin = perf_counter()
            emitted = worker.build(index, source) if worker else baseline
            if known and worker:
                if any(sha(emitted/name) != sha(baseline/name) for name in GENERATED):
                    raise ValueError('independent conversion differs from CLI')
            generated = perf_counter()
            folder = compiler.build(index, emitted)
            ready = perf_counter()
            digest = sha(folder/RUNTIME)
            if before != tree(source) or seen.setdefault(tuple(before.items()), digest) != digest:
                raise ValueError('unstable source or runtime')
            output = dest/f'{index:02d}'
            output.mkdir()
            products = [RUNTIME, 'log']
            if not rom_only:
                products += ['helengine_dc.elf', 'helengine_dc.map']
            for name in products:
                shutil.copyfile(folder/name, output/name)
            if managed and not known:
                for name in ('HarnessSceneComponent.cs', 'HarnessState.cs'):
                    shutil.copyfile(source/name, output/name)
                    if sha(output/name) != before[name]:
                        raise ValueError('source changed while retaining edit')
            info = dict(variant=variant if known else source.name, runtime_sha256=digest,
                        setup_s=setup, codegen_s=generated-begin if managed else None,
                        edit_to_elf_s=ready-begin, **compiler.timing)
            print(json.dumps(info), flush=True)
            info.update(inputs=before, generated={key:sha(emitted/key) for key in GENERATED},
                        kit=sha(kit/'manifest.json'), layout=compiler.layout, managed=managed,
                        quick=sha(HERE/native.rules) if quick else None,
                        templates=sha(HERE/'dc_templates.inc') if native is RapidCompiler else None)
            (output/'receipt.json').write_text(json.dumps(info, indent=2)+'\n')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--prepare', action='store_true', help='create a new kit from the staged A project')
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--quick', action='store_true', help='precompile fixed gameplay headers')
    mode.add_argument('--rapid', action='store_true', help='also precompile fixed runtime templates')
    parser.add_argument('--kit', type=Path, default=PRESET)
    parser.add_argument('--run', help='new output directory name')
    parser.add_argument('--rom-only', action='store_true', help='export the stripped runtime only')
    parser.add_argument('--managed', action='store_true', help='start from C# sources in a resident session')
    parser.add_argument('variants', nargs='*', help='A, B or a directory with the two Harness C# files')
    args = parser.parse_args()
    if args.prepare:
        prepare(args.kit)
    if args.variants:
        if not args.run:
            parser.error('variants require --run')
        run(args.run, args.variants, args.kit, args.rom_only, args.managed, 'rapid' if args.rapid else args.quick)
    elif not args.prepare:
        parser.error('provide --prepare or one or more variants')
