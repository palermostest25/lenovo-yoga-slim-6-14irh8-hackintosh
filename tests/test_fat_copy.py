from pathlib import Path
import contextlib
import io
import json
import os
import platform
import shutil
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import g, ROOT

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
            shutil.copytree(ROOT/'EFI',session/'backup-EFI')
            shutil.copytree(ROOT/'EFI',t/'volume/EFI')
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
            os.setxattr(source/'Contents/driver','com.apple.quarantine',b'0081;00000000;Fixture;')
            os.setxattr(source/'Contents','com.apple.quarantine',b'0081;00000000;Fixture;')
            old=fat/'old-copy2'
            shutil.copytree(source,old)
            raw=lambda p:{str(f.relative_to(p)):g.digest(f) for f in p.rglob('*') if f.is_file()}
            print('Actual FAT reproduction: old copy2 creates extra sidecars =',raw(source)!=raw(old),flush=True)
            g.copy_plain(source,fat/'new')
            self.assertEqual(raw(source),raw(fat/'new'))
            g.verify_copy(source,fat/'new')
            (fat/'new/Contents/driver').write_bytes(b'broken')
            with self.assertRaises(ValueError): g.verify_copy(source,fat/'new')
