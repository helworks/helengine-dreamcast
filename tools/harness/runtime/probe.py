"""Local controlled Dreamcast route probe for the Demo Disc."""
import argparse
import os
from pathlib import Path
import re
from time import perf_counter
from dcsession import cold, digest, require
from presentation import Presentation, image

BASE = Path(os.environ['HELWORKS_DC_BASE']).parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('out')
parser.add_argument('--elf',type=Path,default=BASE/'runtime-20261216/replay.elf')
parser.add_argument('--normal',action='store_true')
parser.add_argument('--scan',action='store_true')
parser.add_argument('--route',nargs='+',default=['120','300','360'])
args = parser.parse_args()
require(args.out.isalnum(),'invalid name')
output = BASE/'probes'/args.out
start = perf_counter()
with cold(args.elf.resolve(),digest(args.elf),output,preview=not args.normal) as g:
    print('frozen',g.pid,g.cpu,round(perf_counter()-start,3),flush=True)
    view = Presentation(g.pid)
    try:
        for segment in args.route:
            frame,_,button=segment.partition(':')
            g.input([button] if button else [])
            g.step(int(frame)-g.frame)
            g.status()
            rgb = view.rgb()
            pixels = image(*rgb,output/f'{frame}.png')
            require(view.rgb()==rgb,'unstable pixels')
            print(g.frame,round(perf_counter()-start,3),pixels['rgb'][:9],flush=True)
        print(str(g.registers())[:300],flush=True)
        print('RAM',g.read(0,32).hex(),flush=True)
        if args.scan:
            ram=g.read(0,16*1024**2)
            for m in re.finditer(rb'(REV 1  GAIN|RESULT |CODE ITERATION)',ram):
                print(m.start(),ram[m.start():m.start()+38])
    finally:
        view.close()
