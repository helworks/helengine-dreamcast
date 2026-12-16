"""A private, guarded checkpoint preview of the Dreamcast Demo Disc Code route."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import re
import secrets
import sys
from time import perf_counter

from dcsession import cold, digest, require, sha
from presentation import Presentation, image

BASE = Path(os.environ['HELWORKS_DC_BASE']).parent/'code-iteration-20261216'
NAME = 'helengine_dc.runtime.elf'
# SHA-256 after zeroing only PresentCode and CodeGain in reviewed rapid ELFs.
LAYOUTS = {
    1248:'38f7b7016f598df1977bec8a76dfed14366668eb3ac4dbd23e4826155b69ec6d',
    1252:'76001d929ea96ee303e35726fa6dbd0f6b1b438b28e18de2b12f5dd7116d67e3',
}
BEFORE = ((335,[]),(15,['a']),(15,[]))
AFTER = ((15,['a']),(70,[]))


def layout(data):
    if len(data)==2929836:
        for size,pin in LAYOUTS.items():
            masked = bytearray(data)
            masked[0xce410:0xce410+size] = bytes(size)
            masked[0x217208:0x21720c] = bytes(4)
            if sha(masked)==pin:
                return size
    return None


def changes(source,target,size):
    require(size in LAYOUTS and len(source)==len(target),'wrong layout')
    cursor = total = 0
    edits = []
    for pos,ram,length in ((0xce410,0xde310,size),(0x217208,0x227a88,4)):
        if source[cursor:pos]!=target[cursor:pos]:
            return None
        for i in range(0,length,2):
            a,b = source[pos+i:pos+i+2],target[pos+i:pos+i+2]
            if a!=b:
                total += 2
                if total>256:
                    return None
                if edits and edits[-1][0]+len(edits[-1][1])==ram+i:
                    addr,x,y = edits.pop()
                    edits.append((addr,x+a,y+b))
                else:
                    edits.append((ram+i,a,b))
        cursor = pos+length
    return edits if source[cursor:]==target[cursor:] else None


def play(g,segments):
    for n,buttons in segments:
        g.input(buttons)
        g.step(n)


def observe(g,view):
    g.status()
    regs = g.registers()['state']
    # Hints only. Fall back to locating the new HUD if the allocator moved it.
    patterns = [rb'REV 1  GAIN ([0-9]+)\x00',rb'RESULT ([0-9]+)\x00']
    matches = [re.match(pattern,g.read(addr,32)) for pattern,addr in zip(patterns,(3851632,4021264))]
    if not all(matches):
        # Restrict fallback to the heap region, excluding strings kept on the stack.
        ram = g.read(0x300000,0x300000)
        matches = []
        for pattern in patterns:
            row, = re.finditer(pattern,ram)
            matches.append(row)
    pixels = image(*view.rgb())
    require(regs==g.registers()['state'] and len(regs)==28,'unstable SH-4')
    g.status()
    gain,value = (int(m.group(1)) for m in matches)
    return dict(gain=gain,result=value,rgb=pixels['rgb'],registers=regs)


class Preview:
    def __init__(self,stack):
        self.stack = stack
        self.sessions = {}

    def start(self,folder,expected,size):
        g = self.stack.enter_context(cold(folder/NAME,expected,folder/'resident',preview=True,checkpoint=True))
        view = Presentation(g.pid)
        self.stack.callback(view.close)
        # Keep both private guest drawables visible in Xvfb for independent observations.
        play(g,BEFORE)
        view.place(0 if size==1248 else 640)
        slot = Path.home()/(secrets.token_hex(12)+'.st')
        saved = g.call('save_state',dict(path=str(slot)))
        require(saved['status']=='completed' and g.status()['frame']==365,'save failed')
        self.sessions[size] = (folder/NAME,expected,g,slot,digest(slot),g.registers()['state'],view)

    def rerun(self,folder,expected,fresh=False):
        t0 = perf_counter()
        candidate = folder/NAME
        target = candidate.read_bytes()
        require(sha(target)==expected,'wrong build')
        size = None if fresh else layout(target)
        new = size is not None and size not in self.sessions
        edits = None
        if size is not None:
            if new:
                self.start(folder,expected,size)
            reference,refsha,g,slot,anchor,regs,view = self.sessions[size]
            source = reference.read_bytes()
            require(sha(source)==refsha,'reference changed')
            edits = changes(source,target,size)
        if edits is None:
            with cold(candidate,expected,folder/'cold',preview=True) as g:
                play(g, BEFORE+AFTER)
                view = Presentation(g.pid)
                try:
                    state = observe(g,view)
                finally:
                    view.close()
            return dict(mode='cold',elf=expected,routeFrame=450,state=state,session=g.generation)
        require(digest(slot)==anchor,'checkpoint changed')
        loaded = g.call('load_state',dict(path=str(slot)))
        require(loaded['status']=='completed','load failed')
        g.frame = loaded['frame']
        mark = g.frame
        g.status()
        require(regs==g.registers()['state'],'register mismatch after load')
        for addr,original,_ in edits:
            require(g.read(addr,len(original))==original,'wrong resident code')
        for addr,_,data in edits:
            reply = g.call('write_memory',dict(memory_type='ram',address=addr,hex=data.hex()))
            require(reply['written']==len(data) and g.read(addr,len(data))==data,'edit failed')
        restored = perf_counter()
        play(g,AFTER)
        played = perf_counter()
        state = observe(g,view)
        require(g.frame==mark+85 and digest(candidate)==expected,'wrong endpoint')
        return dict(mode='checkpoint',elf=expected,state=state,routeFrame=450,session=g.generation,
                    reference=refsha,checkpoint=anchor,created=new,start=mark,end=g.frame,
                    patchBytes=sum(len(v) for _,_,v in edits),restore_s=restored-t0,
                    play_s=played-restored,observe_s=perf_counter()-played)


def serve(worker):
    print('ready',flush=True)
    for line in sys.stdin:
        run,index,expected,fresh = json.loads(line)
        require(re.fullmatch('[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}',run)
                and type(index) is int and index>=0 and type(fresh) is bool,'bad request')
        folder = BASE/run/f'{index:02d}'
        require(folder.resolve(strict=True)==folder,'unexpected path')
        result = worker.rerun(folder,expected,fresh)
        print(json.dumps(result),flush=True)


if __name__=='__main__':
    with ExitStack() as stack:
        serve(Preview(stack))
