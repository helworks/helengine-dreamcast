"""Dreamcast Demo Disc, isolated Linux EmuCap stdio sessions and frozen observations."""
from contextlib import contextmanager
import hashlib
import json
import os
from pathlib import Path
import queue
import socket
import subprocess
import threading
import time

MCP = '71a52083f6186a5a9d7d8b3c48563105e4ddd104e35c6066058762ce30f162ac'
HOST = 'f251976ce1f46fa320a060130f97c443a6de15533337df05adf4f8b2c42cfbe5'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def encode(obj):
    return json.dumps(obj,separators=(',',':'),sort_keys=True,allow_nan=False).encode()


def sha(data):
    return hashlib.sha256(data).hexdigest()


def digest(path):
    with Path(path).open('rb') as stream:
        return hashlib.file_digest(stream,'sha256').hexdigest()


def private_display():
    display = os.environ['DISPLAY']
    pid = int(os.environ['HELWORKS_XVFB_PID'])
    cmd = Path(f'/proc/{pid}/cmdline').read_bytes().split(b'\0')
    require(display.startswith(':') and display[1:].isdigit() and display.encode() in cmd
            and any(p.endswith(b'/Xvfb') or p==b'Xvfb' for p in cmd)
            and b'-nolisten' in cmd and b'tcp' in cmd
            and not os.getenv('WAYLAND_DISPLAY') and not os.getenv('PULSE_SERVER')
            and os.getenv('SDL_AUDIODRIVER')=='dummy','expected a private muted Xvfb display')
    return display


class Client:
    """Issue one request at a time, retaining original receipts. RAM is stored separately."""
    def __init__(self, proc, stream, checkpoint=False):
        self.checkpoint = checkpoint
        self.proc, self.log, self.count = proc,stream,0
        self.inbox = queue.Queue()
        threading.Thread(target=self._reader,daemon=True).start()
        self.rpc('initialize',dict(protocolVersion='2025-06-18',capabilities={},
                                    clientInfo=dict(name='helworks-dc-code',version='1')))
        self.send(dict(jsonrpc='2.0',method='notifications/initialized',params={}))

    def _reader(self):
        try:
            for line in self.proc.stdout:
                self.inbox.put(json.loads(line))
        finally:
            self.inbox.put(None)

    def send(self, item):
        self.proc.stdin.write(encode(item)+b'\n')
        self.proc.stdin.flush()

    def rpc(self, method, params):
        self.count += 1
        self.send(dict(jsonrpc='2.0',id=self.count,method=method,params=params))
        while True:
            reply = self.inbox.get(timeout=150)
            require(reply is not None,'MCP disconnected')
            if 'id' in reply:
                break
        require(reply.get('id')==self.count and reply.get('jsonrpc')=='2.0','MCP response mismatch')
        require('result' in reply,str(reply.get('error'))[:500])
        return reply['result']

    def call(self, name, args=None):
        require(name in ('bootstrap','launch_plan','launch','status','get_state','debug','step',
                         'read_memory_batch','stop','set_breakpoint','clear_breakpoint',
                         'resume','poll_events') or
                (self.checkpoint and name in ('save_state','load_state','write_memory')),'unapproved method')
        args = args or {}
        start = time.monotonic_ns()
        result = self.rpc('tools/call',dict(name=name,arguments=args))
        end = time.monotonic_ns()
        require(not result.get('isError'),f'{name}: {str(result.get("content"))[:550]}')
        data = result.get('structuredContent')
        if data is None:
            data = json.loads(result['content'][0]['text'])
        stored = data
        if name == 'launch' and data.get('launch_id'):
            self.launch_id = data['launch_id']
        if name == 'read_memory_batch':
            stored = dict(data,reads=[{**{k:v for k,v in part.items() if k!='hex'},
                                       'sha256':sha(bytes.fromhex(part['hex']))} for part in data['reads']])
        self.log.write(encode(dict(index=self.count,method=name,params=args,startNs=start,endNs=end,
                                   response=stored))+b'\n')
        return data


