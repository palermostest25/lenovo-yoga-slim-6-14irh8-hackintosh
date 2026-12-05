#!/usr/bin/env python3
"""Pinned official graphics migration. No writes to disks during preview."""
import argparse
import copy
import datetime
import hashlib
import json
import os
from pathlib import Path
import plistlib
import platform
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

BASE = Path(__file__).resolve().parent
GUID = '7C436110-AB2A-4BBB-A880-FE41995C9F82'
MANIFEST = json.loads((BASE / 'manifest.json').read_text())
MANAGED = ('WhateverXe.kext', 'AMFIAnchor.kext', 'AMFIAnchorInjector.kext')
STATE = Path.home() / 'Library/Application Support/YogaGraphics'


def run(*args):
    return subprocess.check_output(args, stderr=subprocess.STDOUT)


def pl(*args):
    return plistlib.loads(run(*args))


def digest(path):
    h = hashlib.sha256()
    with open(path, 'rb') as f:
        for block in iter(lambda: f.read(1024 * 1024), b''):
            h.update(block)
    return h.hexdigest()


def tree(path):
    path = Path(path)
    if path.is_symlink() or any(p.is_symlink() for p in path.rglob('*')):
        raise ValueError('Symlinks are not allowed in an EFI or payload')
    return {str(p.relative_to(path)): digest(p) for p in sorted(path.rglob('*')) if p.is_file()}


def confirm(message, expected):
    if input(message + '\nType ' + expected + ': ').strip() != expected:
        raise ValueError('Cancelled')


def fetch(url, sha, dest):
    if not url.startswith('https://') or not re.fullmatch('[0-9a-f]{64}', sha):
        raise ValueError('Unpinned download')
    with urllib.request.urlopen(url, timeout=90) as source, open(dest, 'wb') as out:
        if not source.geturl().startswith('https://'):
            raise ValueError('Insecure redirect')
        shutil.copyfileobj(source, out)
    if digest(dest) != sha:
        dest.unlink()
        raise ValueError('Download checksum mismatch')


def extract(archive, destination):
    with zipfile.ZipFile(archive) as z:
        for i in z.infolist():
            p = Path(i.filename)
            if p.is_absolute() or '..' in p.parts or ((i.external_attr >> 16) & 0o170000) == 0o120000:
                raise ValueError('Unsafe ZIP member')
        if sum(i.file_size for i in z.infolist()) > 100 * 1024 * 1024:
            raise ValueError('Unexpected ZIP size')
        z.extractall(destination)


def transform(original, auxdim=False):
    p = copy.deepcopy(original)
    entries = p['Kernel']['Add']
    paths = [e['BundlePath'] for e in entries]
    if len(set(paths)) != len(paths):
        raise ValueError('Duplicate Kernel/Add paths')
    if paths.count('Lilu.kext') != 1 or not entries[paths.index('Lilu.kext')]['Enabled']:
        raise ValueError('Enabled Lilu required')
    if paths.index('Lilu.kext') != 0:
        raise ValueError('Lilu must be first; review nonstandard load order manually')
    bad = ('WhateverGreen.kext', 'NootedGreen.kext')
    if any(e['Enabled'] and e['BundlePath'] in bad for e in entries):
        raise ValueError('Competing graphics stack enabled')
    if any(e['Enabled'] and 'AMFI' in e['BundlePath'] and e['BundlePath'] not in
           ('AMFIPass.kext', 'AMFIAnchor.kext', 'AMFIAnchorInjector.kext') for e in entries):
        raise ValueError('Unknown AMFI injector; review manually')
    for e in entries:
        if e['BundlePath'] == 'AMFIPass.kext':
            e['Enabled'] = False
        if e['BundlePath'] == 'AuxDim.kext':
            e['Enabled'] = auxdim
    entries[:] = [e for e in entries if e['BundlePath'] not in MANAGED]
    def entry(name, executable):
        return dict(Arch='x86_64', BundlePath=name, Comment='Official graphics preview', Enabled=True,
                    ExecutablePath=executable, PlistPath='Contents/Info.plist', MinKernel='20.0.0', MaxKernel='25.99.99')
    entries[1:1] = [entry('AMFIAnchor.kext', 'Contents/MacOS/AMFIAnchor'), entry('AMFIAnchorInjector.kext', '')]
    wex = entry('WhateverXe.kext', 'Contents/MacOS/WhateverXe')
    # Preserve the order of every unrelated entry; WEX must precede AuxDim.
    pos = next((i for i, e in enumerate(entries) if e['BundlePath'] == 'AuxDim.kext'), len(entries))
    entries.insert(pos, wex)
    nv = p['NVRAM']['Add'][GUID]
    args = nv['boot-args'].split()
    if any(a.startswith(('amfi=', 'amfi_get_out_of_my_way', 'ipc_control_port_options=')) for a in args):
        raise ValueError('Remove conflicting AMFI overrides manually before migration')
    remove = {'-wex-edp-keep', '-wex-edp-softsleep', '-auxdimctl', '-amfipassbeta'}
    args = [a for a in args if a not in remove]
    for arg in ['-allow3d', '-disablegfxfirmware'] + (['-auxdimctl'] if auxdim else []):
        if arg not in args:
            args.append(arg)
    if auxdim and not any(e['BundlePath'] == 'AuxDim.kext' for e in entries):
        raise ValueError('AuxDim not present in original EFI')
    nv['boot-args'] = ' '.join(args)
    nv['csr-active-config'] = bytes.fromhex('03080000')
    if p['UEFI']['Output']['Resolution'] != 'Max':
        raise ValueError('Set UEFI/Output/Resolution to Max before migration')
    # All non-graphics security settings must already suit the baseline.
    if p['Misc']['Security']['SecureBootModel'] != 'Disabled':
        raise ValueError('SecureBootModel must already be Disabled; review baseline manually')
    return p


