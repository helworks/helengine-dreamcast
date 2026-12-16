"""Alternate resident compilers to measure PCH effects on identical edits."""
from contextlib import ExitStack
import json
import re
import shutil
from statistics import median
import sys
from time import perf_counter

import dc_native as dc


def compare(name):
    if not re.fullmatch('[A-Za-z0-9][A-Za-z0-9_-]{0,63}', name):
        raise ValueError('invalid output name')
    output = dc.OUTPUT/name
    output.mkdir(parents=True)
    sys.path.insert(0, str(dc.HERE.parent/'prepare'))
    import gameplay

    source = dc.PAIR/'A'/dc.MODULE
    double = dc.slot_dir()/'double'
    shutil.copytree(source, double)
    state = double/'HarnessState.cs'
    text = state.read_bytes()
    if text.count(b'Tick++;') != 1:
        raise ValueError('unexpected counter increment')
    state.write_bytes(text.replace(b'Tick++;', b'Tick += 2u;'))
    dc.require_pair(dc.PAIR/'A', dc.PAIR/'B')
    results = []
    with ExitStack() as sessions:
        worker = sessions.enter_context(gameplay.Compiler())
        native = sessions.enter_context(dc.Compiler())
        quick = sessions.enter_context(dc.QuickCompiler())
        seen = {}
        for index, variant in enumerate(('A', 'B', 'double', 'A', 'double', 'B')):
            path = double if variant == 'double' else dc.PAIR/variant/dc.MODULE
            start = perf_counter()
            emitted = worker.build(index, path)
            elapsed = perf_counter()-start
            if variant != 'double':
                gameplay.check_reference(emitted, variant)
            row = dict(variant=variant, codegen_s=elapsed, inputs=dc.tree(path))
            order = [('normal', native), ('quick', quick)]
            for key, compiler in (reversed(order) if index % 2 else order):
                product = compiler.build(index, emitted)/dc.RUNTIME
                digest = dc.sha(product)
                if seen.setdefault(variant, digest) != digest or len(set(seen.values())) != len(seen):
                    raise ValueError('runtime mismatch')
                row[key] = compiler.timing
                row['runtime_sha256'] = digest
            results.append(row)
            print(variant, row['normal']['native_s'], row['quick']['native_s'], flush=True)
    summary = {kind:median(row[kind]['native_s'] for row in results) for kind in ('normal','quick')}
    report = dict(median_native_s=summary, edits=results, kit=dc.sha(dc.PRESET/'manifest.json'),
                  quick=dc.sha(dc.HERE/'dc_quick.mk'))
    (output/'comparison.json').write_text(json.dumps(report, indent=2)+'\n')
    print(summary)


if __name__ == '__main__':
    compare(sys.argv[1])
