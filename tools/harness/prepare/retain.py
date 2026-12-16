"""Retain source evidence and the exact CLI-staged KOS inputs."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from stage import PAIR, REPO, SCENES, lease


def sha(path):
    return sha256(path.read_bytes()).hexdigest()


def tree(folder):
    files = {item.relative_to(folder).as_posix(): sha(item) for item in sorted(folder.rglob('*')) if item.is_file()}
    if not files:
        raise ValueError('empty directory')
    return files


HARNESS = REPO.parent/'helengine-ps1/tools/harness/ps1-code/menu-route'
sys.path.insert(0, str(HARNESS))
import prepare


def require(ok, message):
    if not ok:
        raise ValueError(message)


def git(root, *args):
    return subprocess.check_output(['git','-C',root,*args], text=True).strip()


def retain(src, dst):
    require(src.is_file() and not src.is_symlink(), 'invalid artifact')
    dst.parent.mkdir(parents=True, exist_ok=True)
    if not dst.exists():
        with src.open('rb') as r, dst.open('xb') as w:
            shutil.copyfileobj(r, w)
    require(sha(src) == sha(dst), 'different artifact ' + dst.name)


def staged(root, version):
    work = root/version
    dest = PAIR/version
    cache, = (work/'cache/v2').glob('*/b/dc/Debug/debug')
    catalog, = cache.rglob('dc_runtime_scene_catalog.cpp')
    core = cache/'build-graph/generated-core'
    require((core/'helengine_core_unity.cpp').is_file(), 'missing generated core')
    content = cache/'build-graph/builder/dreamcast-build/content'
    text = catalog.read_text()
    require('const char kStartupSceneId[] = "DemoDiscMainMenu";' in text, 'startup')
    scenes = re.findall(r'\{"([^"]+)", "([^"]+)"\}', text)
    require([s for s,_ in scenes] == SCENES.split(';'), 'wrong scene order')
    for _, name in scenes:
        require((content/name).is_file() and (content/name).resolve().is_relative_to(content), 'missing staged scene')
    for source, name in [(core, 'generated-core'), (content, 'content'), (catalog.parent, 'catalog')]:
        if not (dest/name).exists():
            shutil.copytree(source, dest/name)
        require(tree(source) == tree(dest/name), 'staged artifact changed')
    for key in [prepare.MENU, prepare.RUNTIME, *prepare.sources.PINNED]:
        retain(work/'game'/key, dest/key)
    retain(work/'build.log', dest/'stage.log')
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('variant', choices=['A','B'])
    args = parser.parse_args()
    require(args.root.resolve(strict=True).parent == lease(), 'private project required')
    print(staged(args.root, args.variant))
