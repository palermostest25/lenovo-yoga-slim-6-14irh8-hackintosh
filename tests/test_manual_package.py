from pathlib import Path
import argparse
import copy
import json
import shutil
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import LEGACY_EFI, g

class ManualPackageTests(unittest.TestCase):
    def test_manual_install_receipts_force_package_restore_before_efi(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); session=t/'state/migration-original'; session.mkdir(parents=True)
            backup=session/'backup-EFI';g.save_graphics_rollback(LEGACY_EFI,backup)
            g.prepare(LEGACY_EFI,t/'volume/EFI')
            state=dict(phase='efi-installed-reboot-required',root_uuid='root',partition_uuid='efi',backup_sha256=g.tree(backup))
            (session/'state.json').write_text(json.dumps(state))
            pkg=t/'state/downloads/WhateverXe-Graphics-0.4.0.pkg';pkg.parent.mkdir();pkg.write_bytes(b'fixture')
            manifest=copy.deepcopy(g.MANIFEST);manifest['rollback']['sha256']=g.digest(pkg)
            disk=dict(DeviceIdentifier='disk8s1',DiskUUID='efi',MountPoint=str(t/'volume'))
            events=[]
            restore=g.restore_graphics_in_place
            def restore_files(*args):
                events.append('efi');restore(*args)
            with patch.object(g,'STATE',t/'state'),patch.object(g,'MANIFEST',manifest),patch.object(g,'oscheck'),patch.object(g,'root_info',return_value={'VolumeUUID':'root'}),patch.object(g,'discovery',return_value=[disk]),patch.object(g,'pl',return_value=disk),patch.object(g,'confirm'),patch.object(g,'installed_graphics_versions',return_value={'Common':'0.4.6','Tahoe':'0.4.6'}),patch.object(g,'reinstall_original_pkg',side_effect=lambda pkg:events.append('package')),patch.object(g,'restore_graphics_in_place',side_effect=restore_files):
                g.revert(argparse.Namespace(dry_run=False,ocvalidate=None))
            self.assertEqual(events,['package','efi'])
            self.assertTrue(json.loads((session/'state.json').read_text())['package_touched'])
            self.assertEqual(g.digest(t/'volume/EFI/OC/config.plist'),g.digest(backup/'OC/config.plist'))