def validate(efi, validator=None):
    config = efi / 'OC/config.plist'
    p = plistlib.loads(config.read_bytes())
    identifiers = {}
    enabled = [e for e in p['Kernel']['Add'] if e['Enabled']]
    for e in enabled:
        bundle = efi / 'OC/Kexts' / e['BundlePath']
        for field in ('BundlePath', 'ExecutablePath', 'PlistPath'):
            v = e[field]
            if Path(v).is_absolute() or '..' in Path(v).parts:
                raise ValueError('Unsafe kext path')
        info = plistlib.loads((bundle / e['PlistPath']).read_bytes())
        if e['ExecutablePath'] and not (bundle / e['ExecutablePath']).is_file():
            raise ValueError('Missing executable: ' + e['BundlePath'])
        ident = info['CFBundleIdentifier']
        if ident in identifiers:
            raise ValueError('Duplicate enabled bundle identifier: ' + ident)
        identifiers[ident] = info.get('CFBundleVersion', '')
    for e in enabled:
        info = plistlib.loads((efi / 'OC/Kexts' / e['BundlePath'] / e['PlistPath']).read_bytes())
        for dep in info.get('OSBundleLibraries', {}):
            if not dep.startswith('com.apple.') and dep not in identifiers:
                raise ValueError('Missing dependency: ' + dep)
    lilu = identifiers.get('as.vit9696.Lilu', '0')
    if tuple(int(n) for n in lilu.split('.')) < (1, 7, 2):
        raise ValueError('Lilu 1.7.2+ required')
    if platform.system() == 'Darwin':
        run('/usr/bin/plutil', '-lint', str(config))
    if validator:
        run(str(Path(validator).resolve()), str(config))
    return p


def prepare(source, destination, auxdim=False, validator=None):
    if source.resolve() == destination.resolve() or source.resolve() in destination.resolve().parents:
        raise ValueError('Stage must be outside source EFI')
    if destination.exists():
        raise ValueError('Stage already exists')
    validate(source)
    original = plistlib.loads((source / 'OC/config.plist').read_bytes())
    if auxdim and b'-auxdimctl' not in (source / 'OC/Kexts/AuxDim.kext/Contents/MacOS/AuxDim').read_bytes():
        raise ValueError('AuxDim option requires the baseline legacy -auxdimctl binary; newer backends need separate review')
    tree(source)
    shutil.copytree(source, destination)
    payload = BASE / 'payload'
    expected = json.loads((BASE / 'payload-sha256.json').read_text())
    if tree(payload) != expected:
        raise ValueError('Payload integrity failed')
    for name in MANAGED:
        d = destination / 'OC/Kexts' / name
        if d.exists():
            shutil.rmtree(d)
        shutil.copytree(payload / name, d)
    p = transform(original, auxdim)
    (destination / 'OC/config.plist').write_bytes(plistlib.dumps(p, sort_keys=False))
    validate(destination, validator)
    if p['PlatformInfo'] != original['PlatformInfo']:
        raise ValueError('Identity changed')
    return p