class Guest:
    def __init__(self, call, elf, expected, flycast, preview):
        self.call, self.frame = call, 0
        require(elf.is_absolute() and elf.suffix=='.elf' and digest(elf)==expected, 'wrong ELF')
        args = dict(system='dc',content_path=str(elf))
        if not preview:
            call('bootstrap')
            plan = call('launch_plan',args)
            args = plan['preferred_launcher']['args']
        require(args['system']=='dc' and args['content_path']==str(elf),'wrong launch plan')
        launch = call('launch',dict(args,start_frozen=True,sound=False,name='dc_session'))
        status = call('status')
        runtime = status['runtime_instance']
        self.pid = runtime['emulator_pid']
        self.generation = runtime['launch_id']
        argv = Path(f'/proc/{self.pid}/cmdline').read_bytes().split(b'\0')
        require(os.fsencode(flycast) in argv and self.generation==launch['launch_id'],'wrong process')
        require(status['frame']==0 and status['state']=='frozen' and runtime['start_frozen']
                and status['launch_start']==dict(controlled=True,boundary='pre_first_instruction'),'wrong boot')
        self.cpu = (status.get('cpu_targets') or [dict(id='main')])[0]['id']
        desc = call('debug',dict(operation='describe'))
        self.revision = desc['capability_revision']
        if preview:
            call('debug',dict(operation='execution_speed',known_capability_revision=self.revision,
                              arguments=dict(mode='unlimited')))
            require(self.status()['execution_speed']['mode']=='unlimited','host speed limited')

    def status(self):
        s = self.call('status')
        require(s['runtime_instance']['launch_id']==self.generation and s['state']=='frozen'
                and s['frame']==self.frame,'wrong boundary')
        return s

    def step(self,n):
        require(type(n) is int and n>0,'step count')
        result = self.call('step',dict(unit='frames',count=n))
        self.frame += n
        require(result['frame']==self.frame,'step mismatch')
        return result

    def input(self,buttons):
        return self.call('debug',dict(operation='set_input',known_capability_revision=self.revision,
                                      arguments=dict(buttons=buttons)))

    def registers(self):
        return self.call('get_state',dict(cpu=self.cpu))

    def read(self,address,length):
        ranges = [dict(memory_type='ram',address=offset,length=min(65536,address+length-offset))
                  for offset in range(address,address+length,65536)]
        data = bytearray()
        for item in ranges:
            group = [item]
            response = self.call('read_memory_batch',dict(ranges=group))
            require(response['state']=='frozen' and response['consistency']=='frozen_boundary'
                    and response['boundary']['runtime_generation']==self.generation
                    and response['boundary']['clocks']==[dict(domain='flycast.vblank',value=self.frame)],
                    'guest boundary changed')
            for part,area in zip(response['reads'],group,strict=True):
                require(all(part[k]==v for k,v in area.items()),'wrong RAM range')
                data.extend(bytes.fromhex(part['hex']))
        require(len(data)==length,'short RAM read')
        return bytes(data)


@contextmanager
def cold(elf,expected,output,*,preview=False,checkpoint=False,host_sha=HOST):
    private_display()
    binary = Path(os.environ['EMUCAP_MCP_BIN'])
    host = binary.parent/'flycast'
    require(digest(binary)==MCP and digest(host)==host_sha,'wrong binaries')
    home = Path(os.environ['HOME'])
    require(Path(os.environ['HELWORKS_SWEET_TEMP']) in home.parents,'expected isolated home')
    output.mkdir(parents=True)
    config = home/'input.cfg'
    config.write_text('[config]\n[input]\ndevice1 = 4\n')
    with socket.socket() as sock:
        sock.bind(('127.0.0.1',0))
        port = sock.getsockname()[1]
    env = dict(os.environ,EMUCAP_PORT=str(port),EMUCAP_EMU_HOME=str(home/f'emu-{port}'),
               HELWORKS_DC_BIN=str(binary.parent),EMUCAP_FLYCAST_CONFIG=str(config))
    with (output/'mcp.log').open('xb') as log, (output/'journal.jsonl').open('xb') as journal:
        proc = subprocess.Popen([binary],cwd=output,env=env,stdin=subprocess.PIPE,
                                stdout=subprocess.PIPE,stderr=log)
        try:
            client = Client(proc,journal,checkpoint)
            try:
                guest = Guest(client.call,elf,expected,host,preview)
                yield guest
            finally:
                if hasattr(client,'launch_id'):
                    result = client.call('stop',dict(launch_id=client.launch_id))
                    require(result['stopped'] is True,'stop failed')
        except Exception:
            for f in (home/f'emu-{port}').rglob('*.log'):
                print(f.name,f.read_text(errors='replace')[-900:],file=__import__('sys').stderr)
            raise
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=12)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
                raise
            finally:
                proc.stdout.close()
    require(digest(elf)==expected,'ELF changed')
