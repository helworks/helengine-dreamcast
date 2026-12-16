"""Collect the two Dreamcast Demo Disc variants in four independent boots."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import sys

from dcsession import cold, digest, require, HOST, MCP
from presentation import Presentation, image
from witness import Witness, function, MENU, SCENE, PRESENT
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'proof'))
from events import Log, LABELS, encode

ROOT = Path(os.environ['HELWORKS_DC_BASE']).parent
PAIR = ROOT/'code-iteration-20261216/qualification'
INPUTS = [['a'] if 336 <= n <= 350 or 366 <= n <= 380 else [] for n in range(1,451)]


def run(root,manifest,label,probe,live=None):
    inputs = manifest['inputs']
    version = label[0]
    gain = 3 if version=='A' else 5
    folder = PAIR/('00' if version=='A' else '01')
    elf = folder/'helengine_dc.runtime.elf'
    expected = manifest['contentSha256' if version=='A' else 'contentBSha256']
    code = {k:function(folder/'helengine_dc.elf',sym) for k,sym in [('menu',MENU),('scene',SCENE)]}
    out = root/label
    with cold(elf,expected,out,preview=probe) as g:
        log = Log(root,manifest,label)
        objects = {}
        def hit(phase,regs):
            objects[phase] = regs['cpu.r4']
            print(label,g.frame,phase,hex(objects[phase]),flush=True)
        witness = Witness(g,log,hit)
        view = Presentation(g.pid)
        frames = out/'frames'
        frames.mkdir()
        try:
            for frame,buttons in enumerate(inputs,1):
                if frame==301:
                    witness.arm('menu',*code['menu'])
                if frame==411:
                    witness.close()
                    witness.arm('scene',*code['scene'])
                if frame==1 or inputs[frame-2]!=buttons:
                    g.input(buttons)
                witness.step()
                rgb = view.rgb()
                pic = image(*rgb,frames/f'{frame:04d}.png')
                log.step(frame,buttons,pic['png'])
                if frame in (315,335):
                    elapsed = witness.u32(objects['menu']+8)+432
                    print(frame,'elapsed',witness.elapsed(elapsed),flush=True)
                if frame in (435,len(inputs)):
                    scene = objects['scene']
                    require(witness.u32(scene+40)==6,'wrong scenario')
                    tick = witness.counter('scene',witness.u32(scene+68)+4)
                    print(frame,'tick',tick,witness.hud(scene),flush=True)
                if frame%100==0:
                    print(label,frame,pic['rgb'][:9],flush=True)
            witness.close()
            require(view.rgb()==rgb and g.status()['frame']==len(inputs),'unstable endpoint')
            address,active = function(folder/'helengine_dc.elf',PRESENT)
            require(witness.read(address,len(active))==active,'wrong arithmetic in guest')
            address,raw = witness.result(scene)
            value = int(raw[7:-1])
            require(witness.hud(scene)==(f'REV 1  GAIN {gain}',f'RESULT {value}'),'wrong code HUD')
            log.finish(g.frame,value,tick*gain+1,address,raw)
            if live:
                live.finish(g,label,log)
        finally:
            view.close()


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('--probe',action='store_true')
    args = parser.parse_args()
    require(re.fullmatch('[a-z0-9-]+',args.run),'invalid name')
    root = ROOT/args.run
    root.mkdir()
    digests = [digest(PAIR/k/'helengine_dc.runtime.elf') for k in ('00','01')]
    require(digests[0]!=digests[1],'same executable')
    manifest = dict(runId=args.run,recordedUtc=datetime.now(timezone.utc).isoformat().replace('+00:00','Z'),
                    emulatorSha256=HOST,serverSha256=MCP,contentSha256=digests[0],
                    contentBSha256=digests[1],fps=60,inputs=INPUTS)
    (root/'manifest.json').write_bytes(encode(manifest))
    if args.probe:
        run(root,manifest,LABELS[0],True)
    else:
        from code_server import collect
        collect(root,manifest,PAIR)