def discovery():
    result = []
    disks = pl('/usr/sbin/diskutil', 'list', '-plist', 'physical')
    for d in disks['AllDisksAndPartitions']:
        disk = pl('/usr/sbin/diskutil', 'info', '-plist', d['DeviceIdentifier'])
        for part in d.get('Partitions', []):
            if part.get('Content') == 'EFI':
                info = pl('/usr/sbin/diskutil', 'info', '-plist', part['DeviceIdentifier'])
                info['YogaDiskModel'] = disk.get('MediaName', 'unknown')
                info['YogaInternal'] = disk.get('Internal', False)
                info['YogaDiskSize'] = disk.get('TotalSize', disk.get('Size', 0))
                result.append(info)
    return result


def root_info():
    return pl('/usr/sbin/diskutil', 'info', '-plist', '/')


def oscheck():
    v = run('/usr/bin/sw_vers', '-productVersion').decode().strip()
    if tuple(int(n) for n in v.split('.')[:2]) < (26, 7) or not v.startswith('26.'):
        raise ValueError('This preview supports only Tahoe 26.7+ (Darwin 25)')
    if platform.machine() != 'x86_64' or platform.release().split('.')[0] != '25':
        raise ValueError('Intel Darwin 25 required')
    print('Running macOS', v, run('/usr/bin/sw_vers', '-buildVersion').decode().strip())
    print('CPU:', run('/usr/sbin/sysctl', '-n', 'machdep.cpu.brand_string').decode().strip())
    print('Running EFI cannot be inferred reliably. Select the test EFI explicitly using the boot picker.')


def status():
    oscheck()
    loaded = run('/usr/bin/kmutil', 'showloaded').decode(errors='replace')
    for line in loaded.splitlines():
        if any(k in line for k in ('WhateverXe', 'AuxDim', 'AMFIAnchor', 'AMFIPass', 'Lilu')):
            print(line)
    for receipt in ('Common', 'Tahoe'):
        r = subprocess.run(['/usr/sbin/pkgutil', '--pkg-info', 'org.b00t0x.WhateverXe.' + receipt], capture_output=True, text=True)
        print(r.stdout if r.returncode == 0 else 'No ' + receipt + ' Graphics receipt')
    print('Profile: official preview; fallback unavailable. Active EFI/profile must be confirmed manually.')


