#!/usr/bin/env python3
"""Build a redistributable tools/kext overlay; never bundle Apple-derived pkg."""
from pathlib import Path
import json
import shutil
import tempfile
import urllib.request
import zipfile
import graphics as g

ROOT = Path(__file__).resolve().parent.parent

def build():
    payload = g.BASE / 'payload'
    if payload.exists():
        shutil.rmtree(payload)
    payload.mkdir()
    licenses = g.BASE / 'licenses'
    licenses.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as t:
        t = Path(t)
        for key, kext in [('wex', 'WhateverXe.kext'), ('anchor', 'AMFIAnchor.kext')]:
            spec = g.MANIFEST[key]
            archive = t / (key + '.zip')
            g.fetch(spec['url'], spec['sha256'], archive)
            unpack = t / key
            g.extract(archive, unpack)
            matches = list(unpack.rglob(kext))
            if len(matches) != 1:
                raise ValueError('Unexpected upstream ZIP shape')
            shutil.copytree(matches[0], payload / kext)
            for f in unpack.rglob('*'):
                if f.is_file() and (f.name.startswith('LICENSE') or f.name == 'NOTICES.md'):
                    shutil.copy2(f, licenses / (key + '-' + f.name))
        # Codeless injector copied verbatim from the pinned AMFIAnchor source tag.
        injector = payload / 'AMFIAnchorInjector.kext/Contents'
        injector.mkdir(parents=True)
        g.fetch('https://raw.githubusercontent.com/b00t0x/AMFIAnchor/a53eb2f4187ea7c83163ef68c21288d8fa1781f1/Injectors/AMFIAnchorInjector.kext/Contents/Info.plist',
                '787000ebd869d2654d169098daa6e8dac646caf29b842695833f9d5847e2ec68', injector / 'Info.plist')
        g.fetch('https://raw.githubusercontent.com/b00t0x/WhateverXe/9092eb48c4865df1136d5f472339ae5c8c735e5c/LICENSE.txt',
                '8f99f6082ccc808df2ece79446108bfd5c0c04da9ba81c5463568ced862a0b05', licenses / 'WhateverXe-LICENSE.txt')
    (g.BASE / 'payload-sha256.json').write_text(json.dumps(g.tree(payload), indent=2) + '\n')
    (licenses / 'README.md').write_text('WhateverXe: BSD-3-Clause. AMFIAnchor: see included license/notices.\nGraphics pkg contains Apple/Intel-derived software and is NOT redistributed here.\nDownload directly from the pinned upstream URL after reviewing its terms.\n')
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    output = dist / 'Lenovo-Yoga-WhateverXe-Preview.zip'
    members = ['README-FIRST.md', 'COMPATIBILITY.md', 'VALIDATION.md', 'Install-Graphics.command', 'Revert.command', 'Inspect-Recovery.command', 'graphics.py',
               'manifest.json', 'payload-sha256.json']
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for n in members:
            z.write(g.BASE / n, n)
        for directory in [payload, licenses]:
            for p in sorted(directory.rglob('*')):
                if p.is_file():
                    z.write(p, str(p.relative_to(g.BASE)))
        for n in ['Collect-Yoga-Graphics.command', 'list-display-modes.js']:
            z.write(ROOT / 'tools' / n, n)
    restore = dist / 'Restore-Original-Graphics.zip'
    with zipfile.ZipFile(restore, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ('Revert.command', 'graphics.py', 'manifest.json'):
            z.write(g.BASE / name, name)
    shutil.copy2(g.BASE / 'manifest.json', dist / 'compatible-manifest.json')
    (dist / 'SHA256SUMS.txt').write_text(''.join(g.digest(p) + '  ' + p.name + '\n' for p in [output, restore, dist / 'compatible-manifest.json']))
    print(output)

if __name__ == '__main__':
    build()
