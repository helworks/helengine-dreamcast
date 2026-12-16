"""Reconcile the live proof log with the retained MCP journal and ELF pair."""
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import sys

from events import LABELS, PHASES, REJECTIONS, Log, encode, require
from media import digest

HERE = Path(__file__).resolve().parent
PAIR = HERE.parents[3]/'builds/helengine-dc/code-pair-20261216'
BUILDS = PAIR.parent/'code-iteration-20261216/qualification'
sys.path.insert(0, str(HERE.parent/'runtime'))
import dcsession
import witness
import code_server


def rows(path):
    return [json.loads(line) for line in path.read_bytes().splitlines()]


def replay(folder, start):
    label = folder.name
    recorded = rows(folder/'events.jsonl')
    log = Log(None, start, label)
    for row in recorded[1:]:
        raw = row['raw']
        op = raw['operation'].split('.')[-1]
        if op == 'input':
            continue  # emitted together with result
        method = log.reject if op in REJECTIONS else {
            'step': log.step, 'pc': log.pc, 'code': log.code, 'before': log.counter,
            'counter': log.counter, 'result': log.finish, 'replay':log.rerun}[op]
        args = list(raw['args'])
        if op in ('before','counter','result'):
            args[-1] = bytes.fromhex(args[-1])
        method(*args)
    require(encode(log.rows) == encode(recorded) and
            encode(log.data) == encode(json.loads((folder/'observations.json').read_bytes())),
            f'{label} events or observations changed')
    tail = ['reject.'+k for k in REJECTIONS] if label == 'A1' else [label+'.replay']
    require([row['event']['checkId'] for row in recorded[-len(tail)-1:]] == [label+'.result',*tail],
            'missing final result or Code acknowledgements')
    return log


def wsl(file):
    path = file.resolve().as_posix()
    if path[1:3] == ':/':
        path = '/mnt/'+path[0].lower()+path[2:]
    return PurePosixPath(path)


