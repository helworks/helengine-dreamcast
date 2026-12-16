"""Build or independently review a complete Dreamcast Code presentation offline."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import shutil
import subprocess

from audit import audit
from events import LABELS, encode, require
from media import CLIPS, digest, video

HERE = Path(__file__).resolve().parent
SITE = HERE.parents[3]/'helworks.github.io'
POLICY = HERE/'policy-v1.json'


def document(folder, name, obj, review):
    path = folder/name
    data = (json.dumps(obj, ensure_ascii=False, indent=2, allow_nan=False)+'\n').encode()
    if review:
        require(path.read_bytes() == data, f'unexpected document {name}')
    else:
        with path.open('xb') as stream:
            stream.write(data)
    return dict(path=name, sha256=sha256(data).hexdigest())


def project(folder, run, manifest, policy):
    return json.loads(subprocess.check_output(
        ['node', HERE/'project.mjs', SITE/'tools', folder],
        input=encode(dict(run=run, manifest=manifest, policy=policy))))


def public_documents(manifest, player, checks, events, values, n):
    public = {k: manifest[k] for k in ('platform','feature','timelineSource','video','videoFallback',
                                      'clips','recordedUtc','subject','bytes','fallbackBytes','sha256',
                                      'fallbackSha256')}
    receipt = dict(platform='dc', feature='codeRerun', runId=manifest['runId'], singleRun=True,
                   passed=len(checks), total=len(checks), fullReceiptSha256=manifest['receipt']['sha256'])
    qualification = dict(receipt, clipWindow=manifest['clipWindow'], policyId=manifest['criteria']['id'],
                         policySha256=digest(POLICY), runTimelineSha256=manifest['runTimeline']['sha256'],
                         masterSha256=manifest['master']['sha256'], logsSha256=[r['sha256'] for r in manifest['logs']],
                         preservation='The master, private journals, full timeline and receipt are retained separately.')
    a, b = values['A1'], values['B1']
    fps = player['video']['fps']
    pt = (f'Quatro partidas do Demo Disc de Dreamcast com os mesmos comandos. '
          f'No quadro {n}, o resultado em memória é {a} em A e {b} em B. Vídeo sem áudio a {fps} fps.')
    en = (f'Four Dreamcast Demo Disc launches with the same inputs. '
          f'At frame {n}, the result in memory is {a} on A and {b} on B. Silent video at {fps} fps.')
    es = (f'Cuatro partidas del Demo Disc de Dreamcast con las mismas entradas. '
          f'En el cuadro {n}, el resultado en memoria es {a} en A y {b} en B. Vídeo sin audio a {fps} fps.')
    receipt.update(date=manifest['recordedUtc'][:10], summary=pt, summaryEn=en, summaryEs=es,
                   evidencePreservation=qualification['preservation'])
    captions = [dict(t=e['t'], pt=e['what'], en=e['whatEn'], es=e['whatEs']) for e in events
                if e.get('checkId','').endswith(('.boot','.result'))]
    public.update(qualification=qualification, caption=pt, captionEn=en, captionEs=es, captions=captions,
                  sourceEvents=[e['id'] for e in events], inWindowChecks=[c['id'] for c in checks])
    return {'manifest.json':public, 'receipt.json':receipt, 'timeline.json':player}


def package(root, public, review):
    root = root.resolve(strict=True)
    folder = root/'bundle'
    public = public.resolve()
    if not review:
        require(not public.exists() and not public.is_relative_to(SITE.resolve())
                and not public.is_relative_to(folder), 'stage in a new folder outside the site and private bundle')
    policy = json.loads(POLICY.read_bytes())
    criteria = {k:v for k,v in policy.items() if k not in ('platform','feature')}
    start, frames, events, values, evidence = audit(root, policy)
    n = len(start['inputs'])
    fps = start['fps']
    if not review:
        folder.mkdir()
    master, clips, geometry = video(folder, frames, fps, review)
    total = master['durationS']
    subject = {k:start[k] for k in ('emulatorSha256','serverSha256','contentSha256','contentBSha256')}
    subject.update(adapter='flycast', contentName='Dreamcast Demo Disc, Rendering and Code Iteration, ELF A and B',
                   renderer=f'Flycast private drawable, {geometry} RGB24',
                   pairSha256=policy['pairSha256'], routeSha256=policy['routeSha256'],
                   inputSha256=sha256(encode(start['inputs'])).hexdigest(),
                   clock=f'Frames 1 through {n} at {fps} fps per launch, A1 A2 B1 B2, no audio')
    logs = [dict(path=f'../{label}/events.jsonl', sha256=digest(root/label/'events.jsonl')) for label in LABELS]
    common = dict(platform='dc', feature='codeRerun', runId=start['runId'], subject=subject,
                  master=master, logs=logs, criteria=criteria)
    run = dict(common, format='helworks-proof-run/1', timeBase='run', durationS=total, fps=fps,
               recordedUtc=start['recordedUtc'], start=dict(frame=0,state='frozen'), events=events)
    common.update(singleRun=True, runTimeline=document(folder, 'run-timeline.json', run, review))
    checks = [dict(id=e['checkId'], eventId=e['id'], runId=start['runId'], ok=e['ok'],
                   **({'evidence':e['evidence']} if 'evidence' in e else {}))
              for e in events if e['type'] == 'check']
    receipt = dict(common, format='helworks-proof-receipt/1', checks=checks, captureVerified=True,
                   policySha256=digest(POLICY), evidence=evidence)
    manifest = dict(common, receipt=document(folder, 'receipt-full.json', receipt, review),
                    recordedUtc=start['recordedUtc'], timelineSource='recording',
                    clips=clips, clipWindow=dict(startS=0,endS=total), video=clips[0]['path'],
                    videoFallback=clips[1]['path'], bytes=(folder/clips[0]['path']).stat().st_size,
                    fallbackBytes=(folder/clips[1]['path']).stat().st_size, sha256=clips[0]['sha256'],
                    fallbackSha256=clips[1]['sha256'])
    document(folder, 'manifest.json', manifest, review)
    projection = project(folder, run, manifest, policy)
    document(folder, 'timeline.json', projection['timeline'], review)
    docs = public_documents(manifest, projection['player'], checks, events, values, n)
    if not review:
        public.mkdir()
    for name, data in docs.items():
        document(public, name, data, review)
    for clip in clips:
        path = public/clip['path']
        if not review:
            shutil.copyfile(folder/path.name, path)
        require(digest(path) == clip['sha256'], 'public video mismatch')
    require({f.name for f in public.iterdir()} == set(docs) | {c[0] for c in CLIPS}, 'unexpected public files')
    return dict(runId=start['runId'], checks=len(checks), results=values, fullApproval=True,
                receiptSha256=manifest['receipt']['sha256'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=('build','review'))
    parser.add_argument('root', type=Path)
    parser.add_argument('public', type=Path)
    args = parser.parse_args()
    print(json.dumps(package(args.root, args.public, args.mode == 'review'), indent=2))
