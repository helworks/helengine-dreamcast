"""Build an edited Dreamcast module and replay to logical vblank 450."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, contextmanager
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from time import perf_counter

import dc_native as native
sys.path.insert(0,str(native.HERE.parent/'prepare'))
import gameplay


@contextmanager
def emulator():
    root = native.ROOT.resolve()
    lease = Path(os.environ['HELWORKS_SWEET_TEMP']).resolve(strict=True)
    if root.drive.upper()!='C:' or lease.parent!=Path('C:/sweet-temp'):
        raise ValueError('expected local checkout and lease')
    cmd = ['wsl.exe','-d','Ubuntu-24.04','--cd','/mnt/c'+root.as_posix()[2:],
           '--exec','env','HELWORKS_SWEET_TEMP=/mnt/c/sweet-temp/'+lease.name,
           'bash','tools/harness/runtime/run.sh','--','tools/harness/runtime/preview.py']
    with subprocess.Popen(cmd,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
        try:
            if proc.stdout.readline().strip()!=b'ready':
                raise RuntimeError('WSL preview unavailable')

            def send(run,index,sha,fresh=False):
                proc.stdin.write(json.dumps([run,index,sha,fresh]).encode()+b'\n')
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    raise RuntimeError('preview failed')
                reply = json.loads(line)
                if reply['elf']!=sha or reply['routeFrame']!=450 or (fresh and reply['mode']!='cold'):
                    raise ValueError('wrong replay')
                return reply
            yield send
        finally:
            proc.stdin.close()
            if proc.wait(timeout=45) and sys.exc_info()[0] is None:
                raise RuntimeError('WSL preview exited with error')


def output(run):
    if not re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}',run):
        raise ValueError('invalid name')
    return native.OUTPUT/run


def edit(version,edited):
    if version not in ('A','B','double','minus','position') and not re.fullmatch('gain-[1-9][0-9]?',version):
        return Path(version)
    base = native.PAIR/'A'/native.MODULE
    source = (base/'HarnessSceneComponent.cs').read_bytes()
    state = (base/'HarnessState.cs').read_bytes()
    if version=='double':
        state = state.replace(b'Tick++;',b'Tick += 2u;')
    if version=='position':
        source = source.replace(b'8 + (int)(result % 288u)',b'24 + (int)(result % 288u)')
    if version=='minus':
        source = source.replace(b'Tick * CodeGain + CodeRevision',b'Tick * CodeGain - CodeRevision')
    gain = int(version[5:]) if version.startswith('gain-') else (5 if version=='B' else 3)
    (edited/'HarnessSceneComponent.cs').write_bytes(source.replace(b'CodeGain = 3u;',f'CodeGain = {gain}u;'.encode()))
    (edited/'HarnessState.cs').write_bytes(state)
    return edited


def measure(run,variants):
    dest = output(run)
    dest.mkdir()
    start = perf_counter()
    seen = {}
    # Independent KOS, Roslyn and WSL startup. Each stack has one owner during
    # initialization. Join every task before unwinding even on a failed start.
    with ExitStack() as resources:
        with ThreadPoolExecutor(max_workers=3) as pool:
            launched = [pool.submit(resources.enter_context(ExitStack()).enter_context, factory())
                        for factory in (emulator, gameplay.Compiler, native.RapidCompiler)]
            send,worker,compiler = [job.result() for job in launched]
        edited = Path(tempfile.mkdtemp(dir=os.environ['HELWORKS_SWEET_TEMP'],prefix='dc-edit-'))
        setup = perf_counter()-start
        print('setup',round(setup,3),flush=True)
        for index,version in enumerate(variants):
            folder = dest/f'{index:02d}'
            folder.mkdir()
            t0 = perf_counter()
            src = edit(version,edited)
            tree = native.tree(src)
            gain, = gameplay.GAIN.findall((src/'HarnessSceneComponent.cs').read_bytes())
            emitted = worker.build(index,src)
            generated = perf_counter()
            slot = compiler.build(index,emitted)
            elf = folder/native.RUNTIME
            shutil.copyfile(slot/native.RUNTIME,elf)
            sha = native.sha(elf)
            ready = perf_counter()
            data = send(run,index,sha)
            done = perf_counter()
            state = data['state']
            if tree!=native.tree(src) or int(gain)!=state['gain']:
                raise ValueError('source changed or wrong gain')
            if src==edited and state['result']!=int(gain)*(32 if version=='double' else 16)+(-1 if version=='minus' else 1):
                raise ValueError('wrong result')
            if seen.setdefault(tuple(tree.items()),(sha,state))!=(sha,state):
                raise ValueError('unstable replay')
            data.update(version=version if src==edited else src.name,sources=tree,setup_s=setup,
                        codegen_s=generated-t0,edit_to_elf_s=ready-t0,edit_to_result_s=done-t0,**compiler.timing)
            (folder/'preview.json').write_text(json.dumps(data,indent=2)+'\n')
            print(index,data['version'],data['mode'],state['result'],state['rgb'][:10],
                  round(ready-t0,3),round(done-t0,3),flush=True)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',required=True)
    parser.add_argument('--stdin',action='store_true')
    parser.add_argument('variants',nargs='*')
    args = parser.parse_args()
    if args.stdin==bool(args.variants):
        parser.error('provide variants or --stdin')
    measure(args.run,(s.strip() for s in sys.stdin if s.strip()) if args.stdin else args.variants)
