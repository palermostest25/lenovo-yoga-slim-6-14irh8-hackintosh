#!/usr/bin/env python3
from pathlib import Path
import hashlib
import json
import plistlib
import subprocess
import sys
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'graphics-preview'))
import graphics as g

def build():
    p = g.validate(ROOT / 'EFI')
    identity = p['PlatformInfo']['Generic']
    if 'REPLACE_' in str(identity) or identity['SystemUUID'] == '00000000-0000-0000-0000-000000000000' or not any(identity['ROM']):
        raise ValueError('Complete EFI requires its fixed generated identity')
    g.baseline_check(ROOT / 'EFI')
    dist = ROOT / 'dist'
    dist.mkdir(exist_ok=True)
    output = dist / 'Lenovo-Yoga-Slim6-Known-Good-EFI.zip'
    with zipfile.ZipFile(output, 'w', zipfile.ZIP_DEFLATED) as z:
        for directory in ('EFI', 'tools'):
            for f in sorted((ROOT / directory).rglob('*')):
                if f.is_file() and not g.metadata_file(f):
                    z.write(f, str(f.relative_to(ROOT)))
        for name in ('README-FIRST.md', 'Install-Known-Good-Graphics.command', 'download_graphics.py'):
            z.write(ROOT / 'reinstall' / name, name)
        z.writestr('build-info.json', json.dumps(dict(
            source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
            profile='original-custom-oled',whateverxe='0.7.0-custom',graphics='0.4.0',
            identity='fixed-generated-in-repository',hardware_tested_by_agent=False),indent=2)+'\n')
        hashes = ''.join(f'{v}  EFI/{k}\n' for k,v in g.tree(ROOT / 'EFI').items())
        z.writestr('EFI-SHA256SUMS.txt', hashes)
    with zipfile.ZipFile(output) as z:
        assert z.testzip() is None
        assert plistlib.loads(z.read('EFI/OC/config.plist')) == p
        assert z.getinfo('Install-Known-Good-Graphics.command').external_attr >> 16 & 0o111
        for name, sha in g.tree(ROOT / 'EFI').items():
            assert hashlib.sha256(z.read('EFI/'+name)).hexdigest()==sha
    (dist / 'EFI-SHA256SUMS.txt').write_text(g.digest(output)+'  '+output.name+'\n')
    print(output)

if __name__ == '__main__':
    build()