def install_efi(args):
    oscheck()
    disks = discovery()
    for d in disks:
        mount = d.get('MountPoint')
        contents = ', '.join(p.name for p in (Path(mount) / 'EFI').iterdir()) if mount and (Path(mount) / 'EFI').is_dir() else '(unmounted or empty)'
        print(d['DeviceIdentifier'], d['YogaDiskModel'], d['YogaDiskSize'],
              'INTERNAL' if d['YogaInternal'] else 'EXTERNAL', 'EFI contents:', contents)
    target = input('Type the test EFI device identifier shown above: ').strip()
    d = next((d for d in disks if d['DeviceIdentifier'] == target), None)
    if not d:
        raise ValueError('Unknown selection')
    print('Plan: official 0.8.7; AMFIAnchor 0.1.2 + injector; disable AMFIPass Mod; SIP 03080000;')
    print('remove custom keep/softsleep; AuxDim', 'enabled' if args.auxdim else 'disabled', '; preserve identity and unrelated files.')
    print('Phase 2 after reboot installs Graphics 0.4.6 on the explicitly confirmed running test OS.')
    if args.dry_run:
        if d.get('MountPoint'):
            with tempfile.TemporaryDirectory() as t:
                prepare(Path(d['MountPoint']) / 'EFI', Path(t) / 'EFI', args.auxdim, args.ocvalidate)
            print('Stage validation passed; no EFI writes or mounting performed.')
        else:
            print('No mount performed. Mount selected EFI manually and repeat preview to validate its config.')
        return
    if d['YogaInternal']:
        raise ValueError('First preview requires external test EFI. Internal installation is intentionally unsupported.')
    root = root_info()
    root_uuid = root.get('VolumeUUID')
    part_uuid = d.get('DiskUUID') or d.get('VolumeUUID')
    if not root_uuid or not part_uuid:
        raise ValueError('Stable root/partition UUID unavailable')
    confirm('Confirm the currently booted macOS is your isolated test OS. Its volume name is ' + root.get('VolumeName', '?'), 'TEST ROOT')
    confirm('Confirm independent known-good OS/EFI is bootable and the selected external EFI is ' + target, target)
    mounted = not d.get('MountPoint')
    try:
        if mounted:
            subprocess.run(['sudo', '/usr/sbin/diskutil', 'mount', target], check=True)
        fresh = pl('/usr/sbin/diskutil', 'info', '-plist', target)
        if (fresh.get('DiskUUID') or fresh.get('VolumeUUID')) != part_uuid:
            raise ValueError('Selected partition changed')
        efi = Path(fresh['MountPoint']) / 'EFI'
        if not (efi / 'OC/config.plist').is_file():
            raise ValueError('Existing OpenCore EFI required')
        original = plistlib.loads((efi / 'OC/config.plist').read_bytes())
        generic = original['PlatformInfo']['Generic']
        if 'REPLACE_' in str(generic) or generic.get('SystemUUID') == '00000000-0000-0000-0000-000000000000' or not any(generic.get('ROM', b'')):
            raise ValueError('Placeholder identity: personalize test EFI before installation')
        STATE.mkdir(parents=True, exist_ok=True, mode=0o700)
        session = Path(tempfile.mkdtemp(prefix='migration-', dir=STATE))
        before = tree(efi)
        stage = session / 'staged-EFI'
        prepare(efi, stage, args.auxdim, args.ocvalidate)
        if tree(efi) != before:
            raise ValueError('EFI changed during staging')
        backup = session / 'backup-EFI'
        shutil.copytree(efi, backup)
        if tree(backup) != before:
            raise ValueError('Backup verification failed')
        old = {e['BundlePath']: e['Enabled'] for e in original['Kernel']['Add']}
        state = dict(phase='backed-up', root_uuid=root_uuid, partition_uuid=part_uuid,
                     profile='official', version=MANIFEST['version'], backup_sha256=before,
                     old_enabled=old, old_sip=original['NVRAM']['Add'][GUID]['csr-active-config'].hex(),
                     staged_sha256=tree(stage), graphics=MANIFEST['graphics'])
        record = session / 'state.json'
        record.write_text(json.dumps(state, indent=2))
        # Files are copied beside their destination and verified before rename. Config goes last.
        # FAT is not atomic: retain independent boot media and this complete verified backup.
        state['phase'] = 'copying'
        record.write_text(json.dumps(state, indent=2))
        for name in MANAGED:
            dest = efi / 'OC/Kexts' / name
            tmp = dest.with_name(name + '.yoga-new')
            if tmp.exists():
                raise ValueError('Interrupted copy found; recover before retrying')
            shutil.copytree(stage / 'OC/Kexts' / name, tmp)
            if tree(tmp) != tree(stage / 'OC/Kexts' / name):
                raise ValueError('Copy verification failed')
            if dest.exists():
                shutil.rmtree(dest)
            tmp.rename(dest)
        config_tmp = efi / 'OC/config.yoga-new'
        shutil.copy2(stage / 'OC/config.plist', config_tmp)
        if digest(config_tmp) != digest(stage / 'OC/config.plist'):
            raise ValueError('Config copy verification failed')
        config_tmp.replace(efi / 'OC/config.plist')
        for name in MANAGED:
            if tree(efi / 'OC/Kexts' / name) != tree(stage / 'OC/Kexts' / name):
                raise ValueError('Installed kext verification failed')
        validate(efi, args.ocvalidate)
        state['phase'] = 'efi-installed-reboot-required'
        record.write_text(json.dumps(state, indent=2))
        print('EFI verified. Backup/state:', session)
        print('Reboot manually, explicitly choose this external EFI and test OS. Then run phase 2.')
    finally:
        if mounted:
            subprocess.run(['diskutil', 'unmount', target], check=False)


