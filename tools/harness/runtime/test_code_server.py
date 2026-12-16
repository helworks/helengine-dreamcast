"""Exercise the actual stdio loop with an in-memory guest and private fixture files."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import code_server as code
from events import Log, encode


class Guest:
    def __init__(self,label,value):
        self.generation = 'generation-'+label
        self.value = value
        self.reads = 0

    def status(self):
        return dict(frame=2,state='frozen',runtime_instance=dict(launch_id=self.generation))

    def read(self,address,length):
        raw = f'RESULT {self.value}\0'.encode()
        code.require((address,length)==(16,len(raw)),'wrong result read')
        self.reads += 1
        return raw


def run(root,manifest,label,probe,live):
    log = Log(root,manifest,label)
    log.step(1,[], 'a'*64)
    log.step(2,['a'], label[0].lower()*64)
    value = 4 if label[0]=='A' else 6
    log.finish(2,value,value,16,f'RESULT {value}\0'.encode())
    guest = Guest(label,value)
    guest.reads = 0
    live.finish(guest,label,log)
    code.require(guest.reads==(6 if label=='A1' else 2),'missing live read')


class CodeTest(unittest.TestCase):
    def setUp(self):
        lease = Path(os.environ['HELWORKS_SWEET_TEMP'])
        self.assertEqual(lease.parent,Path('C:/sweet-temp'))
        self.assertEqual(lease.resolve(strict=True),lease)
        tmp = tempfile.TemporaryDirectory(dir=lease)
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        for v,p in code.media(self.root).items():
            p.parent.mkdir()
            p.write_bytes(v.encode())
        for label in code.LABELS:
            (self.root/label).mkdir()
        self.manifest = dict(inputs=[[],['a']],fps=60,runId='test',contentSha256=code.digest(b'A'),
                             contentBSha256=code.digest(b'B'))
        (self.root/'manifest.json').write_bytes(encode(self.manifest))

    def test_stdio(self):
        with subprocess.Popen([sys.executable,'-B',__file__,'--fixture',str(self.root)],
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as proc:
            try:
                code.drive(self.root,self.manifest,self.root,proc.stdout,proc.stdin)
            finally:
                proc.stdin.close()
            self.assertEqual(proc.wait(timeout=10),0)
        journal = [json.loads(line) for line in (self.root/'code.jsonl').read_bytes().splitlines()]
        rid = code.digest((self.root/'recording.json').read_bytes())
        self.assertEqual([r['request'] for r in journal],list(code.requests(self.root,self.root,rid,2)))
        self.assertEqual([journal[i-1]['response']['result']['structuredContent']['firstImage']
                          for i in (13,15,17)], [None,2,2])
        for label in code.LABELS:
            rows = [json.loads(line)['raw'] for line in (self.root/label/'events.jsonl').read_bytes().splitlines()]
            expected = ['reject.'+r for r in code.REASONS] if label=='A1' else ['replay']
            self.assertEqual([row['operation'] for row in rows[-len(expected):]],expected)

    def test_changed_media_record_and_drift(self):
        s = code.Service(self.root,self.manifest,self.root,None,None)
        s.rid = code.digest(b'{}')
        s.file.write_bytes(b'{}')
        s.generations.add('first')
        s.counts['A'] = 1
        elf = s.paths['A']
        args = dict(recording_id=s.rid,build_b=str(elf),target=2)
        for wrong in (True,1,0,2.0):
            with self.assertRaisesRegex(ValueError,'invalid_target'):
                s.authorize('code_rerun',dict(args,target=wrong))
        s.file.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'recording changed'):
            s.authorize('code_rerun',args)
        s.file.write_bytes(encode(dict(inputs=self.manifest['inputs'])))
        args['recording_id'] = s.rid = code.digest(s.file.read_bytes())
        elf.write_bytes(b'changed')
        with self.assertRaisesRegex(ValueError,'ELF changed'):
            s.authorize('code_rerun',args)
        s.guest = Guest('A1',5)
        s.log = Log(None,self.manifest,'A1')
        s.log.step(1,[], 'a'*64)
        s.log.step(2,['a'],'a'*64)
        s.log.finish(2,4,4,16,b'RESULT 4\0')
        with self.assertRaisesRegex(ValueError,'live guest drift'):
            s.status()


if __name__=='__main__':
    if sys.argv[1:2]==['--fixture']:
        root = Path(sys.argv[2])
        manifest = json.loads((root/'manifest.json').read_bytes())
        code.Service(root,manifest,root,sys.stdin.buffer,sys.stdout.buffer).serve(run)
    else:
        unittest.main()
