from pathlib import Path
import argparse,hashlib,json,plistlib,subprocess,sys,tempfile,zipfile
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'graphics-preview'))
import graphics as g
p=argparse.ArgumentParser();p.add_argument('--validator',type=Path,required=True);a=p.parse_args()
with tempfile.TemporaryDirectory() as t:
    t=Path(t);efi=t/'EFI'
    g.prepare(ROOT/'EFI',efi,auxdim=False)
    subprocess.run([str(a.validator.resolve()),str(efi/'OC/config.plist')],check=True)
    p=plistlib.loads((efi/'OC/config.plist').read_bytes())
    args=p['NVRAM']['Add'][g.GUID]['boot-args'].split()
    assert '-wex-edp-keep' not in args and '-wex-edp-blank' not in args
    assert hashlib.sha256((efi/'OC/Kexts/WhateverXe.kext/Contents/MacOS/WhateverXe').read_bytes()).hexdigest()==g.tree(g.BASE/'payload')['WhateverXe.kext/Contents/MacOS/WhateverXe']
    out=ROOT/'dist/Recovery-Official-0.8.7-EFI.zip'
    with zipfile.ZipFile(out,'w',zipfile.ZIP_DEFLATED) as z:
        for f in efi.rglob('*'):
            if f.is_file() and not g.metadata_file(f):z.write(f,str(f.relative_to(t)))
        z.writestr('README-FIRST.txt','Recovery EFI: unmodified official WhateverXe 0.8.7, AMFIAnchor 0.1.2 plus injector, Graphics 0.4.6 remains installed.\nUse the external monitor. Internal OLED is not expected to work with this official profile.\nCopy EFI/OC and EFI/BOOT to the chosen EFI partition from Windows, another computer/USB, or Recovery. Preserve other vendors such as Microsoft.\nThis complete EFI contains the fixed generated identity from the repository.\nAfter booting, use Restore-Previous.command from the OLED installer if you need to restore your locally saved personalized config.\nDo not use the original custom 0.7.0 EFI alone with Graphics 0.4.6.\n')
        z.writestr('provenance.json',json.dumps(dict(profile='official-recovery',wex=g.MANIFEST['wex'],graphics='0.4.6',anchor=g.MANIFEST['anchor'],source_commit=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()),indent=2)+'\n')
    with zipfile.ZipFile(out) as z:assert z.testzip() is None
    (ROOT/'dist/Recovery-SHA256SUMS.txt').write_text(g.digest(out)+'  '+out.name+'\n')
    print(out)
