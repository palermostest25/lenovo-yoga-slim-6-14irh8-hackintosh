#!/usr/bin/env python3
"""Package full EFI + manual overlay for the pinned 0.8.7 OLED build."""
import argparse
import hashlib
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'graphics-preview'))
import graphics as g

def main():
    p=argparse.ArgumentParser();p.add_argument('--build',type=Path,required=True);p.add_argument('--source',type=Path,required=True);p.add_argument('--tests',type=Path,required=True);a=p.parse_args()
    meta=json.loads((ROOT/'fork087/provenance.json').read_text())
    actual_tree=subprocess.check_output(['git','rev-parse','HEAD^{tree}'],cwd=a.source,text=True).strip()
    assert actual_tree==meta['expected_source_tree']
    binary=a.build/'WhateverXe.kext'
    assert plistlib.loads((binary/'Contents/Info.plist').read_bytes())['CFBundleVersion']=='0.8.7'
    tests=json.loads((a.tests/'results.json').read_text())
    assert not tests['summary']['failed']
    donor_tests=json.loads((a.source/'yoga-donor-tests/results.json').read_text())
    assert donor_tests['jobs']['display13_edp_keep_route_native']['status']=='passed'
    with tempfile.TemporaryDirectory() as temp:
        temp=Path(temp)
        efi=temp/'EFI';shutil.copytree(ROOT/'EFI',efi)
        original=plistlib.loads((efi/'OC/config.plist').read_bytes())
        config=g.transform(original,auxdim=True)
        args=config['NVRAM']['Add'][g.GUID]['boot-args'].split()
        for arg in ('-wex-edp-keep','-wex-edp-blank'):
            if arg not in args:args.append(arg)
        config['NVRAM']['Add'][g.GUID]['boot-args']=' '.join(args)
        (efi/'OC/config.plist').write_bytes(plistlib.dumps(config,sort_keys=False))
        assert config['PlatformInfo']==original['PlatformInfo']
        for name in ('AMFIAnchor.kext','AMFIAnchorInjector.kext'):
            dest=efi/'OC/Kexts'/name
            if dest.exists():shutil.rmtree(dest)
            shutil.copytree(g.BASE/'payload'/name,dest)
        shutil.rmtree(efi/'OC/Kexts/WhateverXe.kext');shutil.copytree(binary,efi/'OC/Kexts/WhateverXe.kext')
        g.validate(efi)
        subprocess.run([str(ROOT/'validator/ocvalidate'),str(efi/'OC/config.plist')],check=True)
        dist=ROOT/'dist';dist.mkdir(exist_ok=True)
        meta.update(build_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),kext_sha256=g.digest(binary/'Contents/MacOS/WhateverXe'),test_summary=tests['summary'],exact_donor_summary=donor_tests['summary'])
        notes=(ROOT/'fork087/README-FIRST.md').read_bytes()
        for name,full in [('Lenovo-Yoga-OLED-0.8.7-Full-EFI.zip',True),('WhateverXe-0.8.7-Yoga-OLED-Kext.zip',False)]:
            with zipfile.ZipFile(dist/name,'w',zipfile.ZIP_DEFLATED) as z:
                target=efi if full else binary
                for f in sorted(target.rglob('*')):
                    if f.is_file() and not g.metadata_file(f):z.write(f,str(f.relative_to(temp if full else a.build)))
                z.writestr('README-FIRST.md',notes);z.writestr('provenance.json',json.dumps(meta,indent=2)+'\n')
                z.write(a.build/'build-manifest.json','build-manifest.json')
                z.write(a.tests/'results.json','cpu-tests.json')
                z.write(a.source/'yoga-donor-tests/results.json','donor-tests.json')
                z.write(a.source/'LICENSE.txt','licenses/WhateverXe-LICENSE.txt')
                for license in (g.BASE/'licenses').glob('*'):
                    if license.is_file():z.write(license,'licenses/'+license.name)
        install=temp/'installer';install.mkdir()
        for name in ('Install-OLED.command','Restore-Previous.command','install_oled.py'):
            shutil.copy2(ROOT/'fork087'/name,install/name)
        shutil.copy2(g.BASE/'graphics.py',install/'graphics.py')
        manifest=json.loads((g.BASE/'manifest.json').read_text());manifest['profile']='yoga-oled';manifest['version']=meta['version']
        (install/'manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')
        shutil.copytree(g.BASE/'licenses',install/'licenses')
        payload=install/'payload';payload.mkdir()
        for name in g.MANAGED:shutil.copytree(efi/'OC/Kexts'/name,payload/name)
        (install/'payload-sha256.json').write_text(json.dumps(g.tree(payload),indent=2)+'\n')
        (install/'README-FIRST.md').write_bytes(notes)
        (install/'provenance.json').write_text(json.dumps(meta,indent=2)+'\n')
        with zipfile.ZipFile(dist/'Install-Yoga-OLED-0.8.7.zip','w',zipfile.ZIP_DEFLATED) as z:
            for f in install.rglob('*'):
                if f.is_file():z.write(f,str(f.relative_to(install)))
        subprocess.run(['git','archive','--format=zip','-o',str(dist/'WhateverXe-Yoga-OLED-source.zip'),'HEAD'],cwd=a.source,check=True)
        with zipfile.ZipFile(dist/'Install-Yoga-OLED-0.8.7.zip') as z:
            for name in ('manifest.json','payload-sha256.json','provenance.json'):
                json.loads(z.read(name))
            assert z.getinfo('Install-OLED.command').external_attr >> 16 & 0o111
        files=[dist/n for n in ('Lenovo-Yoga-OLED-0.8.7-Full-EFI.zip','WhateverXe-0.8.7-Yoga-OLED-Kext.zip','WhateverXe-Yoga-OLED-source.zip','Install-Yoga-OLED-0.8.7.zip')]
        for path in files:
            with zipfile.ZipFile(path) as z:assert z.testzip() is None
        with zipfile.ZipFile(files[0]) as z:
            assert plistlib.loads(z.read('EFI/OC/config.plist'))==config
            assert hashlib.sha256(z.read('EFI/OC/Kexts/WhateverXe.kext/Contents/MacOS/WhateverXe')).hexdigest()==meta['kext_sha256']
        (dist/'OLED-SHA256SUMS.txt').write_text(''.join(g.digest(f)+'  '+f.name+'\n' for f in files))
        print(json.dumps(meta,indent=2))

if __name__=='__main__':main()
