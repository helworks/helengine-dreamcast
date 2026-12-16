"""Verify each distinct edited Dreamcast ELF against a clean boot to vblank 450."""
import argparse
import json
from statistics import median
import shutil

from replay import emulator, native, output


def report(source,control,boot=None):
    rows,verified = [],{}
    for index,file in enumerate(sorted(source.glob('*/preview.json'),key=lambda p:int(p.parent.name))):
        item = json.loads(file.read_bytes())
        digest = item['elf']
        if int(file.parent.name)!=index or native.sha(file.parent/native.RUNTIME)!=digest:
            raise ValueError('missing or damaged input')
        if item['mode']=='checkpoint':
            if item['end']-item['start']!=85 or not 0<=item['patchBytes']<=256:
                raise ValueError('invalid preview')
        elif item['mode']!='cold':
            raise ValueError('unknown replay mode')
        if digest not in verified:
            directory = control/f'{index:02d}'
            if boot:
                directory.mkdir()
                shutil.copyfile(file.parent/native.RUNTIME,directory/native.RUNTIME)
                fresh = boot(control.name,index,digest,True)
                (directory/'cold.json').write_text(json.dumps(fresh,indent=2)+'\n')
            fresh = json.loads((directory/'cold.json').read_bytes())
            if fresh['mode']!='cold' or fresh['elf']!=digest or native.sha(directory/native.RUNTIME)!=digest:
                raise ValueError('invalid control')
            journal = [json.loads(r) for r in (directory/'cold/journal.jsonl').read_bytes().splitlines()]
            launch, = [r['response'] for r in journal if r['method']=='launch']
            stop, = [r['response'] for r in journal if r['method']=='stop']
            if (any(r['method'] in ('write_memory','load_state') for r in journal)
                    or not stop['stopped'] or launch['launch_id']!=stop['launch_id']
                    or stop['launch_id']!=fresh['session'] or launch['launch_start']['boundary']!='pre_first_instruction'):
                raise ValueError('not an independent control')
            verified[digest] = fresh
        ref = verified[digest]
        state = item['state']
        if not (item['routeFrame']==ref['routeFrame']==450 and ref['state']==state and len(state['registers'])==28):
            changed = [k for k,v in state.items() if ref['state'].get(k)!=v]
            raise ValueError(f'{index}: cold mismatch {changed}')
        if not index:
            setup = item['setup_s']
        rows.append(dict(variant=item['version'],mode=item['mode'],created=item.get('created',False),elf=digest,result=state['result'],
                         rgb=state['rgb'],codegenMs=round(item['codegen_s']*1000,3),
                         elfMs=round(item['edit_to_elf_s']*1000,3),resultMs=round(item['edit_to_result_s']*1000,3)))
        if boot:
            print(index,item['version'],state['result'],state['rgb'][:10],flush=True)
    if len(rows)<2 or len(set(r['session'] for r in verified.values()))!=len(verified):
        raise ValueError('insufficient evidence')
    def summarize(values):
        if not values:
            return None
        return dict(count=len(values),**{stat+key:round(agg(r[key] for r in values),3)
                for stat,agg in [('median_',median),('max_',max)] for key in ('elfMs','resultMs')})
    warm = rows[1:]
    return dict(coldMatches=len(verified),setupMs=round(setup*1000,3),warm=summarize(warm),
                compatible=summarize([r for r in warm if r['mode']=='checkpoint' and not r['created']]),samples=rows)


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run')
    parser.add_argument('control')
    parser.add_argument('--offline',action='store_true')
    args = parser.parse_args()
    src,dest = output(args.run),output(args.control)
    if args.offline:
        print(json.dumps(report(src,dest),indent=2))
    else:
        dest.mkdir()
        with emulator() as launch:
            result = report(src,dest,launch)
        (dest/'comparison.json').write_text(json.dumps(result,indent=2)+'\n')
        print({k:v for k,v in result.items() if k!='samples'})
