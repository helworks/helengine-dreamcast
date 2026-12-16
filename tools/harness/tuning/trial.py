"""One cold Dreamcast Demo Disc observation, only under runtime/run.sh."""
import argparse
import json
import os
from pathlib import Path
import shutil
import struct
import sys
from time import monotonic

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent/'runtime'))
import dcsession as dc
from presentation import Presentation, image

TUNED = '9efcced97de0496770197447dd9cca3cd7224ae8e60571e50666e30ece83b7fa'
REPLAY = '052cdc33e4ef0e9422f9234dd85ab1a3c085c812e02d8161d8d5e76676d3f57a'
PROBE = '4b3b29c6dbb70088b3728307e38f1121be32ea9ecf176b793f34f1f12b8ae39f'
MANIFEST = '328b5b03c107c7d7820e85b1b2b785de10cd452848d05b04fe0999d5ce5d4972'
CODE_ROUTE = [(300,''),(335,''),(350,'a'),(365,''),(380,'a'),(410,''),(450,'')]
REPLAY_ROUTE = [(120,''),(300,None),(360,None)]
PROFILES = {'stock': (100,100,16), 'cpu': (800,100,16), 'pvr': (100,800,16),
            'maxcpu': (8000,100,16), 'maxpvr': (100,8000,16), 'maxboth': (8000,8000,256),
            'ram': (100,100,256), 'combined': (800,800,256)}


def save_logs(home, out):
    if not out.is_dir():
        return
    logs = [p for run in home.glob('emu-*') for p in run.rglob('flycast.log') if p.is_file()]
    for i, path in enumerate(logs):
        dest = out/('host.log' if i == 0 else f'host{i}.log')
        shutil.copyfile(path, dest)
    if (home/'ta.jsonl').exists():
        shutil.copyfile(home/'ta.jsonl', out/'ta.jsonl')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('name')
    parser.add_argument('profile', choices=PROFILES)
    parser.add_argument('--probe', action='store_true')
    args = parser.parse_args()
    dc.require(args.name.isascii() and args.name.isalnum(), 'invalid output')
    dc.private_display()
    home = Path.home()
    host = Path(os.environ['EMUCAP_MCP_BIN']).parent/'flycast'
    base = Path(os.environ['HELWORKS_DC_BASE'])
    tuning = base.parent/'tuning-20261216'
    dc.require(home.parent == Path(os.environ['HELWORKS_SWEET_TEMP'])
               and host.resolve() == home/'dc/flycast' and host.stat().st_nlink == 1
               and dc.digest(host) == dc.HOST and dc.digest(tuning/'flycast') == TUNED
               and home.is_mount(), 'private host not verified')
    shutil.copyfile(tuning/'flycast', host)
    elf, expected = base/'replay.elf', REPLAY
    if args.probe:
        manifest = tuning/'ram-guest/manifest.json'
        dc.require(dc.digest(manifest)==MANIFEST,'unrecognized probe manifest')
        spec = json.loads(manifest.read_bytes())
        elf, expected = manifest.parent/'helengine_dc.runtime.elf', PROBE
    out = tuning/'measurements'/args.name
    sh4, pvr, ram = PROFILES[args.profile]
    os.environ.update(HELWORKS_DC_SH4=str(sh4), HELWORKS_DC_PVR=str(pvr),
                      HELWORKS_DC_RAM=str(ram), HELWORKS_DC_TRACE=str(home/'ta.jsonl'))
    dc.require(not out.exists(), 'output exists')
    start = monotonic()
    readings = []
    try:
        with dc.cold(elf, expected, out, preview=True, host_sha=TUNED) as guest:
            view = Presentation(guest.pid)
            try:
                for frame,button in (CODE_ROUTE if args.probe else REPLAY_ROUTE):
                    if button is not None:
                        guest.input([button] if button else [])
                    guest.step(frame-guest.frame)
                    guest.status()
                    rgb = view.rgb()
                    pixels = image(*rgb)
                    dc.require(view.rgb()==rgb,'unstable pixels')
                    readings.append(dict(frame=frame, pixels=pixels, ram0=guest.read(0,32).hex()))
                    if args.probe and frame == 450:
                        raw = guest.read(spec['ramOffset'],64)
                        readings[-1]['probe'] = dict(zip(spec['fieldsLE32'],struct.unpack('<16I',raw),strict=True))
                        print(readings[-1]['probe'],flush=True)
                    print(args.name,frame,round(monotonic()-start,2),pixels['rgb'][:12],flush=True)
            finally:
                view.close()
    finally:
        save_logs(home,out)
    result = dict(profile=args.profile,sh4=sh4,pvr=pvr,ram=ram,host=TUNED,elf=expected,
                  readings=readings,launch=guest.generation,pid=guest.pid,
                  elapsedSeconds=round(monotonic()-start,3),ranking_eligible=False)
    with (out/'trial.json').open('xb') as f:
        f.write(dc.encode(result)+b'\n')


if __name__ == '__main__':
    main()
