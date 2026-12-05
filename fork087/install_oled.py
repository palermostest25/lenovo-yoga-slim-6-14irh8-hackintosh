#!/usr/bin/env python3
"""Install the consolidated OLED overlay; never changes macOS packages or sleep policy."""
import argparse
import copy
import datetime
import json
from pathlib import Path
import plistlib
import platform
import shutil
import subprocess
import tempfile
import graphics as g

BASE=Path(__file__).resolve().parent
SAVED=g.STATE/'oled-switches'

def config(p):
    p=copy.deepcopy(p)
    p['NVRAM']['Add'][g.GUID]['boot-args']=' '.join(a for a in p['NVRAM']['Add'][g.GUID]['boot-args'].split() if a not in ('-wex-edp-keep','-wex-edp-blank'))
    aux=any(e['BundlePath']=='AuxDim.kext' for e in p['Kernel']['Add'])
    p=g.transform(p,auxdim=aux)
    a=p['NVRAM']['Add'][g.GUID]['boot-args'].split()
    for arg in ('-wex-edp-keep','-wex-edp-blank'):
        if arg not in a:a.append(arg)
    p['NVRAM']['Add'][g.GUID]['boot-args']=' '.join(a)
    return p

def apply(efi, source):
    # Every replacement is verified before switching any active file. No retained EFI duplicates.
    prepared=[]
    for name in g.MANAGED:
        dest=efi/'OC/Kexts'/name
        src=source/'OC/Kexts'/name
        if not src.exists():
            prepared.append((dest,None));continue
        if dest.exists() and g.tree(dest)==g.tree(src):continue
        temp=dest.with_name(name+'.yoga-oled-new')
        if temp.exists():shutil.rmtree(temp)
        g.copy_plain(src,temp);g.verify_copy(src,temp);prepared.append((dest,temp))
    cfg=efi/'OC/config.yoga-oled-new'
    shutil.copyfile(source/'OC/config.plist',cfg)
    if g.digest(cfg)!=g.digest(source/'OC/config.plist'):raise ValueError('Config copy failed')
    for dest,temp in prepared:
        if dest.exists():shutil.rmtree(dest)
        if temp:temp.rename(dest)
    cfg.replace(efi/'OC/config.plist')
    g.validate(efi)
    for name in g.MANAGED:
        src=source/'OC/Kexts'/name;dest=efi/'OC/Kexts'/name
        if src.exists():g.verify_copy(src,dest)
        elif dest.exists():raise ValueError('Unexpected leftover graphics bundle')

def main():
    p=argparse.ArgumentParser();p.add_argument('--restore',action='store_true');a=p.parse_args()
    if platform.system()!='Darwin':raise ValueError('Run on the Lenovo macOS installation')
    g.oscheck()
    if g.installed_graphics_versions()!={'Common':'0.4.6','Tahoe':'0.4.6'}:
        raise ValueError('This build requires installed Graphics 0.4.6. It does not install or downgrade a package.')
    root=g.root_info().get('VolumeUUID')
    if not root:raise ValueError('Cannot identify running macOS')
    disks=g.discovery()
    if a.restore:
        records=sorted(SAVED.glob('*/state.json'),key=lambda p:p.stat().st_mtime,reverse=True)
        records=[r for r in records if json.loads(r.read_text()).get('root_uuid')==root]
        if not records:raise ValueError('No previous OLED switch for this macOS')
        record=records[0];state=json.loads(record.read_text())
        disks=[d for d in disks if (d.get('DiskUUID') or d.get('VolumeUUID'))==state['partition_uuid']]
        if len(disks)!=1:raise ValueError('Previous EFI partition not found uniquely')
        d=disks[0];source=record.parent/'previous'
        if g.tree(source)!=state['previous_sha256']:raise ValueError('Previous graphics files are corrupt')
        g.confirm('Restore the previous EFI graphics/config? Graphics 0.4.6 stays installed.',None)
    else:
        for i,d in enumerate(disks,1):print(i,d['DeviceIdentifier'],d['YogaDiskModel'],'internal' if d['YogaInternal'] else 'external')
        answer=input('EFI number: ').strip()
        if not answer.isdigit() or not 1<=int(answer)<=len(disks):raise ValueError('Invalid selection')
        d=disks[int(answer)-1]
        g.confirm('Install consolidated OLED fixes on '+d['DeviceIdentifier']+'? Graphics 0.4.6 and your identity stay unchanged.',None)
    uuid=d.get('DiskUUID') or d.get('VolumeUUID')
    if not uuid:raise ValueError('EFI UUID missing')
    target=d['DeviceIdentifier'];mounted=not d.get('MountPoint')
    try:
        if mounted:subprocess.run(['sudo','diskutil','mount',target],check=True)
        fresh=g.pl('diskutil','info','-plist',target)
        if (fresh.get('DiskUUID') or fresh.get('VolumeUUID'))!=uuid:raise ValueError('Partition changed')
        efi=Path(fresh['MountPoint'])/'EFI'
        g.clean_owned_efi_artifacts(efi,uuid)
        if not a.restore:
            SAVED.mkdir(parents=True,exist_ok=True)
            session=Path(tempfile.mkdtemp(prefix=datetime.datetime.now().strftime('%Y%m%d-%H%M%S-'),dir=SAVED))
            previous=session/'previous';g.save_graphics_rollback(efi,previous)
            state=dict(root_uuid=root,partition_uuid=uuid,previous_sha256=g.tree(previous))
            (session/'state.json').write_text(json.dumps(state,indent=2))
            source=session/'staged'
            with tempfile.TemporaryDirectory() as temp:
                temp=Path(temp)/'EFI'
                g.prepare(efi,temp,auxdim=any(e['BundlePath']=='AuxDim.kext' for e in plistlib.loads((efi/'OC/config.plist').read_bytes())['Kernel']['Add']))
                old=plistlib.loads((efi/'OC/config.plist').read_bytes());new=config(old)
                assert new['PlatformInfo']==old['PlatformInfo']
                (temp/'OC/config.plist').write_bytes(plistlib.dumps(new,sort_keys=False))
                g.validate(temp)
                g.save_graphics_rollback(temp,source)
        apply(efi,source)
        print('Done. Reboot manually. No macOS package or sleep-policy setting was changed.')
    finally:
        if mounted:subprocess.run(['diskutil','unmount',target],check=False)

if __name__=='__main__':
    try:main()
    except (ValueError,OSError,KeyError,subprocess.CalledProcessError) as e:
        print('Stopped:',e)
        print('Do not reboot a partial copy. Previous files are in ~/Library/Application Support/YogaGraphics/oled-switches.')
        raise SystemExit(1)
