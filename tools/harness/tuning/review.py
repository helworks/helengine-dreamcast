"""Recheck saved Dreamcast hardware observations offline. No emulator calls."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import struct
import sys

from trial import (CODE_ROUTE, REPLAY_ROUTE, HERE, MANIFEST, PROBE, PROFILES, REPLAY,
                   TUNED, dc)
sys.path.insert(0,str(HERE/'trace'))
from validate import validate

require = dc.require
MATRIX = {k: (k.lower(), False, ['01','02']) for k in
          ['Stock','Cpu','Pvr','Ram','Combined','MaxCpu','MaxPvr','MaxBoth']}
MATRIX.update(Probe16=('stock',True,['A','B']), Probe256=('ram',True,['A','B']))


def telemetry(path, sh4, pvr, ram, probe):
    samples, banks = [], []
    for line in path.read_text(errors='replace').splitlines():
        if 'HELWORKS_DC_CLOCKS ' in line:
            samples.append(json.loads(line.split('HELWORKS_DC_CLOCKS ')[1]))
        if 'HELWORKS_DC_RAM ' in line:
            banks.append(json.loads(line.split('HELWORKS_DC_RAM ')[1]))
    expected = []
    if ram == 256:
        expected.append(dict(event='active',native_mib=16,banks=15,bank_mib=16,total_mib=256))
        if probe:
            expected.extend([dict(event='deselect',read_mask=0,write_mask=65534),
                             dict(event='deselect',read_mask=65534,write_mask=0)])
    require(banks == expected,'bank masks or activation')
    previous = dict(cpu=[0]*3,render=[0]*3)
    powers = dict(cpu=1,render=1)
    require(samples and samples[0]['phase']=='config','missing clock profile')
    for i,s in enumerate(samples):
        require((s['sh4'],s['pvr'])==(sh4,pvr),'wrong clocks')
        for field in powers:
            now = s[field]
            require(len(now)==3 and all(type(a) is int and a>=b for a,b in zip(now,previous[field])),
                    'counter regression')
        if not i:
            require(not any(s['cpu']+s['render']),'dirty counters')
        else:
            f = s['phase']
            require(f in powers and s[f][0]==powers[f],'missing clock sample')
            powers[f] *= 2
        require(s['cpu'][2]==s['cpu'][1]*100//sh4,'incorrect CPU debit')
        count,before,after = s['render']
        require(0<=after*pvr-before*100<=count*(pvr-1),'incorrect render delay')
        previous = s
    require(previous['cpu'][2]>0 and previous['render'][2]>0,'no activity')
    return dict(cpu=previous['cpu'],render=previous['render'],banks=banks)


def journal(path, t, route, elf, spec):
    rows = iter(json.loads(line) for line in path.read_bytes().splitlines())
    def take(method):
        row = next(rows)
        require(row['method']==method,'wrong order '+method)
        return row['params'],row['response']
    def status(frame):
        _,s = take('status')
        rt = s['runtime_instance']
        require(s['frame']==frame and s['state']=='frozen' and rt['launch_id']==t['launch']
                and rt['emulator_pid']==t['pid'] and rt['content']==elf and rt['start_frozen'],'wrong guest')
    def memory(frame,offset,data):
        args,r = take('read_memory_batch')
        area = dict(address=offset,length=len(data),memory_type='ram')
        b = r['boundary']
        require(r['state']=='frozen' and r['consistency']=='frozen_boundary'
                and b['clocks']==[dict(domain='flycast.vblank',value=frame)]
                and b['runtime_generation']==t['launch'] and args==dict(ranges=[area])
                and r['reads']==[dict(**area,index=0,sha256=dc.sha(data))],'RAM receipt')
    args,res = take('launch')
    require(args==dict(content_path=elf,name='dc_session',sound=False,start_frozen=True,system='dc')
            and res['launch_id']==t['launch'] and res['adapter']=='flycast','launch')
    status(0)
    require(take('debug')[0]['operation']=='describe','describe')
    args,res = take('debug')
    require(args['operation']=='execution_speed' and res['execution_speed']['mode']=='unlimited','speed')
    status(0)
    last = 0
    for (frame,button),obs in zip(route,t['readings'],strict=True):
        if button is not None:
            args,res = take('debug')
            buttons = [button] if button else []
            require(args['operation']=='set_input' and args['arguments']['buttons']==buttons
                    and res['applied'] and res['applied_buttons']==buttons,'input')
        args,res = take('step')
        require(args==dict(count=frame-last,unit='frames') and res['frame']==frame and
                res['status']=='completed' and obs['frame']==frame,'step')
        status(frame)
        memory(frame,0,bytes.fromhex(obs['ram0']))
        require(len(obs['ram0'])==64,'RAM length')
        p = obs['pixels']
        require((p['width'],p['height'])==(640,480) and len(bytes.fromhex(p['rgb']))==32,'image')
        if frame==450:
            fields = obs['probe']
            require(fields==spec['expected' if t['ram']==256 else 'unexpanded'],'probe response')
            memory(frame,spec['ramOffset'],struct.pack('<16I',*(fields[k] for k in spec['fieldsLE32'])))
        last = frame
    args,res = take('stop')
    require(args['launch_id']==res['launch_id']==t['launch'] and res['stopped']
            and next(rows,None) is None,'stop')


def trace(path,frames,pvr):
    info = validate(path,partial=True)
    require(info['vblanks']==frames and not info['pendingSecondHalf'] and not info['ignored']
            and info['blocks']>0 and info['render_done']>0,'incomplete guest trace')
    digest = hashlib.sha256()
    delays = Counter()
    with path.open('rb') as stream:
        for raw in stream:
            # Ignore async presenter events and sequence numbers after full validation.
            _,data = raw.split(b',',1)
            if data.startswith((b'"type":"process"',b'"type":"render"',b'"type":"framebuffer"',b'"type":"present"')):
                continue
            digest.update(data)
            if data.startswith(b'"type":"render_done"'):
                row = json.loads(raw)
                delays[row['cycles']] += 1
                require(0<=row['jitter']<=448,'unexpected jitter')
    require(sum(delays.values())==info['render_done'],'render event count')
    if frames==360:
        require(set(delays)=={1500000*100//pvr},'wrong PVR callback delay')
    return dict(blocks=info['blocks'],ta=info['taSha256'],guest=digest.hexdigest(),
                vblanks=info['vblanks'],closed=info['closed'],done=dict(delays))


def audit(root, name, profile, probe):
    folder = root/name
    tuning = root.parent
    manifest = tuning/'ram-guest/manifest.json'
    require(dc.digest(manifest)==MANIFEST and dc.digest(tuning/'flycast')==TUNED,'input hashes')
    spec = json.loads(manifest.read_bytes())
    elf = tuning/'ram-guest/helengine_dc.runtime.elf' if probe else tuning.parent/'runtime-20261216/replay.elf'
    t = json.loads((folder/'trial.json').read_bytes())
    require(t['host']==TUNED and t['elf']==dc.digest(elf)==(PROBE if probe else REPLAY)
            and t['ranking_eligible'] is False and t['profile']==profile,'trial identity')
    sh4,pvr,ram = PROFILES[profile]
    require((t['sh4'],t['pvr'],t['ram'])==(sh4,pvr,ram),'profile values')
    route = CODE_ROUTE if probe else REPLAY_ROUTE
    elf_path = elf.resolve().as_posix()
    if elf_path.startswith('C:/'):
        elf_path='/mnt/c/'+elf_path[3:]
    journal(folder/'journal.jsonl',t,route,elf_path,spec)
    result = dict(telemetry=telemetry(folder/'host.log',sh4,pvr,ram,probe),
                  trace=trace(folder/'ta.jsonl',route[-1][0],pvr),readings=t['readings'])
    files = {k:dc.digest(folder/k) for k in ('host.log','journal.jsonl','trial.json','ta.jsonl')}
    return t['launch'],result,files


def review(root, groups):
    seen = set()
    summary = {}
    for group in groups:
        profile,probe,labels = MATRIX[group]
        pair, receipts = [], {}
        for suffix in labels:
            name = group+suffix
            launch,result,files = audit(root,name,profile,probe)
            require(launch not in seen,'reused launch')
            seen.add(launch)
            receipts[name] = dict(launch=launch,sha256=files)
            pair.append(result)
        for field in pair[0]:
            require(pair[0][field]==pair[1][field],f'{group} mismatch: {field}')
        summary[group] = dict(**pair[0],receipts=receipts)
    return dict(ranking_eligible=False,pairs=summary)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root',type=Path)
    parser.add_argument('--groups',nargs='+',choices=MATRIX)
    parser.add_argument('--save',action='store_true',help='create review.json in the measurements directory')
    args=parser.parse_args()
    data=json.dumps(review(args.root,args.groups or MATRIX),sort_keys=True,indent=2)+'\n'
    if args.save:
        require(not args.groups,'only the full matrix can be saved')
        with (args.root/'review.json').open('xb') as f:
            f.write(data.encode())
        print(dc.sha(data.encode()))
    else:
        print(data,end='')
