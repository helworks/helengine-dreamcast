"""Offline integration tests with tiny synthetic frames and a stub ELF symbol table."""
from contextlib import ExitStack
import json
import os
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from io import BytesIO

from PIL import Image

import audit
import dc_proof
from dc_proof import package, POLICY
from events import encode, LABELS, Log, PHASES, sha256
from media import digest


def fixture(root, label, start):
    folder = root/label
    (folder/'frames').mkdir(parents=True)
    log = Log(root, start, label)
    records = []

    def call(method, params=None, **reply):
        i = len(records)+2
        records.append(dict(method=method,index=i,startNs=i,endNs=i,params=params or {},response=reply))

    def read(frame, address, raw):
        area = dict(memory_type='ram',address=address,length=len(raw))
        call('read_memory_batch',dict(ranges=[area]),state='frozen',
             boundary=dict(runtime_generation=label,clocks=[dict(domain='flycast.vblank',value=frame)]),
             reads=[dict(area,sha256=sha256(raw).hexdigest())])

    variant = '00' if label.startswith('A') else '01'
    elf = root/variant/'helengine_dc.runtime.elf'
    path = elf.as_posix()
    if path[1:3] == ':/':
        path = '/mnt/'+path[0].lower()+path[2:]
    params = dict(system='dc',content_path=path)
    call('bootstrap')
    call('launch_plan',params)
    call('launch',dict(params,start_frozen=True,sound=False),launch_id=label,connected=True,
         adapter='flycast',launch_start=dict(boundary='pre_first_instruction',controlled=True))
    call('status',runtime_instance=dict(launch_id=label),frame=0,state='frozen')
    call('debug',dict(operation='describe'))
    for frame, buttons in enumerate(start['inputs'],1):
        call('debug',dict(operation='set_input',arguments=dict(buttons=buttons)),applied=True,applied_buttons=buttons)
        if frame in (2,4):
            phase = PHASES[(frame-2)//2]
            pc, code = symbols(None, audit.witness.MENU if frame == 2 else audit.witness.SCENE)
            call('set_breakpoint',dict(kind='exec',start=hex(pc),end=hex(pc),pause_on_hit=True),set=True,id=frame)
            call('step',dict(unit='frames',count=1),state='frozen',status='interrupted',reason='breakpoint',frame=frame-1)
            obj = audit.witness.RAM+100
            call('poll_events',dropped=0,events=[dict(pc=pc,registers=dict(pc=pc,r4=obj),breakpoint_id=frame)])
            call('get_state',dict(cpu='main'),state={'cpu.pc':pc,'cpu.r4':obj})
            read(frame-1,pc-audit.witness.RAM,code)
            log.pc(phase,frame-1,pc,pc,pc+len(code))
            log.code(phase,frame-1,sha256(code).hexdigest(),sha256(code).hexdigest(),len(code))
            call('clear_breakpoint',dict(id=frame),cleared=1)
        call('step',dict(unit='frames',count=1),status='completed',frame=frame,state='frozen')
        file = folder/'frames'/f'{frame:04}.png'
        Image.new('RGB',(240,180),(frame*30,0,int(variant)*frame*10)).save(file)
        log.step(frame,buttons,digest(file))
        phase = 'menu' if frame <= 2 else 'scene'
        raw = struct.pack('<d',frame) if phase=='menu' else struct.pack('<I',frame)
        value = frame*1000000 if phase=='menu' else frame
        address = 500 if phase=='menu' else 600
        field,delta = (8,432) if phase=='menu' else (68,4)
        read(frame,100+field,(audit.witness.RAM+address-delta).to_bytes(4,'little'))
        if phase=='scene':
            read(frame,140,(6).to_bytes(4,'little'))
        read(frame,address,raw)
        log.counter(phase,frame,value,address,raw)
    value = 13 if variant=='00' else 21
    read(frame,16,variant.encode())
    gain = 3 if variant=='00' else 5
    read(frame,200,f'REV 1  GAIN {gain}\0'.encode())
    raw = f'RESULT {value}\0'.encode()
    read(frame,50,raw)
    log.finish(frame,value,value,50,raw)
    for _ in range(6 if label=='A1' else 2):
        call('status',runtime_instance=dict(launch_id=label),frame=frame,state='frozen')
        read(frame,50,raw)
    call('stop',dict(launch_id=label),launch_id=label,stopped=True)
    (folder/'journal.jsonl').write_bytes(b''.join(map(encode,records)))
    return log


def symbols(path, symbol):
    if symbol == audit.witness.PRESENT:
        return audit.witness.RAM+16, path.parent.name.encode()
    return audit.witness.RAM+(4 if symbol==audit.witness.MENU else 8), b'abcd'


def exchanges(root, start, logs):
    code = audit.code_server
    recording = code.recording(start,logs['A1'].data)
    (root/'recording.json').write_bytes(recording)
    rid = sha256(recording).hexdigest()
    reqs = list(code.requests(audit.wsl(root),audit.wsl(root),rid,4))
    output = BytesIO()
    service = code.Service(root,start,root,BytesIO(b''.join(map(encode,reqs[:2]))),output)
    service.receive()
    for req in reqs[2:]:
        i = req['id']
        if i in (5,7,9,11):
            kind = code.REASONS[(i-5)//2]
            response = service.reply(req,dict(isError=True,content=[dict(type='text',text=kind)]))
            logs['A1'].reject(kind,4,req,response)
        else:
            label = 'A1' if i<=12 else LABELS[(i-11)//2]
            log = logs[label]
            value = dict(recording_id=rid,generation=label,frame=4,state='frozen',label=label,
                         image=log.frames[-1]['pngSha256'],result=log.data['result']['value'],
                         content=digest(service.paths[label[0]]),qualification=False)
            if i in (13,15,17):
                value['firstImage'] = 1 if label.startswith('B') else None
            response = service.reply(req,code.success(value))
            if 'firstImage' in value:
                log.rerun(4,req,response)
    (root/'code.jsonl').write_bytes(b''.join(encode(dict(request=req,response=json.loads(line)))
                                            for req,line in zip(reqs,output.getvalue().splitlines(),strict=True)))


class TestProof(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.parent,Path('C:/sweet-temp'))
        self.assertEqual(lease.resolve(strict=True),lease)
        self.root = root = Path(stack.enter_context(TemporaryDirectory(dir=lease)))
        stack.enter_context(patch.object(audit,'PAIR',root))
        stack.enter_context(patch.object(audit,'BUILDS',root))
        stack.enter_context(patch.object(audit.witness,'function',symbols))
        (root/'pair.json').write_bytes(b'{}')
        for name in ('00','01'):
            (root/name).mkdir()
            for file in ('helengine_dc.elf','helengine_dc.runtime.elf'):
                (root/name/file).write_bytes(name.encode())
        start = dict(runId='test',recordedUtc='2026-12-16T00:00:00Z',fps=60,inputs=[[],['a'],[],['a']],
                     emulatorSha256=audit.dcsession.HOST, serverSha256=audit.dcsession.MCP,
                     contentSha256=digest(root/'00/helengine_dc.runtime.elf'),
                     contentBSha256=digest(root/'01/helengine_dc.runtime.elf'))
        (root/'manifest.json').write_bytes(encode(start))
        self.policy = json.loads(POLICY.read_bytes())
        self.policy.update(contentSha256=start['contentSha256'],contentBSha256=start['contentBSha256'],
                           pairSha256=digest(root/'pair.json'),routeSha256=sha256(encode(start['inputs'])).hexdigest())
        (root/'policy.json').write_bytes(encode(self.policy))
        stack.enter_context(patch.object(dc_proof,'POLICY',root/'policy.json'))
        logs = {label:fixture(root,label,start) for label in LABELS}
        exchanges(root,start,logs)

    def test_projection_and_review(self):
        public = self.root/'public'
        result = package(self.root, public, False)
        self.assertEqual(result['checks'],43)
        self.assertEqual(package(self.root, public, True),result)
        for path in public.glob('*.json'):
            self.assertNotIn(b'sweet-temp',path.read_bytes())
            self.assertNotIn(b'beforeRaw',path.read_bytes())
        (public/'receipt.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'unexpected document'):
            package(self.root, public, True)

    def test_bad_input_or_memory(self):
        path = self.root/'B2/journal.jsonl'
        original = path.read_bytes()
        for key in ('applied_buttons','sha256','launch_id','cpu.pc'):
            entries = [json.loads(line) for line in original.splitlines()]
            for row in entries:
                target = row['response']
                if key == 'sha256' and 'reads' in target:
                    target = target['reads'][0]
                if key == 'cpu.pc' and row['method']=='get_state':
                    target = target['state']
                if key in target:
                    target[key] = 'changed'
                    break
            path.write_bytes(b''.join(map(encode,entries)))
            with self.subTest(key=key), self.assertRaises(ValueError):
                audit.audit(self.root,self.policy)

    def test_changed_log(self):
        path = self.root/'A1/events.jsonl'
        path.write_bytes(path.read_bytes().replace(b'"ok": true',b'"ok": false',1))
        with self.assertRaisesRegex(ValueError,'events or observations'):
            audit.audit(self.root,self.policy)

    def test_changed_rpc(self):
        path = self.root/'code.jsonl'
        original = path.read_bytes()
        for index, key in ((4,'content'),(5,'structuredContent'),(12,'structuredContent')):
            records = [json.loads(row) for row in original.splitlines()]
            records[index]['response']['result'][key] = None
            path.write_bytes(b''.join(map(encode,records)))
            with self.subTest(index=index), self.assertRaises(ValueError):
                audit.audit(self.root,self.policy)

    def test_missing_png(self):
        path = self.root/'A2/frames/0001.png'
        path.rename(path.with_suffix('.other'))
        with self.assertRaisesRegex(ValueError,'PNG sequence'):
            audit.audit(self.root,self.policy)

    def test_changed_recording(self):
        (self.root/'recording.json').write_bytes(b'{}')
        with self.assertRaisesRegex(ValueError,'recording mismatch'):
            audit.audit(self.root,self.policy)


if __name__ == '__main__':
    unittest.main()