def verify_code(root, start, logs, generations):
    recording = code_server.recording(start, logs['A1'].data)
    require(recording == (root/'recording.json').read_bytes(), 'recording mismatch')
    rid = sha256(recording).hexdigest()
    target = len(start['inputs'])
    requests = code_server.requests(wsl(root), wsl(BUILDS), rid, target)
    for req, pair in zip(requests, rows(root/'code.jsonl'), strict=True):
        i = req['id']
        if i == 1:
            result = dict(protocolVersion=code_server.PROTOCOL, capabilities=dict(tools={}),
                          serverInfo=dict(name='helworks-dc-code',version='1'))
        elif i == 2:
            result = dict(tools=code_server.TOOLS)
        elif i in (5,7,9,11):
            kind = code_server.REASONS[(i-5)//2]
            result = dict(isError=True,content=[dict(type='text',text=kind)])
            require(logs['A1'].rows[-4+(i-5)//2]['raw']['args'][-2:] == [req,pair['response']],
                    'wrong logged rejection')
        else:
            label = 'A1' if i <= 12 else LABELS[(i-11)//2]
            log = logs[label]
            value = dict(recording_id=rid,generation=generations[label],frame=target,state='frozen',
                         label=label,image=log.frames[-1]['pngSha256'],result=log.data['result']['value'],
                         content=start['contentSha256' if label[0]=='A' else 'contentBSha256'],qualification=False)
            if i in (13,15,17):
                value['firstImage'] = next((a['frame'] for a,b in zip(logs['A1'].frames,log.frames,strict=True)
                                            if a!=b),None)
                require(log.rows[-1]['raw']['args'][-2:] == [req,pair['response']], 'wrong logged replay')
            result = code_server.success(value)
        expected = dict(request=req,response=dict(jsonrpc='2.0',id=i,result=result))
        require(encode(pair) == encode(expected), f'Code RPC mismatch at {i}')


def journal(entries, route, elf):
    require([r['method'] for r in entries[:5]] == ['bootstrap','launch_plan','launch','status','debug']
            and entries[-1]['method'] == 'stop', 'expected one planned cold boot')
    launch = entries[2]['response']
    gen = launch['launch_id']
    require(gen and launch['adapter'] == 'flycast' and launch['connected'] is True and
            launch['launch_start'] == dict(boundary='pre_first_instruction', controlled=True), 'launch boundary')
    path = str(wsl(elf))
    for entry in entries[1:3]:
        require(entry['params']['system'] == 'dc' and entry['params']['content_path'] == path, 'wrong ELF')
    require(entries[2]['params']['start_frozen'] is True and entries[2]['params']['sound'] is False,
            'expected silent frozen launch')
    reads, hits = set(), []
    buttons = armed = event = None
    interrupted = False
    frame = end = 0
    for i, row in enumerate(entries, 2):
        method, p, r = row['method'], row['params'], row['response']
        require(row['index'] == i and end <= row['startNs'] <= row['endNs'], 'MCP order')
        end = row['endNs']
        require(r.get('ok', True) and 'error' not in r, 'MCP rejected request')
        if i <= 4:
            continue
        if method == 'status':
            require(r['runtime_instance']['launch_id'] == gen and r['state'] == 'frozen'
                    and r['frame'] == frame, 'status mismatch')
        elif method == 'debug':
            if p['operation'] == 'describe':
                continue
            require(p['operation'] == 'set_input' and r['applied'] is True and
                    r['applied_buttons'] == p['arguments']['buttons'] == route[frame], 'input mismatch')
            buttons = r['applied_buttons']
        elif method == 'step':
            require(p == dict(unit='frames',count=1) and buttons == route[frame] and
                    r['state'] == 'frozen', 'step mismatch')
            if r['status'] == 'completed':
                frame += 1
            else:
                require(armed and not interrupted and r['status'] == 'interrupted'
                        and r['reason'] == 'breakpoint', 'wrong stop')
                interrupted = True
            require(r['frame'] == frame, 'skipped frame')
        elif method == 'set_breakpoint':
            require(not armed and p['kind'] == 'exec' and p['pause_on_hit'] and
                    p['start'] == p['end'] and r['set'], 'wrong breakpoint')
            armed = (r['id'], int(p['start'], 0))
        elif method == 'poll_events':
            require(not r['dropped'], 'lost events')
            if r['events']:
                event, = r['events']
                require(interrupted and armed == (event['breakpoint_id'], event['pc']), 'unbound breakpoint')
        elif method == 'get_state':
            if event:
                regs = r['state']
                require(p['cpu'] == 'main' and event['pc'] == event['registers']['pc'] == regs['cpu.pc']
                        and event['registers']['r4'] == regs['cpu.r4'], 'wrong registers')
                hits.append((frame, regs))
                interrupted = False
                event = None
        elif method == 'clear_breakpoint':
            require(not interrupted and not event and armed and p['id'] == armed[0]
                    and r['cleared'] == 1, 'breakpoint cleanup')
            armed = None
        elif method == 'read_memory_batch':
            boundary = r['boundary']
            require(r['state'] == 'frozen' and boundary['runtime_generation'] == gen and
                    dict(domain='flycast.vblank',value=frame) in boundary['clocks'], 'wrong memory boundary')
            for area, part in zip(p['ranges'], r['reads'], strict=True):
                require(area['memory_type'] == 'ram' and all(part[k] == v for k,v in area.items()), 'read range')
                reads.add((frame, area['address'], area['length'], part['sha256']))
        elif method == 'stop':
            require(i == len(entries)+1 and p['launch_id'] == r['launch_id'] == gen and r['stopped'],
                    'wrong stop')
        else:
            raise ValueError('unexpected MCP tool '+method)
    require(frame == len(route) and not armed and len(hits) == 2, 'incomplete launch')
    return gen, hits, reads


def confirm(reads, frame, address, data):
    require((frame, witness.offset(address,len(data)), len(data), sha256(data).hexdigest()) in reads,
            f'no matching RAM read at frame {frame}, {address:#x}')


def check_memory(log, hits, reads, functions):
    for phase, (frame, regs) in zip(PHASES, hits, strict=True):
        data = log.phases[phase]
        start, code = functions[phase]
        require(data['pc'] == dict(frame=frame, value=start, codeStart=start, codeEnd=start+len(code)) and
                start == regs['cpu.pc'] and data['code']['frame'] == frame and
                data['code']['bytesCompared'] == len(code) and data['code']['expectedSha256'] ==
                sha256(code).hexdigest(), 'wrong code witness')
        confirm(reads, frame, start, code)
        counter = data['counter']
        field, delta = (8,432) if phase == 'menu' else (68,4)
        pointer = witness.RAM + counter['address'] - delta
        for key in ('before','after'):
            confirm(reads, counter[key+'Frame'], regs['cpu.r4']+field, pointer.to_bytes(4, 'little'))
            if phase == 'scene':
                confirm(reads, counter[key+'Frame'], regs['cpu.r4']+40, (6).to_bytes(4,'little'))
            confirm(reads, counter[key+'Frame'], witness.RAM + counter['address'], bytes.fromhex(counter[key+'Raw']))
    result = log.data['result']
    gain = 3 if log.label[0] == 'A' else 5
    require(counter['afterFrame'] == result['frame'] and result['value'] == counter['after']*gain+1,
            'wrong arithmetic')
    confirm(reads, result['frame'], *functions['present'])
    gain_text = f'REV 1  GAIN {gain}\0'.encode()
    require(any(f == result['frame'] and n == len(gain_text) and h == sha256(gain_text).hexdigest()
                for f, _, n, h in reads), 'wrong gain text')
    confirm(reads, result['frame'], witness.RAM + result['address'], bytes.fromhex(result['raw']))


def audit(root, policy):
    start = json.loads((root/'manifest.json').read_bytes())
    require(re.fullmatch('[a-z0-9._-]{1,80}',start['runId']) and
            re.fullmatch(r'\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d+)?Z',start['recordedUtc']), 'run identity')
    require(start['fps'] in (30,60) and start['serverSha256'] == dcsession.MCP
            and start['emulatorSha256'] == dcsession.HOST, 'unexpected host or timing')
    require(start['contentSha256'] != start['contentBSha256'] and
            all(start[k] == policy[k] for k in ('contentSha256','contentBSha256')) and
            policy['pairSha256'] == digest(PAIR/'pair.json') and
            policy['routeSha256'] == sha256(encode(start['inputs'])).hexdigest(), 'wrong ELF pair or input route')
    route = start['inputs']
    require(any(route) and all(isinstance(keys,list) and set(keys) <= {'a','start','down','up','b'}
                               for keys in route), 'unexpected route')
    frames, events, values, generations, logs = [], [], {}, {}, {}
    evidence = {'manifest.json':digest(root/'manifest.json'), 'pairSha256':digest(PAIR/'pair.json')}
    for label in LABELS:
        folder = root/label
        version = label[0]
        output = BUILDS/('00' if version == 'A' else '01')
        elf = output/'helengine_dc.runtime.elf'
        full = output/'helengine_dc.elf'
        require(digest(elf) == start['contentSha256' if version=='A' else 'contentBSha256'], 'changed ELF')
        evidence[version+'FullSha256'] = digest(full)
        for name in ('journal.jsonl','observations.json'):
            evidence[f'{label}/{name}'] = digest(folder/name)
        log = replay(folder, start)
        entries = rows(folder/'journal.jsonl')
        gen, hits, reads = journal(entries, route, elf)
        result = log.data['result']
        raw = bytes.fromhex(result['raw'])
        count = 6 if label == 'A1' else 2
        for i in range(count):
            status, read = entries[-3-2*i], entries[-2-2*i]
            require(status['method'] == 'status' and read['method'] == 'read_memory_batch'
                    and status['response']['frame'] == result['frame']
                    and read['params']['ranges'] == [dict(memory_type='ram',address=result['address'],length=len(raw))]
                    and read['response']['reads'][0]['sha256'] == sha256(raw).hexdigest(),
                    'live Code endpoint drift')
        generations[label] = gen
        logs[label] = log
        functions = {key:witness.function(full,symbol) for key,symbol in
                     [('menu',witness.MENU), ('scene',witness.SCENE), ('present',witness.PRESENT)]}
        evidence[version+'PresentSha256'] = sha256(functions['present'][1]).hexdigest()
        check_memory(log, hits, reads, functions)
        values[label] = log.data['result']['value']
        events.extend(row['event'] for row in log.rows)
        for file, data in zip(sorted((folder/'frames').iterdir()),log.frames,strict=True):
            require(file.name == f"{data['frame']:04}.png" and not file.is_symlink(), 'wrong PNG sequence')
            frames.append((file, data['pngSha256']))
    require(len(set(generations.values()))==4 and values['A1']==values['A2']!=values['B1']==values['B2']
            and evidence['APresentSha256'] != evidence['BPresentSha256']
            and logs['A1'].frames == logs['A2'].frames != logs['B1'].frames == logs['B2'].frames,
            'rerun mismatch')
    verify_code(root, start, logs, generations)
    for name in ('recording.json','code.jsonl'):
        evidence[name] = digest(root/name)
    checks = [e['checkId'] for e in events if e['type']=='check']
    require(sorted(checks) == sorted(policy['requiredChecks']), 'incomplete or duplicate checks')
    return start, frames, sorted(events,key=lambda e:e['t']), values, evidence
