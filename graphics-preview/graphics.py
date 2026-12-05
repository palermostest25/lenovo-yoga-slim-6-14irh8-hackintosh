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


def metadata_file(path):
    # Finder metadata is not OpenCore input. Do not ignore arbitrary ._* files.
    if path.name == '.DS_Store':
        return True
    if path.name.startswith('._') and path.is_file():
        with path.open('rb') as f:
            return f.read(4) == bytes.fromhex('00051607')
    return False


def tree(path):
    path = Path(path)
    if not path.is_dir():
        raise ValueError('Expected directory missing: ' + path.name)
    if path.is_symlink() or any(p.is_symlink() for p in path.rglob('*')):
        raise ValueError('Symlinks are not allowed in an EFI or payload')
    return {str(p.relative_to(path)): digest(p) for p in sorted(path.rglob('*'))
            if p.is_file() and not metadata_file(p)}


def saved_tree(path, expected):
    # Older releases recorded Finder sidecars. Only normalize ones still verifiably metadata.
    return {k: v for k, v in expected.items() if not metadata_file(path / k)}


def copy_plain(source, destination):
    # copy2/copystat transfers quarantine/resource xattrs to FAT as AppleDouble files.
    # EFI needs data streams only; never transfer those xattrs, including directory attrs.
    tree(source)
    if destination.exists():
        raise ValueError('Copy destination already exists: ' + destination.name)
    destination.mkdir()
    for p in sorted(source.iterdir()):
        if metadata_file(p):
            continue
        if p.is_dir():
            copy_plain(p, destination / p.name)
        else:
            with p.open('rb') as source_file, (destination / p.name).open('wb') as dest_file:
                shutil.copyfileobj(source_file, dest_file)


def verify_copy(source, destination):
    wanted, actual = tree(source), tree(destination)
    if actual != wanted:
        missing = len(wanted.keys() - actual.keys())
        extra = len(actual.keys() - wanted.keys())
        changed = sum(actual[k] != wanted[k] for k in actual.keys() & wanted.keys())
        raise ValueError(f'Copy verification failed: missing={missing}, extra={extra}, changed={changed}. No integrity check was bypassed.')


def confirm(message, expected):
    if input(message + '\nContinue? [y/N]: ').strip().lower() not in ('y', 'yes'):
        raise ValueError('Cancelled')


