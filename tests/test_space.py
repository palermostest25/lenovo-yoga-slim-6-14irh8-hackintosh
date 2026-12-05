from pathlib import Path
import json
import os
import platform
import shutil
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import LEGACY_EFI, g

class SpaceTests(unittest.TestCase):
    def test_only_recorded_installer_duplicates_are_removed(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); state=t/'state/migration-original';state.mkdir(parents=True)
            backup=state/'backup-EFI';g.save_graphics_rollback(LEGACY_EFI,backup)
            (state/'state.json').write_text(json.dumps(dict(partition_uuid='ours',backup_sha256=g.tree(backup))))
            shutil.copytree(LEGACY_EFI,t/'EFI')
            owned=t/'EFI/OC.yoga-revert-new';owned.mkdir();(owned/'large').write_bytes(b'old copy')
            unknown=t/'EFI/OC.yoga-revert-old-unknown';unknown.mkdir();(unknown/'keep').write_bytes(b'unknown')
            (t/'EFI/Microsoft').mkdir();(t/'EFI/Microsoft/boot').write_bytes(b'windows')
            with patch.object(g,'STATE',t/'state'):
                g.clean_owned_efi_artifacts(t/'EFI','different')
                self.assertTrue(owned.exists())
                g.clean_owned_efi_artifacts(t/'EFI','ours')
            self.assertFalse(owned.exists())
            self.assertTrue(unknown.exists())
            self.assertEqual((t/'EFI/Microsoft/boot').read_bytes(),b'windows')

    def test_slim_revert_does_not_clone_opencore_or_touch_identity(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t); backup=t/'slim';g.save_graphics_rollback(LEGACY_EFI,backup)
            g.prepare(LEGACY_EFI,t/'EFI')
            other=g.digest(t/'EFI/OC/OpenCore.efi')
            g.restore_graphics_in_place(t/'EFI',backup,g.tree(backup))
            self.assertEqual(g.digest(t/'EFI/OC/OpenCore.efi'),other)
            self.assertEqual(g.digest(t/'EFI/OC/config.plist'),g.digest(LEGACY_EFI / 'OC/config.plist'))
            self.assertFalse(list((t/'EFI').glob('*.yoga-*')))
            for name in g.MANAGED:
                original=LEGACY_EFI / 'OC/Kexts'/name; dest=t/'EFI/OC/Kexts'/name
                self.assertEqual(dest.exists(),original.exists())
                if original.exists(): self.assertEqual(g.tree(dest),g.tree(original))

    @unittest.skipUnless(os.environ.get('FAT_TEST_MOUNT') and platform.system()=='Darwin','requires FAT image')
    def test_nearly_full_fat_cleanup_and_small_revert(self):
        mount=Path(os.environ['FAT_TEST_MOUNT'])
        with tempfile.TemporaryDirectory() as t, tempfile.TemporaryDirectory(dir=mount) as fat:
            t=Path(t);fat=Path(fat)
            g.prepare(LEGACY_EFI,fat/'EFI')
            record=t/'state/migration-original';record.mkdir(parents=True)
            backup=record/'backup-EFI';g.save_graphics_rollback(LEGACY_EFI,backup)
            (record/'state.json').write_text(json.dumps(dict(partition_uuid='efi',backup_sha256=g.tree(backup))))
            pending=fat/'EFI/OC.yoga-revert-new';pending.mkdir()
            with (pending/'old-partial-copy').open('wb') as f:
                for _ in range(8):f.write(bytes(1024*1024))
            free=shutil.disk_usage(fat).free
            with (fat/'filler').open('wb') as f:
                remaining=max(0,free-1024*1024)
                block=bytes(1024*1024)
                while remaining:
                    n=min(remaining,len(block));f.write(block[:n]);remaining-=n
            with patch.object(g,'STATE',t/'state'):
                g.clean_owned_efi_artifacts(fat/'EFI','efi')
            free=shutil.disk_usage(fat).free
            full_oc=sum(p.stat().st_size for p in (LEGACY_EFI / 'OC').rglob('*') if p.is_file())
            self.assertLess(free,full_oc) # full OC duplication cannot fit
            g.restore_graphics_in_place(fat/'EFI',backup,g.tree(backup))
            self.assertEqual(g.digest(fat/'EFI/OC/config.plist'),g.digest(LEGACY_EFI / 'OC/config.plist'))
            self.assertFalse(pending.exists())
            print('Nearly-full FAT: small graphics revert succeeded without a second OC tree',flush=True)
