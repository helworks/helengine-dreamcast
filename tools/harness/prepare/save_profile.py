"""Retain the generated Harness project and its managed references for the local Dreamcast loop."""
import argparse
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from retain import sha, PAIR, lease


def save(profile, output):
    profile = profile.resolve(strict=True)
    if not profile.is_relative_to(lease()):
        raise ValueError('expected generated CLI project inside the private lease')
    project = profile/'build-graph/code-projects/Harness/Harness.csproj'
    tree = ET.parse(project)
    references = output/'references'
    references.mkdir(parents=True)
    for item in tree.findall('ItemGroup/Reference'):
        path = Path(item.attrib['HintPath']).resolve(strict=True)
        target = references/path.name
        if not target.exists():
            shutil.copyfile(path, target)
        if sha(path) != sha(target):
            raise ValueError('ambiguous managed reference')
        item.set('HintPath', str(Path('references')/path.name))
    tree.find('PropertyGroup/BaseIntermediateOutputPath').text = 'obj\\'
    group, = [g for g in tree.findall('ItemGroup') if g.find('Compile') is not None]
    group.clear()
    for name in ('GlobalUsings.g.cs', 'HarnessSceneComponent.cs', 'HarnessState.cs'):
        ET.SubElement(group, 'Compile', Include=name)
    tree.write(output/'Harness.csproj', encoding='utf-8')
    shutil.copyfile(project.with_name('GlobalUsings.g.cs'), output/'GlobalUsings.g.cs')
    command, *_ = [line for line in (profile/'build-graph/logs/generated-core-regeneration.log').read_text().splitlines()
                   if ' process-command ' in line and ' --platform dc ' in line]
    options = ['runtime-specialization=dc-romfs-package', 'include-project-defined-preprocessor-symbols=true']
    for option in command.split(' --set ')[1:]:
        if option.startswith('include-project-defined-preprocessor-symbols='):
            continue
        if option.startswith('"'):
            option = option[1:-1].replace('\\"', '"')
        options.append(option)
    (output/'options.txt').write_text('\n'.join(options)+'\n', encoding='utf8')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('profile', type=Path)
    save(parser.parse_args().profile, PAIR/'profile')
