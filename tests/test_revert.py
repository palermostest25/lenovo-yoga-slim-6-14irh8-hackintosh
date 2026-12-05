from pathlib import Path
import argparse
import copy
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import g, ROOT

class RevertTests(unittest.TestCase):
    def test_original_baseline_and_tamper_refusal(self):
        g.baseline_check(ROOT / 'EFI')
        with tempfile.TemporaryDirectory() as t:
            backup = Path(t) / 'EFI'
            shutil.copytree(ROOT / 'EFI', backup)
            (backup / 'OC/Kexts/WhateverXe.kext/Contents/MacOS/WhateverXe').write_bytes(b'wrong')
            with self.assertRaises(ValueError):
                g.baseline_check(backup)

    def test_restore_stage_preserves_other_vendors_and_identity(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            g.prepare(ROOT / 'EFI', t / 'current')
            (t / 'current/Microsoft').mkdir()
            (t / 'current/Microsoft/bootmgfw.efi').write_bytes(b'windows current')
            before = g.tree(t / 'current')
            g.restore_stage(t / 'current', ROOT / 'EFI', t / 'restored', g.tree(ROOT / 'EFI'))
            self.assertEqual(g.tree(t / 'current'), before)
            self.assertEqual(g.tree(t / 'restored/OC'), g.tree(ROOT / 'EFI/OC'))
            self.assertEqual((t / 'restored/Microsoft/bootmgfw.efi').read_bytes(), b'windows current')
            bad = dict(g.tree(ROOT / 'EFI')); bad['OC/config.plist'] = 'tampered'
            with self.assertRaises(ValueError):
                g.restore_stage(t / 'current', ROOT / 'EFI', t / 'bad', bad)

    def test_invalid_original_pkg_never_removes_files(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / 'bad.pkg'; p.write_bytes(b'bad')
            with patch.object(g.subprocess, 'run') as run:
                with self.assertRaises(ValueError):
                    g.reinstall_original_pkg(p)
                run.assert_not_called()

    def test_failed_package_stops_before_efi_restore_and_records_retry(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t)
            session = t / 'state/migration-original'; session.mkdir(parents=True)
            shutil.copytree(ROOT / 'EFI', session / 'backup-EFI')
            g.prepare(ROOT / 'EFI', t / 'volume/EFI')
            before = g.tree(t / 'volume/EFI')
            pkg = t / 'state/downloads/WhateverXe-Graphics-0.4.0.pkg'
            pkg.parent.mkdir(); pkg.write_bytes(b'fixture')
            spec = dict(g.MANIFEST['rollback']); spec['sha256'] = g.digest(pkg)
            manifest = copy.deepcopy(g.MANIFEST); manifest['rollback'] = spec
            state = dict(phase='package-installed-reboot-required', root_uuid='root', partition_uuid='efi',
                         backup_sha256=g.tree(session / 'backup-EFI'), rollback=spec)
            (session / 'state.json').write_text(json.dumps(state))
            disk = dict(DeviceIdentifier='disk9s1', DiskUUID='efi', MountPoint=str(t / 'volume'))
            with patch.object(g, 'STATE', t / 'state'), patch.object(g, 'MANIFEST', manifest), patch.object(g, 'oscheck'), patch.object(g, 'root_info', return_value={'VolumeUUID':'root'}), patch.object(g, 'discovery', return_value=[disk]), patch.object(g, 'pl', return_value=disk), patch.object(g, 'confirm'), patch('builtins.input', return_value='0'), patch.object(g, 'reinstall_original_pkg', side_effect=ValueError('installer failure')):
                with self.assertRaises(ValueError):
                    g.revert(argparse.Namespace(dry_run=False, ocvalidate=None))
            self.assertEqual(g.tree(t / 'volume/EFI'), before)
            self.assertEqual(json.loads((session / 'state.json').read_text())['phase'], 'reverting-package')

    def test_revert_dry_run_does_not_download_or_mount(self):
        with tempfile.TemporaryDirectory() as t:
            t = Path(t); session=t / 'migration-original'; session.mkdir()
            shutil.copytree(ROOT / 'EFI', session / 'backup-EFI')
            state = dict(phase='package-failed', root_uuid='root', partition_uuid='efi', backup_sha256=g.tree(session / 'backup-EFI'))
            (session / 'state.json').write_text(json.dumps(state))
            with patch.object(g, 'installed_graphics_versions', return_value={}), patch.object(g, 'STATE', t), patch.object(g, 'oscheck'), patch.object(g, 'root_info', return_value={'VolumeUUID':'root'}), patch.object(g, 'discovery', return_value=[dict(DeviceIdentifier='disk9s1', DiskUUID='efi')]), patch('builtins.input', return_value='0'), patch.object(g, 'fetch') as fetch, patch.object(g.subprocess, 'run') as run:
                g.revert(argparse.Namespace(dry_run=True))
                fetch.assert_not_called(); run.assert_not_called()

if __name__ == '__main__':
    unittest.main()
