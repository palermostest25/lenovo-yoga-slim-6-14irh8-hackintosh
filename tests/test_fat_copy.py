from pathlib import Path
import contextlib
import io
import json
import os
import platform
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import LEGACY_EFI, g

class FatCopyTests(unittest.TestCase):
    def test_metadata_is_specific_and_corruption_still_fails(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); source=t/'source'; source.mkdir()
            (source/'driver').write_bytes(b'actual boot bytes')
            (source/'._driver').write_bytes(bytes.fromhex('00051607')+b'metadata')
            (source/'._ordinary').write_bytes(b'not metadata')
            g.copy_plain(source, t/'dest')
            self.assertFalse((t/'dest/._driver').exists())
            self.assertTrue((t/'dest/._ordinary').exists())
            g.verify_copy(source, t/'dest')
            (t/'dest/driver').write_bytes(b'corrupt')
            with self.assertRaisesRegex(ValueError, 'changed=1'):
                g.verify_copy(source, t/'dest')

    def test_legacy_backup_metadata_normalization(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); (t/'driver').write_bytes(b'original')
            (t/'._driver').write_bytes(bytes.fromhex('00051607')+b'old metadata')
            old={p.name:g.digest(p) for p in t.iterdir()}
            self.assertEqual(g.tree(t),g.saved_tree(t,old))
            (t/'driver').write_bytes(b'changed')
            self.assertNotEqual(g.tree(t),g.saved_tree(t,old))

    def test_inspector_certifies_only_unchanged_boot_files_and_never_mounts(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); session=t/'state/migration-test'; session.mkdir(parents=True)
            shutil.copytree(LEGACY_EFI,session/'backup-EFI')
            shutil.copytree(LEGACY_EFI,t/'volume/EFI')
            pending=t/'volume/EFI/OC/Kexts/WhateverXe.kext.yoga-new'; pending.mkdir()
            (pending/'junk').write_bytes(b'partial')
            state=dict(phase='copying',partition_uuid='fixture',backup_sha256=g.tree(session/'backup-EFI'))
            (session/'state.json').write_text(json.dumps(state))
            disk=dict(DiskUUID='fixture',MountPoint=str(t/'volume'))
            with patch.object(g,'STATE',t/'state'),patch.object(g,'discovery',return_value=[disk]),patch('builtins.input',return_value='0'),patch.object(g.subprocess,'run') as run:
                output=io.StringIO()
                with contextlib.redirect_stdout(output): g.inspect_recovery()
                self.assertIn('PASS: original EFI',output.getvalue())
                (t/'volume/EFI/OC/config.plist').write_bytes(b'changed')
                output=io.StringIO()
                with contextlib.redirect_stdout(output): g.inspect_recovery()
                self.assertIn('STOP: cannot certify',output.getvalue())
                run.assert_not_called()

    @unittest.skipUnless(os.environ.get('FAT_TEST_MOUNT') and platform.system()=='Darwin','requires macOS FAT disk image')
    def test_real_fat_with_quarantine_and_resource_metadata(self):
        mount=Path(os.environ['FAT_TEST_MOUNT'])
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory(dir=mount) as fat:
            t=Path(t); fat=Path(fat)
            source=t/'source'; source.mkdir()
            (source/'Contents').mkdir()
            (source/'Contents/driver').write_bytes(b'boot executable fixture')
            subprocess.run(['/usr/bin/xattr','-w','com.apple.quarantine','0081;00000000;Fixture;',str(source/'Contents/driver')],check=True)
            subprocess.run(['/usr/bin/xattr','-w','com.apple.quarantine','0081;00000000;Fixture;',str(source/'Contents')],check=True)
            old=fat/'old-copy2'
            shutil.copytree(source,old)
            raw=lambda p:{str(f.relative_to(p)):g.digest(f) for f in p.rglob('*') if f.is_file()}
            print('Actual FAT reproduction: old copy2 creates extra sidecars =',raw(source)!=raw(old),flush=True)
            g.copy_plain(source,fat/'new')
            self.assertEqual(g.tree(source),g.tree(fat/'new'))
            extras=set(raw(fat/'new'))-set(raw(source))
            self.assertTrue(all(g.metadata_file(fat/'new'/n) for n in extras))
            g.verify_copy(source,fat/'new')
            (fat/'new/Contents/driver').write_bytes(b'broken')
            with self.assertRaises(ValueError): g.verify_copy(source,fat/'new')

class SimpleInstallTests(unittest.TestCase):
    def test_main_install_has_one_confirmation_and_saves_backup(self):
        import argparse, plistlib
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); volume=t/'volume'; volume.mkdir()
            shutil.copytree(LEGACY_EFI,volume/'EFI')
            p=plistlib.loads((volume/'EFI/OC/config.plist').read_bytes())
            # Synthetic local fixture, never a real identifier.
            p['PlatformInfo']['Generic'].update(SystemSerialNumber='FIXTURE',MLB='FIXTURE',SystemUUID='fixture-uuid',ROM=b'fixture')
            (volume/'EFI/OC/config.plist').write_bytes(plistlib.dumps(p))
            before=g.tree(volume/'EFI')
            disk=dict(DeviceIdentifier='disk7s1',DiskUUID='efi',MountPoint=str(volume),YogaDiskModel='Fixture',YogaDiskSize=100,YogaInternal=True)
            answers=iter(['1','y'])
            with patch.object(g,'STATE',t/'state'),patch.object(g,'oscheck'),patch.object(g,'root_info',return_value={'VolumeUUID':'root','VolumeName':'Fixture OS'}),patch.object(g,'discovery',return_value=[disk]),patch.object(g,'pl',return_value=disk),patch.object(g,'run',return_value=b'fixture-build'),patch.object(g,'cache_rollback',return_value=t/'original.pkg'),patch('builtins.input',side_effect=lambda prompt:next(answers)) as inputs:
                g.install_efi(argparse.Namespace(dry_run=False,auxdim=False,ocvalidate=None,allow_internal=False))
                self.assertEqual(inputs.call_count,2) # one selection + one yes/no, no magic phrases
            sessions=list((t/'state').glob('migration-*'))
            self.assertEqual(len(sessions),1)
            saved=g.tree(sessions[0]/'backup-EFI')
            self.assertTrue(saved and len(saved)<len(before))
            self.assertTrue(all(before[k]==v for k,v in saved.items()))
            self.assertFalse((sessions[0]/'backup-EFI/OC/OpenCore.efi').exists())
            self.assertFalse((sessions[0]/'staged-EFI').exists())
            state=json.loads((sessions[0]/'state.json').read_text())
            self.assertEqual(state['phase'],'efi-installed-reboot-required')
            live=plistlib.loads((volume/'EFI/OC/config.plist').read_bytes())
            self.assertEqual(live['PlatformInfo'],p['PlatformInfo'])

    def test_latest_backup_is_selected_only_for_matching_os(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t)
            for name,root in [('migration-old','current'),('migration-other','other')]:
                d=t/name;d.mkdir();(d/'state.json').write_text(json.dumps(dict(root_uuid=root,partition_uuid='efi',phase='copying')))
            with patch.object(g,'STATE',t),patch.object(g,'root_info',return_value={'VolumeUUID':'current'}):
                import argparse
                self.assertEqual(g.choose_record(argparse.Namespace()).parent.name,'migration-old')
