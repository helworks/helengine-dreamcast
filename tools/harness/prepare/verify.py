"""Verify the Dreamcast scene pair, C# edit and exact inputs to KOS."""
import argparse
from hashlib import sha256
import json
from pathlib import Path
import struct

from retain import PAIR, REPO, SCENES, git, lease, sha, tree, prepare, require


def menu_route(blob):
    """Decode the first cooked MenuItemComponent in each of the two panels."""
    tag = prepare.string(b'DemoDisc.menu.MenuItemComponent, DemoDisc') + bytes(4)
    panels = {}
    for chunk in blob.split(tag)[1:]:
        size, = struct.unpack_from('<I', chunk)
        item = chunk[4:4+size]
        require(len(item) == size and item[:8] == b'\x02\x01  \x08\0\0\0', 'menu field layout')
        kind, = struct.unpack_from('<I', item, 8)
        values = []
        offset = 20
        for skip in (0, 0, 8):
            offset += skip
            length, = struct.unpack_from('<I', item, offset)
            offset += 4
            values.append(item[offset:offset+length].decode())
            offset += length
        require(offset == size, 'truncated menu item')
        name, panel, target = values
        panels.setdefault(panel, [name, kind, target])
    require(panels.get('main') == ['main-scenes', 1, 'scene-select'] and
            panels.get('scene-select') == ['scene-code-iteration', 2, 'harness-code']
            and prepare.string(b'Code Iteration') in blob, 'unexpected cooked route')
    return [panels['main'], panels['scene-select']]


def sources(root):
    record = json.loads((root/'prepared.json').read_bytes())
    after = prepare.sources.verify_sources(root/'A/game', root/'B/game')
    require(after['sources'] == record['pair']['sources'], 'Harness changed during staging')
    for variant in 'AB':
        tree, _, _ = prepare.sources._snapshot(root/variant/'game', variant)
        for stem in ('main_menu_background', 'helengine-logo'):
            name = f'assets/textures/menu/{stem}.png.hasset'
            tree[name] = sha(prepare.PROJECT/name)
        require(prepare.sources._tree_hash(tree) == record['pair']['treeSha256'][variant],
                'unexpected project edit')
        saved = PAIR/variant
        for name in (prepare.MENU, prepare.RUNTIME, *prepare.sources.PINNED):
            require(sha(saved/name) == sha(root/variant/'game'/name), 'source evidence mismatch')
        require((saved/prepare.MENU).read_bytes() == prepare.route((prepare.PROJECT/prepare.MENU).read_bytes()),
                'unexpected menu route')
    return record['pair']


def retained_inputs():
    variants = {}
    generated = {}
    for variant in 'AB':
        variants[variant] = {}
        for key in ['content','catalog','generated-core','assets']:
            files = tree(PAIR/variant/key)
            if key == 'generated-core':
                generated[variant] = files
            digest = sha256(json.dumps(files, sort_keys=True).encode()).hexdigest()
            variants[variant][key] = dict(files=len(files), sha256=digest)
    for key in ['content','catalog']:
        require(variants['A'][key] == variants['B'][key], 'different ' + key)
    left, right = generated['A'], generated['B']
    require(left.keys() == right.keys(), 'different C++ trees')
    changed = sorted(n for n,h in left.items() if right[n] != h)
    header = 'HarnessSceneComponent.hpp'
    require(set(changed) - {'cpp-conversion-report.json', 'generated_windows_handoff.cmake'} == {header},
            'unexpected C++ changes')
    a, b = [(PAIR/v/'generated-core'/header).read_bytes() for v in 'AB']
    require(a.count(b'CodeGain = 3U;') == 1 and a.replace(b'CodeGain = 3U;', b'CodeGain = 5U;') == b,
            'wrong generated gameplay gain')
    route = menu_route((PAIR/'A/content/cooked/scenes/demodiscmainmenu.hasset').read_bytes())
    return dict(variants=variants, generatedChanges=changed, route=route, profile=tree(PAIR/'profile'))


def verify(root):
    require(root.resolve(strict=True).parent == lease(), 'private project required')
    return dict(qualification=False, emulatorRun=False, scenes=SCENES.split(';'), startup='DemoDiscMainMenu',
                menu=['Rendering','Code Iteration'], sources=sources(root), **retained_inputs(),
                platform=git(REPO,'rev-parse','HEAD'), engine=git(REPO.parent/'helengine','rev-parse','HEAD'),
                demoDisc=git(prepare.PROJECT,'rev-parse','HEAD'),
                builder=sha(lease()/'managed/bin/helengine.dreamcast.builder/debug/helengine.dreamcast.builder.dll'),
                cli=sha(root/'A/cli/helengine.buildcli.dll'),
                converter=sha(root/'A/cli/codegen/cs2.cpp.dll'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path, nargs='?', help='omit to recheck only the retained trees')
    args = parser.parse_args()
    result = verify(args.root) if args.root else retained_inputs()
    target = PAIR/'pair.json'
    if target.exists() or args.root is None:
        receipt = json.loads(target.read_bytes())
        require(all(receipt[key] == value for key, value in result.items()), 'receipt mismatch')
    else:
        with target.open('x', encoding='utf8') as stream:
            stream.write(json.dumps(result, indent=2, sort_keys=True)+'\n')
    print(json.dumps(result['variants']))
