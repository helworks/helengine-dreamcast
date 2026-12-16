"""Use the shared Roslyn hot session with the actual Dreamcast conversion options."""
from contextlib import contextmanager
from importlib.util import module_from_spec, spec_from_file_location
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import threading
import xml.etree.ElementTree as ET

import re
from stage import REPO, PAIR, lease

TOOL = REPO.parent/'builds/helengine-ps1/code-loop/managed/bin/helengine.buildcli/debug/codegen/codegen.exe'
CATALOG = REPO.parent/'helengine/engine/helengine.editor/codegen/features/helengine-feature-catalog.json'
MODULE = Path('assets/codebase/Harness')
TYPES = ('HarnessSceneComponent', 'HarnessState')
GENERATED = tuple(name + ext for name in TYPES for ext in ('.cpp', '.hpp'))
GAIN = re.compile(rb'(?m)^        public const uint CodeGain = ([0-9]+)u;')

HOT = REPO.parent/'helengine-ps1/tools/harness/ps1-code/iteration/hot_codegen/client.py'
spec = spec_from_file_location('shared_hot_codegen', HOT)
client = module_from_spec(spec)
spec.loader.exec_module(client)


class DreamcastConverter(client.HotConverter):
    def _start(self):
        args = ['dotnet', self.dll, self.tool, '--gameplay-runtime', self.templates,
                '--cpp', '--project', self.project, '--feature-catalog', self.catalog,
                '--platform', 'dc', '--language', 'cpp', '--endianness', 'little']
        for option in self.options:
            args.extend(['--set', option])
        with self.log.open('wb') as log:
            self.process = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                            stderr=log, env=self.env, cwd=self.project.parent)
        self.reader = threading.Thread(target=self._read, daemon=True)
        self.reader.start()


@contextmanager
def Compiler():
    """Keep a single Roslyn worker and its emitted directories alive for the session."""
    with tempfile.TemporaryDirectory(dir=lease(), prefix='dc-worker-') as work:
        with session(Path(work), PAIR/'profile', PAIR/'A'/MODULE) as compiler:
            yield compiler


@contextmanager
def session(root, profile, initial):
    shutil.copytree(profile, root, dirs_exist_ok=True)
    sources = root/'sources'
    sources.mkdir()
    shutil.copyfile(root/'GlobalUsings.g.cs', sources/'GlobalUsings.g.cs')
    project = ET.parse(root/'Harness.csproj')
    for item in project.findall('ItemGroup/Compile'):
        item.set('Include', str(sources/item.attrib['Include']))
    project.write(root/'Harness.csproj', encoding='utf-8')
    names = ('HarnessState.cs', 'HarnessSceneComponent.cs')
    for name in names:
        shutil.copyfile(initial/name, sources/name)
    options = (profile/'options.txt').read_text().splitlines()
    options.append('load-native-runtime-metadata=false')
    env = dict(os.environ, NUGET_PACKAGES=str(Path.home()/'.nuget/packages'), NuGetAudit='false',
               RestoreSources=str(Path.home()/'.nuget/packages'), DOTNET_PROCESSOR_COUNT='4',
               UseSharedCompilation='false')
    with DreamcastConverter(root/'Harness.csproj', TOOL, CATALOG, env, options, gameplay_only=True) as worker:
        compiler = Gameplay(worker, sources)
        check_reference(compiler.build(0, initial), 'A')
        yield compiler


def check_reference(output, variant):
    for name in GENERATED:
        if (output/name).read_bytes() != (PAIR/variant/'generated-core'/name).read_bytes():
            raise ValueError(f'{name} differs from CLI {variant}')


class Gameplay:
    def __init__(self, worker, sources):
        self.worker = worker
        self.sources = sources
        self.calls = 0
        self.contract = None

    def build(self, index, sources):
        if type(index) is not int or index < 0:
            raise ValueError('invalid edit number')
        sources = Path(sources).resolve(strict=True)
        names = {kind+'.cs' for kind in TYPES}
        if {p.relative_to(sources).as_posix() for p in sources.rglob('*.cs')} != names:
            raise ValueError('expected exactly two Harness sources')
        snapshot = {name: (sources/name).read_bytes() for name in names}
        gain, = GAIN.findall(snapshot['HarnessSceneComponent.cs'])
        for name, data in snapshot.items():
            (self.sources/name).write_bytes(data)
        self.calls += 1
        output = self.sources.parent/f'edit-{index}-{self.calls}'
        report = self.worker.convert(output)['report']
        contract = {key: report[key] for key in ('assemblyName', 'emittedTypeCount', 'activeProfiles',
                                                'buildFeatures', 'registeredRuntimeRequirements')}
        if self.contract is not None and contract != self.contract:
            raise ValueError('changed runtime requirements need a full Dreamcast build')
        if any((sources/name).read_bytes() != data for name, data in snapshot.items()):
            raise RuntimeError('source changed during conversion')
        for kind in TYPES:
            name = kind+'.hpp'
            expected = (PAIR/'A/generated-core'/name).read_bytes()
            if kind == 'HarnessSceneComponent':
                expected = expected.replace(b'CodeGain = 3U;', b'CodeGain = '+gain+b'U;')
            if (output/name).read_bytes() != expected:
                raise ValueError(f'changed interface {name} requires a full Dreamcast build')
        self.contract = contract
        return output


if __name__ == '__main__':
    from time import perf_counter
    with Compiler() as worker:
        for index, variant in enumerate('ABA'):
            start = perf_counter()
            emitted = worker.build(index, PAIR/variant/MODULE)
            check_reference(emitted, variant)
            print(variant, round((perf_counter()-start)*1000), 'ms, all four files match CLI')