def package(args):
    oscheck()
    records = sorted(STATE.glob('migration-*/state.json'))
    for i, r in enumerate(records):
        d = json.loads(r.read_text())
        print(i, r.parent.name, d['phase'])
    idx = int(input('Select migration number: '))
    if idx < 0 or idx >= len(records):
        raise ValueError('Invalid migration')
    record = records[idx]
    state = json.loads(record.read_text())
    if state['phase'] not in ('efi-installed-reboot-required', 'package-failed', 'package-installed-reboot-required'):
        raise ValueError('EFI phase incomplete; recover first')
    if state['version'] != MANIFEST['version'] or state['graphics'] != MANIFEST['graphics']:
        raise ValueError('Use the exact release that prepared this migration')
    if root_info().get('VolumeUUID') != state['root_uuid']:
        raise ValueError('Running OS differs from explicitly selected test OS')
    loaded = run('/usr/bin/kmutil', 'showloaded').decode(errors='replace')
    if not re.search(r'WhateverXe\s+\(0\.8\.7\)', loaded) or not re.search(r'AMFIAnchor\s+\(0\.1\.2\)', loaded) or 'AMFIPass' in loaded:
        raise ValueError('Boot official 0.8.7 and AMFIAnchor 0.1.2 without AMFIPass first')
    registry = run('/usr/sbin/ioreg', '-r', '-c', 'AMFIAnchor', '-l').decode(errors='replace')
    if not re.search(r'"InstallStatus"\s*=\s*1', registry) or 'LoadedAnchors' not in registry or 'b00t0x' not in registry:
        raise ValueError('AMFIAnchor registration not confirmed')
    nv = pl('/usr/sbin/nvram', '-x', '-p')
    if nv.get('csr-active-config') != bytes.fromhex('03080000'):
        raise ValueError('Effective SIP differs from required 03080000; review booted EFI/NVRAM')
    bootargs = run('/usr/sbin/sysctl', '-n', 'kern.bootargs').decode().split()
    if any(a in bootargs for a in ('-wex-edp-keep', '-wex-edp-softsleep')) or any(a not in bootargs for a in ('-allow3d', '-disablegfxfirmware')):
        raise ValueError('Effective boot arguments do not match official profile')
    print('Will install pinned Graphics 0.4.6 to the currently running isolated test OS; no EFI rollback can undo it.')
    if args.dry_run:
        print('Prerequisites passed. No downloads or installation.')
        return
    confirm('Current root is the intended test installation. Previous System/root Xe patches have been restored and independent recovery is ready.', 'INSTALL TEST ROOT')
    cache = STATE / 'downloads'
    cache.mkdir(exist_ok=True)
    dest = cache / 'WhateverXe-Graphics-0.4.6.pkg'
    fetch(MANIFEST['graphics']['url'], MANIFEST['graphics']['sha256'], dest)
    state['phase'] = 'package-failed'
    record.write_text(json.dumps(state, indent=2))
    subprocess.run(['sudo', '/usr/sbin/installer', '-pkg', str(dest), '-target', '/'], check=True)
    state['phase'] = 'package-installed-reboot-required'
    record.write_text(json.dumps(state, indent=2))
    print('Package installer succeeded. Reboot manually; run diagnostics and hardware tests. Not hardware-verified.')


def check_updates():
    req = urllib.request.Request(MANIFEST['updates'], headers={'Accept': 'application/vnd.github+json'})
    with urllib.request.urlopen(req, timeout=30) as r:
        releases = json.load(r)
    for r in releases:
        if r['draft']:
            continue
        if MANIFEST['channel'] == 'stable' and r['prerelease']:
            continue
        if any(a['name'] == 'compatible-manifest.json' for a in r['assets']):
            print(r['tag_name'], r['html_url'], '(download and review compatible manifest; no automatic installation)')
    print('Installed tool release:', MANIFEST['version'], MANIFEST['channel'])
    print('Keep the same profile. This preview never installs a latest upstream build or promotes stable automatically.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', nargs='?', choices=('status', 'efi', 'package', 'check', 'stage'))
    parser.add_argument('--dry-run', action='store_true')
    parser.add_argument('--auxdim', action='store_true', help='Only after testing official brightness; retains existing AuxDim')
    parser.add_argument('--ocvalidate', help='Path to matching OpenCore ocvalidate (recommended)')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    if args.action == 'stage':
        if not args.source or not args.output:
            parser.error('stage needs --source EFI --output NEW-EFI')
        if args.dry_run:
            with tempfile.TemporaryDirectory() as t:
                prepare(args.source, Path(t) / 'EFI', args.auxdim, args.ocvalidate)
        else:
            prepare(args.source, args.output, args.auxdim, args.ocvalidate)
        print('Staged official overlay validated; no disk or package installation performed.')
        return
    if args.action == 'check':
        check_updates()
        return
    if platform.system() != 'Darwin':
        raise ValueError('Disk/package actions require macOS; use stage for offline validation')
    if not args.action:
        status()
        print('1 Preview EFI changes (no writes)\n2 Install official EFI (phase 1)\n3 Install Graphics after reboot (phase 2)\n4 Check compatible releases\n5 Exit')
        choice = input('Choose [1]: ').strip() or '1'
        args.action = {'1': 'efi', '2': 'efi', '3': 'package', '4': 'check', '5': 'status'}.get(choice)
        args.dry_run = choice == '1'
        if not args.action:
            raise ValueError('Invalid choice')
    {'status': status, 'efi': lambda: install_efi(args), 'package': lambda: package(args), 'check': check_updates}[args.action]()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        # Do not echo subprocess output or config values containing identifiers.
        print('STOP:', str(error) if not isinstance(error, subprocess.CalledProcessError) else 'System command failed; inspect local system logs.', file=sys.stderr)
        print('If EFI copying started, boot independent recovery EFI. Verified backups/state are in ~/Library/Application Support/YogaGraphics. See README-FIRST.md.', file=sys.stderr)
        sys.exit(1)
