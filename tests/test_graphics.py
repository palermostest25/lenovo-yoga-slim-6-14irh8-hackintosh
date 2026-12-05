import copy
import importlib.util
import io
import json
import os
from pathlib import Path
import plistlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location('graphics', ROOT / 'graphics-preview/graphics.py')
g = importlib.util.module_from_spec(spec)
spec.loader.exec_module(g)

# These migration tests require the historical 0.7.0 graphics baseline.
LEGACY_COMMIT = "d2a8978d01fefad50aef33fe1239da01d2a17a4b"
LEGACY_WORKSPACE = tempfile.TemporaryDirectory(prefix="yoga-legacy-")
with zipfile.ZipFile(io.BytesIO(subprocess.check_output(
    ["git", "archive", "--format=zip", LEGACY_COMMIT, "EFI"], cwd=ROOT,
))) as archive:
    archive.extractall(LEGACY_WORKSPACE.name)
LEGACY_EFI = Path(LEGACY_WORKSPACE.name) / "EFI"


class MigrationTests(unittest.TestCase):
    def setUp(self):
        self.original = plistlib.loads((LEGACY_EFI / 'OC/config.plist').read_bytes())

    def test_allowlist_and_idempotence(self):
        out = g.transform(self.original)
        self.assertEqual(out, g.transform(out))
        restored = copy.deepcopy(out)
        for key in restored:
            if key not in ('Kernel', 'NVRAM'):
                self.assertEqual(restored[key], self.original[key])
        self.assertEqual(out['Kernel']['Patch'], self.original['Kernel']['Patch'])
        old = [e for e in self.original['Kernel']['Add'] if e['BundlePath'] not in g.MANAGED + ('AuxDim.kext', 'AMFIPass.kext')]
        new = [e for e in out['Kernel']['Add'] if e['BundlePath'] not in g.MANAGED + ('AuxDim.kext', 'AMFIPass.kext')]
        self.assertEqual(old, new)
        orig_nv = copy.deepcopy(self.original['NVRAM'])
        new_nv = copy.deepcopy(out['NVRAM'])
        for k in ('boot-args', 'csr-active-config'):
            del orig_nv['Add'][g.GUID][k]
            del new_nv['Add'][g.GUID][k]
        self.assertEqual(orig_nv, new_nv)
        self.assertIsInstance(out['NVRAM']['Add'][g.GUID]['csr-active-config'], bytes)
        self.assertEqual(out['UEFI']['Output']['Resolution'], 'Max')
        self.assertFalse(next(e['Enabled'] for e in out['Kernel']['Add'] if e['BundlePath'] == 'AMFIPass.kext'))

    def test_auxdim(self):
        out = g.transform(self.original, True)
        self.assertEqual(out, g.transform(out, True))
        self.assertIn('-auxdimctl', out['NVRAM']['Add'][g.GUID]['boot-args'].split())
        self.assertEqual(out, g.transform(g.transform(out), True))

    def test_refuse_conflicts(self):
        for name in ('WhateverGreen.kext', 'NootedGreen.kext', 'UnknownAMFIInjector.kext'):
            p = copy.deepcopy(self.original)
            e = copy.deepcopy(p['Kernel']['Add'][-1]); e['BundlePath'] = name
            p['Kernel']['Add'].append(e)
            with self.assertRaises(ValueError):
                g.transform(p)
        p = copy.deepcopy(self.original)
        p['Kernel']['Add'].append(p['Kernel']['Add'][0])
        with self.assertRaises(ValueError):
            g.transform(p)
        p = copy.deepcopy(self.original)
        p['NVRAM']['Add'][g.GUID]['boot-args'] += ' amfi=0x80'
        with self.assertRaises(ValueError):
            g.transform(p)

    def test_real_stage_backup_restore_and_unrelated_files(self):
        before = g.tree(LEGACY_EFI)
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            import shutil
            source = t / 'EFI'
            shutil.copytree(LEGACY_EFI, source)
            (source / 'Microsoft').mkdir()
            (source / 'Microsoft/untouched').write_bytes(b'windows fixture')
            snapshot = g.tree(source)
            backup = t / 'backup'
            shutil.copytree(source, backup)
            self.assertEqual(g.tree(backup), snapshot)
            g.prepare(source, t / 'new', validator=os.environ.get('OCVALIDATE'))
            self.assertEqual(g.tree(source), snapshot)
            self.assertEqual((t / 'new/Microsoft/untouched').read_bytes(), b'windows fixture')
            newp = plistlib.loads((t / 'new/OC/config.plist').read_bytes())
            self.assertEqual(newp['PlatformInfo'], self.original['PlatformInfo'])
            shutil.rmtree(source)
            shutil.copytree(backup, source)
            self.assertEqual(g.tree(source), snapshot)
            (backup / 'OC/config.plist').write_bytes(b'corrupt')
            self.assertNotEqual(g.tree(backup), snapshot)
        self.assertEqual(g.tree(LEGACY_EFI), before)

    def test_no_recursive_stage(self):
        with tempfile.TemporaryDirectory() as t:
            source = Path(t) / 'EFI'; source.mkdir()
            with self.assertRaises(ValueError):
                g.prepare(source, source / 'nested')

    def test_unsafe_archives_and_bad_digest(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            z = t / 'bad.zip'
            with zipfile.ZipFile(z, 'w') as f:
                f.writestr('../escape', b'no')
            with self.assertRaises(ValueError):
                g.extract(z, t / 'out')
            with self.assertRaises(ValueError):
                g.fetch('http://example.org/unpinned', 'bad', t / 'download')
            payload = json.loads((g.BASE / 'payload-sha256.json').read_text())
            with patch.object(g, 'tree', return_value={'tampered': 'bad'}):
                with self.assertRaises(ValueError):
                    g.prepare(LEGACY_EFI, t / 'stage')

    def test_discovery_physical_efi_only(self):
        def fake(*args):
            if args[1] == 'list':
                return {'AllDisksAndPartitions': [{'DeviceIdentifier': 'disk7', 'Partitions': [
                    {'DeviceIdentifier': 'disk7s1', 'Content': 'EFI'},
                    {'DeviceIdentifier': 'disk7s2', 'Content': 'Microsoft Basic Data'}]}]}
            if args[-1] == 'disk7':
                return {'Internal': False, 'MediaName': 'External Fixture', 'Size': 500000000000}
            return {'DeviceIdentifier': 'disk7s1', 'DiskUUID': 'fixture', 'MountPoint': ''}
        with patch.object(g, 'pl', side_effect=fake):
            disks = g.discovery()
        self.assertEqual(len(disks), 1)
        self.assertFalse(disks[0]['YogaInternal'])
        self.assertEqual(disks[0]['DeviceIdentifier'], 'disk7s1')

    def test_preview_never_mounts_or_installs(self):
        import argparse
        args = argparse.Namespace(dry_run=True, auxdim=False, ocvalidate=None)
        with patch.object(g, 'oscheck'), patch.object(g, 'discovery', return_value=[{
            'DeviceIdentifier': 'disk7s1', 'YogaDiskModel': 'Fixture', 'YogaDiskSize': 1,
            'YogaInternal': False}]), patch('builtins.input', return_value='disk7s1'), patch.object(g.subprocess, 'run') as run:
            g.install_efi(args)
            run.assert_not_called()

    def test_package_wrong_root_refused(self):
        import argparse
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            (t / 'migration-test').mkdir()
            (t / 'migration-test/state.json').write_text(json.dumps(dict(
                phase='efi-installed-reboot-required', version=g.MANIFEST['version'],
                graphics=g.MANIFEST['graphics'], root_uuid='test-root')))
            with patch.object(g, 'STATE', t), patch.object(g, 'oscheck'), patch.object(g, 'root_info', return_value={'VolumeUUID': 'other-root'}), patch('builtins.input', return_value='0'), patch.object(g.subprocess, 'run') as run:
                with self.assertRaises(ValueError):
                    g.package(argparse.Namespace(dry_run=False))
                run.assert_not_called()

    def test_archive(self):
        with zipfile.ZipFile(ROOT / 'dist/Lenovo-Yoga-WhateverXe-Preview.zip') as z:
            self.assertIsNone(z.testzip())
            names = z.namelist()
            self.assertIn('Install-Graphics.command', names)
            self.assertIn('Revert.command', names)
            self.assertTrue((z.getinfo('Revert.command').external_attr >> 16) & 0o111)
            self.assertIn('list-display-modes.js', names)
            self.assertFalse(any(n.endswith('.pkg') for n in names))
            self.assertTrue((z.getinfo('Install-Graphics.command').external_attr >> 16) & 0o111)
            payload = json.loads(z.read('payload-sha256.json'))
            import hashlib
            for name, sha in payload.items():
                self.assertEqual(hashlib.sha256(z.read('payload/' + name)).hexdigest(), sha)

if __name__ == '__main__':
    unittest.main()