def fetch(url, sha, dest):
    if not url.startswith('https://') or not re.fullmatch('[0-9a-f]{64}', sha):
        raise ValueError('Unpinned download')
    dest = Path(dest)
    if dest.is_file() and digest(dest) == sha:
        print('Using downloaded', dest.name, flush=True)
        return
    partial = dest.with_name(dest.name + '.download')
    print('Downloading ' + dest.name + '...', flush=True)
    try:
        subprocess.run([
            '/usr/bin/curl', '--fail', '--location', '--proto', '=https', '--proto-redir', '=https',
            '--connect-timeout', '20', '--speed-limit', '1024', '--speed-time', '45',
            '--max-time', '600', '--retry', '2', '--retry-delay', '2', '--progress-bar',
            '--output', str(partial), url], check=True)
    except subprocess.CalledProcessError as error:
        raise ValueError('Download stalled or failed. No package was installed; run again to retry.') from error
    if digest(partial) != sha:
        partial.unlink()
        raise ValueError('Download incomplete or changed; please retry')
    partial.replace(dest)
    print('Download complete.', flush=True)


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
    for index, d in enumerate(disks, 1):
        mount = d.get('MountPoint')
        contents = ', '.join(p.name for p in (Path(mount) / 'EFI').iterdir()) if mount and (Path(mount) / 'EFI').is_dir() else '(unmounted or empty)'
        print(str(index) + ')', d['DeviceIdentifier'], d['YogaDiskModel'], d['YogaDiskSize'],
              'INTERNAL' if d['YogaInternal'] else 'EXTERNAL', 'EFI contents:', contents)
    target = input('Choose EFI number (or disk identifier): ').strip()
    if target.isdigit() and 1 <= int(target) <= len(disks):
        target = disks[int(target) - 1]['DeviceIdentifier']
    d = next((d for d in disks if d['DeviceIdentifier'] == target), None)
    if not d:
        raise ValueError('Unknown selection')
    print('Official WhateverXe 0.8.7 + Graphics 0.4.6. Your identity and unrelated EFI settings are preserved.')
    if args.dry_run:
        if d.get('MountPoint'):
            with tempfile.TemporaryDirectory() as t:
                prepare(Path(d['MountPoint']) / 'EFI', Path(t) / 'EFI', args.auxdim, args.ocvalidate)
            print('Stage validation passed; no EFI writes or mounting performed.')
        else:
            print('No mount performed. Mount selected EFI manually and repeat preview to validate its config.')
        return
    root = root_info()
    root_uuid = root.get('VolumeUUID')
    part_uuid = d.get('DiskUUID') or d.get('VolumeUUID')
    if not root_uuid or not part_uuid:
        raise ValueError('Cannot identify the selected OS or EFI')
    confirm('Install official graphics on the running macOS volume ' + root.get('VolumeName', '?') +
            ' using EFI ' + target + '? A backup and rollback package will be saved automatically.', None)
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
        clean_owned_efi_artifacts(efi, part_uuid)
        prior = latest_record(root_uuid, part_uuid)
        if prior and json.loads(prior.read_text())['phase'] == 'copying':
            print('Restoring the interrupted attempt before continuing...')
            recovery_args = copy.copy(args)
            recovery_args.record = prior
            recovery_args.confirmed = True
            revert(recovery_args)
            # Revert leaves our already-mounted partition mounted.
            fresh = pl('/usr/sbin/diskutil', 'info', '-plist', target)
            efi = Path(fresh['MountPoint']) / 'EFI'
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
        save_graphics_rollback(efi, backup)
        rollback_pkg = cache_rollback(backup)
        old = {e['BundlePath']: e['Enabled'] for e in original['Kernel']['Add']}
        state = dict(phase='backed-up', root_uuid=root_uuid, partition_uuid=part_uuid,
                     profile='official', version=MANIFEST['version'], backup_scope='graphics-only', backup_sha256=tree(backup),
                     old_enabled=old, old_sip=original['NVRAM']['Add'][GUID]['csr-active-config'].hex(),
                     staged_sha256=tree(stage), graphics=MANIFEST['graphics'],
                     rollback=MANIFEST['rollback'], rollback_pkg=str(rollback_pkg),
                     os_build=run('/usr/bin/sw_vers', '-buildVersion').decode().strip())
        record = session / 'state.json'
        record.write_text(json.dumps(state, indent=2))
        # Files are copied beside their destination and verified before rename. Config goes last.
        # FAT is not atomic: retain independent boot media and this complete verified backup.
        required = sum(((p.stat().st_size + 65535) // 65536) * 65536 for name in MANAGED for p in (stage / 'OC/Kexts' / name).rglob('*') if p.is_file()) + 524288
        if shutil.disk_usage(efi).free < required:
            raise ValueError('EFI still has insufficient free space for the graphics overlay after removing installer leftovers')
        state['phase'] = 'copying'
        record.write_text(json.dumps(state, indent=2))
        # Prepare and verify ALL managed directories + config before changing any active path.
        # Rollback files stay on macOS storage; never retain duplicate OC trees on EFI.
        pending = []
        for name in MANAGED:
            dest = efi / 'OC/Kexts' / name
            tmp = dest.with_name(name + '.yoga-new')
            if tmp.exists():
                shutil.copytree(tmp, session / (name + '.interrupted'))
                shutil.rmtree(tmp)
            copy_plain(stage / 'OC/Kexts' / name, tmp)
            verify_copy(stage / 'OC/Kexts' / name, tmp)
            pending.append((dest, tmp))
        config_tmp = efi / 'OC/config.yoga-new'
        shutil.copyfile(stage / 'OC/config.plist', config_tmp)
        if digest(config_tmp) != digest(stage / 'OC/config.plist'):
            raise ValueError('Config copy verification failed; no active paths changed')
        for dest, tmp in pending:
            if dest.exists():
                shutil.rmtree(dest)
            tmp.rename(dest)
        config_tmp.replace(efi / 'OC/config.plist')
        for name in MANAGED:
            verify_copy(stage / 'OC/Kexts' / name, efi / 'OC/Kexts' / name)
        validate(efi, args.ocvalidate)
        state['phase'] = 'efi-installed-reboot-required'
        record.write_text(json.dumps(state, indent=2))
        shutil.rmtree(stage)
        print('EFI updated. Original graphics settings saved on macOS storage.')
        print('Reboot manually, explicitly choose the selected EFI and OS. Then run phase 2.')
    finally:
        if mounted:
            subprocess.run(['diskutil', 'unmount', target], check=False)


def package(args):
    oscheck()
    record = choose_record(args)
    state = json.loads(record.read_text())
    if state['phase'] not in ('efi-installed-reboot-required', 'package-failed', 'package-installed-reboot-required'):
        raise ValueError('EFI phase incomplete; recover first')
    if state['graphics'] != MANIFEST['graphics']:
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
    print('Will install pinned Graphics 0.4.6 to the explicitly confirmed running OS; no EFI rollback can undo it.')
    if args.dry_run:
        print('Prerequisites passed. No downloads or installation.')
        return
    confirm('Install Graphics 0.4.6 on this macOS installation now?', None)
    cache = STATE / 'downloads'
    cache.mkdir(exist_ok=True)
    dest = cache / 'WhateverXe-Graphics-0.4.6.pkg'
    fetch(MANIFEST['graphics']['url'], MANIFEST['graphics']['sha256'], dest)
    print('Starting the macOS package installer. Enter your administrator password if asked.', flush=True)
    state['package_touched'] = True
    state['phase'] = 'package-failed'
    record.write_text(json.dumps(state, indent=2))
    subprocess.run(['sudo', '/usr/sbin/installer', '-pkg', str(dest), '-target', '/', '-verboseR'], check=True)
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


# Exact paths installed by Graphics 0.4.x; never traverse unrelated kexts.
GRAPHICS_PATHS = tuple('/Library/Extensions/' + n + '.kext' for n in
                       ('AppleIntelTGLCompat', 'AppleIntelTGLGraphics', 'AppleIntelTGLGraphicsFramebuffer')) + tuple(
    '/Library/GPUBundles/' + n + '.bundle' for n in
    ('AppleIntelTGLGraphicsGLDriver', 'AppleIntelTGLGraphicsMTLDriver', 'AppleIntelTGLGraphicsVADriver', 'XeCompilerAdapter', 'XeMetalCompiler')) + ('/Library/GPUBundles/XeOpenCL',)


def baseline_check(efi):
    required = {
        'WhateverXe': '35c4d4a7dfa3005cf1cbc901661b780d6ee1f6fa80cb5bd6592a8545b1310322',
        'AMFIPass': '2d36aeca1740b258e6bb0b66844b5bfb59a0edb7cdd9ef78206689e5d223d8dc'}
    for name, sha in required.items():
        if digest(efi / f'OC/Kexts/{name}.kext/Contents/MacOS/{name}') != sha:
            raise ValueError('Automatic package revert supports only the known custom 0.7.0 / AMFIPass Mod baseline')
    p = plistlib.loads((efi / 'OC/config.plist').read_bytes())
    enabled = {e['BundlePath'] for e in p['Kernel']['Add'] if e['Enabled']}
    if not {'WhateverXe.kext', 'AMFIPass.kext'} <= enabled or any(n in enabled for n in MANAGED[1:]):
        raise ValueError('Baseline security configuration differs')


def cache_rollback(efi):
    baseline_check(efi)
    for name in ('Common', 'Tahoe'):
        receipt = pl('/usr/sbin/pkgutil', '--pkg-info-plist', 'org.b00t0x.WhateverXe.' + name)
        if receipt.get('pkg-version') != '0.4.0':
            raise ValueError('Prepare rollback requires installed Graphics 0.4.0 Common and Tahoe receipts')
    for name in ('AppleIntelTGLGraphics', 'AppleIntelTGLGraphicsFramebuffer'):
        if Path('/System/Library/Extensions/' + name + '.kext').exists():
            raise ValueError('Legacy System patch detected; automatic rollback unsupported')
    cache = STATE / 'downloads'
    cache.mkdir(parents=True, exist_ok=True)
    dest = cache / 'WhateverXe-Graphics-0.4.0.pkg'
    old = MANIFEST['rollback']
    if not dest.exists() or digest(dest) != old['sha256']:
        fetch(old['url'], old['sha256'], dest)
    print('Offline rollback package verified and cached before EFI modification.')
    return dest


def restore_stage(current, backup, output, expected):
    if not expected or tree(backup) != saved_tree(backup, expected):
        raise ValueError('Original complete EFI backup is missing or corrupt')
    baseline_check(backup)
    if output.exists() or current.resolve() in output.resolve().parents:
        raise ValueError('Restore stage must be new and outside live EFI')
    tree(current)
    shutil.copytree(current, output)
    # Restore the original OpenCore tree as a unit; keep all other EFI vendors current.
    # A complete copy of the pre-revert EFI is retained separately before any mutation.
    if (backup / 'OC/OpenCore.efi').exists():
        shutil.rmtree(output / 'OC')
        shutil.copytree(backup / 'OC', output / 'OC')
    else:
        restore_graphics_in_place(output, backup, expected)
    boot = output / 'BOOT'
    if (backup / 'BOOT').exists():
        if boot.exists():
            shutil.rmtree(boot)
        shutil.copytree(backup / 'BOOT', boot)
    validate(output)


def reinstall_original_pkg(pkg):
    if digest(pkg) != MANIFEST['rollback']['sha256']:
        raise ValueError('Cached rollback package integrity failure')
    # Match the reviewed upstream uninstall file scope, without fetching/executing a shell script.
    # The original pkg's own postinstall rebuilds AuxKC; do not rebuild an intermediate empty stack.
    for name in GRAPHICS_PATHS:
        subprocess.run(['sudo', '/bin/rm', '-rf', '--', name], check=True)
    for component in ('Common', 'BigSur', 'Monterey', 'Ventura', 'Sonoma', 'Sequoia', 'Tahoe', 'AutoGraphics'):
        ident = 'org.b00t0x.WhateverXe.' + component
        if subprocess.run(['/usr/sbin/pkgutil', '--pkg-info', ident], capture_output=True).returncode == 0:
            subprocess.run(['sudo', '/usr/sbin/pkgutil', '--forget', ident], check=True)
    subprocess.run(['sudo', '/usr/sbin/installer', '-pkg', str(pkg), '-target', '/'], check=True)
    for name in ('Common', 'Tahoe'):
        if pl('/usr/sbin/pkgutil', '--pkg-info-plist', 'org.b00t0x.WhateverXe.' + name).get('pkg-version') != '0.4.0':
            raise ValueError('Original package receipt verification failed; do not reboot')


def installed_graphics_versions():
    versions = {}
    for component in ('Common', 'Tahoe'):
        try:
            info = pl('/usr/sbin/pkgutil', '--pkg-info-plist', 'org.b00t0x.WhateverXe.' + component)
            version = info.get('pkg-version')
            if version:
                versions[component] = version
        except (OSError, subprocess.CalledProcessError):
            pass
    return versions


def revert(args):
    oscheck()
    record = choose_record(args)
    state = json.loads(record.read_text())
    if root_info().get('VolumeUUID') != state['root_uuid']:
        raise ValueError('Boot the same macOS installation used by this migration; refusing another root')
    if state.get('os_build') and state['os_build'] != run('/usr/bin/sw_vers', '-buildVersion').decode().strip():
        raise ValueError('macOS build changed; automatic package downgrade needs separate review')
    backup = record.parent / 'backup-EFI'
    if not state.get('backup_sha256') or tree(backup) != saved_tree(backup, state['backup_sha256']):
        raise ValueError('Missing/corrupt original EFI backup')
    baseline_check(backup)
    # Version 1 did not cache the rollback pkg. It can still revert a verified baseline,
    # but must fetch the pinned original before touching anything (network required once).
    installed_versions = installed_graphics_versions()
    receipt_changed = any(v != MANIFEST['rollback']['version'] for v in installed_versions.values())
    pkg_changed = receipt_changed or state.get('package_touched', False) or state['phase'] in (
        'package-failed', 'package-installed-reboot-required', 'reverting-package', 'original-package-restored')
    pkg = STATE / 'downloads/WhateverXe-Graphics-0.4.0.pkg'
    if state.get('rollback') and state['rollback'] != MANIFEST['rollback']:
        raise ValueError('Rollback package matrix differs')
    matches = [d for d in discovery() if (d.get('DiskUUID') or d.get('VolumeUUID')) == state['partition_uuid']]
    if len(matches) != 1:
        raise ValueError('Original EFI partition UUID not uniquely found; no disk guessing')
    d = matches[0]
    print('Restore previous graphics on', d['DeviceIdentifier'], '; other EFI files stay in place.')
    print('Graphics 0.4.0 will be reinstalled with AuxKC rebuild.' if pkg_changed else 'Graphics package was not attempted; EFI-only restore.')
    print('Original config, identity and graphics settings will return.')
    if args.dry_run:
        if pkg_changed and (not pkg.exists() or digest(pkg) != MANIFEST['rollback']['sha256']):
            print('Original package must be downloaded and verified before writes.')
        print('Backup and target verified. No mounting, download or restore performed.')
        return
    if not getattr(args, 'confirmed', False):
        confirm('Restore the previous graphics setup on this macOS installation?', None)
    if pkg_changed and (not pkg.exists() or digest(pkg) != MANIFEST['rollback']['sha256']):
        pkg.parent.mkdir(parents=True, exist_ok=True)
        fetch(MANIFEST['rollback']['url'], MANIFEST['rollback']['sha256'], pkg)
    mounted = not d.get('MountPoint')
    target = d['DeviceIdentifier']
    try:
        if mounted:
            subprocess.run(['sudo', '/usr/sbin/diskutil', 'mount', target], check=True)
        fresh = pl('/usr/sbin/diskutil', 'info', '-plist', target)
        if (fresh.get('DiskUUID') or fresh.get('VolumeUUID')) != state['partition_uuid']:
            raise ValueError('Partition changed')
        efi = Path(fresh['MountPoint']) / 'EFI'
        clean_owned_efi_artifacts(efi, state['partition_uuid'])
        if pkg_changed and (state['phase'] != 'original-package-restored' or receipt_changed):
            state['package_touched'] = True
            state['phase'] = 'reverting-package'
            record.write_text(json.dumps(state, indent=2))
            reinstall_original_pkg(pkg)
            state['phase'] = 'original-package-restored'
            record.write_text(json.dumps(state, indent=2))
        restore_graphics_in_place(efi, backup, state['backup_sha256'])
        validate(efi, args.ocvalidate)
        state['phase'] = 'reverted-reboot-required'
        record.write_text(json.dumps(state, indent=2))
        print('Original EFI restored and verified.' + (' Graphics 0.4.0 installer/AuxKC rebuild succeeded.' if pkg_changed else ' Package unchanged.'))
        print('Reboot manually through the restored EFI. Hardware recovery is not yet proven; old EFI should reapply its boot args/SIP.')
    finally:
        if mounted:
            subprocess.run(['/usr/sbin/diskutil', 'unmount', target], check=False)


def inspect_recovery():
    """Read active boot files, never install, unmount, restore or edit them."""
    records = sorted(STATE.glob('migration-*/state.json'), key=lambda r: r.stat().st_mtime, reverse=True)
    if not records:
        raise ValueError('No recorded migrations for this user')
    for i, r in enumerate(records):
        state = json.loads(r.read_text())
        stamp = datetime.datetime.fromtimestamp(r.stat().st_mtime).isoformat(timespec='seconds')
        print(i, stamp, r.parent.name, state['phase'])
    idx = int(input('Select the failed migration to inspect (newest is 0): '))
    if idx < 0 or idx >= len(records):
        raise ValueError('Invalid selection')
    record = records[idx]
    state = json.loads(record.read_text())
    backup = record.parent / 'backup-EFI'
    if tree(backup) != saved_tree(backup, state['backup_sha256']):
        raise ValueError('Backup verification failed; do not reboot')
    matches = [d for d in discovery() if (d.get('DiskUUID') or d.get('VolumeUUID')) == state['partition_uuid']]
    if len(matches) != 1:
        raise ValueError('Original EFI partition not uniquely found')
    d = matches[0]
    mounted = not d.get('MountPoint')
    target = d['DeviceIdentifier'] if mounted else d.get('DeviceIdentifier')
    if mounted:
        print('Recorded EFI partition:', target, '(UUID matched to saved migration).')
        confirm('Mount only this partition READ-ONLY to inspect it? No files will be changed.', 'INSPECT')
        subprocess.run(['sudo', '/usr/sbin/diskutil', 'mount', 'readOnly', target], check=True)
    try:
        if mounted:
            d = pl('/usr/sbin/diskutil', 'info', '-plist', target)
            if (d.get('DiskUUID') or d.get('VolumeUUID')) != state['partition_uuid']:
                raise ValueError('Partition changed')
        efi = Path(d['MountPoint']) / 'EFI'
        actual, wanted = tree(efi), tree(backup)
        # These are staging/retained directories never referenced by the original config.
        def staging(name):
            return any(part.endswith('.yoga-new') or '.yoga-old-migration-' in part or
                       '.yoga-revert-old-revert-' in part or part.endswith('.yoga-revert-new')
                       for part in Path(name).parts) or name == 'OC/config.yoga-new'
        data = {k: v for k, v in actual.items() if not staging(k)}
        if state.get('backup_scope') == 'graphics-only':
            prefixes = tuple('OC/Kexts/' + n + '/' for n in MANAGED)
            data = {k: v for k, v in data.items() if k in wanted or k.startswith(prefixes)}
        missing = wanted.keys() - data.keys()
        changed = {k for k in wanted.keys() & data.keys() if wanted[k] != data[k]}
        extra = data.keys() - wanted.keys()
        package_touched = state.get('package_touched', False) or state['phase'] in (
            'package-failed', 'package-installed-reboot-required', 'reverting-package', 'original-package-restored')
        print('Backup hashes verified. Phase:', state['phase'])
        print('Package attempt recorded:', package_touched)
        print('Original EFI comparison: missing=', len(missing), 'changed=', len(changed), 'extra=', len(extra))
        if not missing and not changed and not extra and not package_touched:
            print('PASS: original EFI file contents match the verified backup; only staging/Finder metadata may differ.' if state.get('backup_scope') != 'graphics-only' else 'PASS: saved original graphics and personalized config match.')
            print('The failed attempt did not change the verified boot file contents. Original hardware behavior is not retested here.')
        else:
            print('STOP: cannot certify the original stack unchanged. Do not reboot or run phase 2.')
            print('Run the NEW Revert.command for the original migration, then re-run this check; use independent recovery if restore fails.')
    finally:
        if mounted:
            subprocess.run(['/usr/sbin/diskutil', 'unmount', target], check=False)


def latest_record(root_uuid, partition_uuid=None):
    matches = []
    for r in STATE.glob('migration-*/state.json'):
        state = json.loads(r.read_text())
        if state.get('root_uuid') == root_uuid and (partition_uuid is None or state.get('partition_uuid') == partition_uuid):
            if state.get('phase') != 'reverted-reboot-required':
                matches.append(r)
    return max(matches, key=lambda r: r.stat().st_mtime) if matches else None


def choose_record(args):
    explicit = getattr(args, 'record', None)
    if explicit:
        return Path(explicit)
    record = latest_record(root_info().get('VolumeUUID'))
    if not record:
        raise ValueError('No matching graphics backup for this macOS installation')
    return record


def save_graphics_rollback(efi, destination):
    """Only personalized config and changed graphics bundles; never a complete EFI backup."""
    (destination / 'OC/Kexts').mkdir(parents=True)
    shutil.copyfile(efi / 'OC/config.plist', destination / 'OC/config.plist')
    for name in MANAGED + ('AMFIPass.kext',):
        source = efi / 'OC/Kexts' / name
        if source.exists():
            copy_plain(source, destination / 'OC/Kexts' / name)
    for name, sha in tree(destination).items():
        if digest(efi / name) != sha:
            raise ValueError('Could not save original graphics settings')


def clean_owned_efi_artifacts(efi, partition_uuid):
    """Remove only paths generated by recorded sessions for this exact EFI partition."""
    removed = 0
    for record in STATE.glob('migration-*/state.json'):
        state = json.loads(record.read_text())
        if state.get('partition_uuid') != partition_uuid:
            continue
        backup = record.parent / 'backup-EFI'
        if not backup.exists() or tree(backup) != saved_tree(backup, state.get('backup_sha256', {})):
            continue
        # Old full-tree revert saved copies here. If a rename was interrupted, recover
        # the displaced active directory before removing any redundant copies.
        for work in record.parent.glob('revert-*'):
            for name in ('OC', 'BOOT'):
                old = efi / (name + '.yoga-revert-old-' + work.name)
                if old.exists():
                    if not (efi / name).exists():
                        old.rename(efi / name)
                    else:
                        shutil.rmtree(old)
                        removed += 1
        # These fixed temporary names were created exclusively by the previous installer.
        for name in ('OC.yoga-revert-new', 'BOOT.yoga-revert-new'):
            p = efi / name
            if p.exists() and (efi / name.split('.')[0]).is_dir():
                shutil.rmtree(p)
                removed += 1
        if (efi / 'OC/Kexts').is_dir():
            config = plistlib.loads((efi / 'OC/config.plist').read_bytes())
            active = {e['BundlePath'] for e in config['Kernel']['Add'] if e['Enabled']}
            for name in MANAGED:
                for suffix in ('.yoga-new', '.yoga-old-' + record.parent.name):
                    p = efi / 'OC/Kexts' / (name + suffix)
                    if p.exists() and p.name not in active:
                        if p.is_symlink():
                            raise ValueError('Unexpected symbolic link in installer leftovers')
                        shutil.rmtree(p)
                        removed += 1
            temp = efi / 'OC/config.yoga-new'
            if temp.is_file():
                temp.unlink()
    if removed:
        print('Removed', removed, 'leftover installer copies from EFI.')


def restore_graphics_in_place(efi, backup, expected):
    if tree(backup) != saved_tree(backup, expected):
        raise ValueError('Saved original graphics files are corrupt')
    baseline_check(backup)
    # Only these bundles and config were changed by this migration. No OC/BOOT clone.
    for name in MANAGED:
        dest = efi / 'OC/Kexts' / name
        source = backup / 'OC/Kexts' / name
        if source.exists() and dest.exists() and tree(source) == tree(dest):
            continue
        if dest.exists():
            shutil.rmtree(dest)
        if source.exists():
            copy_plain(source, dest)
            verify_copy(source, dest)
    config = backup / 'OC/config.plist'
    temp = efi / 'OC/config.yoga-new'
    shutil.copyfile(config, temp)
    if digest(config) != digest(temp):
        raise ValueError('Original config restore failed')
    temp.replace(efi / 'OC/config.plist')
    validate(efi)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('action', nargs='?', choices=('status', 'efi', 'package', 'check', 'stage', 'revert', 'inspect'))
    parser.add_argument('--record', type=Path, help=argparse.SUPPRESS)
    parser.add_argument('--allow-internal', action='store_true', help='Explicitly opt in to main-install test with pre-cached rollback')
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
    if args.action == 'inspect':
        inspect_recovery()
        return
    if args.action == 'revert':
        revert(args)
        return
    if not args.action:
        root = root_info()
        record = latest_record(root.get('VolumeUUID'))
        if record and json.loads(record.read_text())['phase'] in ('efi-installed-reboot-required', 'package-failed'):
            args.record = record
            args.action = 'package'
            print('Continuing graphics installation after EFI preparation...')
        elif record and json.loads(record.read_text())['phase'] == 'package-installed-reboot-required':
            print('Official graphics package is installed. Reboot if you have not yet; use Revert.command to restore the previous setup.')
            return
        else:
            args.action = 'efi'
    {'status': status, 'efi': lambda: install_efi(args), 'package': lambda: package(args), 'check': check_updates}[args.action]()


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.CalledProcessError) as error:
        # Do not echo subprocess output or config values containing identifiers.
        print('STOP:', str(error) if not isinstance(error, subprocess.CalledProcessError) else 'System command failed; inspect local system logs.', file=sys.stderr)
        print('If EFI copying started, boot independent recovery EFI. Verified backups/state are in ~/Library/Application Support/YogaGraphics. See README-FIRST.md.', file=sys.stderr)
        sys.exit(1)
