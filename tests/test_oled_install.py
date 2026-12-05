from pathlib import Path
import importlib.util
import plistlib
import shutil
import sys
import tempfile
import unittest
from test_graphics import g, ROOT, LEGACY_EFI
sys.path.insert(0,str(ROOT/'graphics-preview'))
spec=importlib.util.spec_from_file_location('oled',ROOT/'fork087/install_oled.py')
o=importlib.util.module_from_spec(spec);spec.loader.exec_module(o)

class OledInstallerTests(unittest.TestCase):
    def test_consolidated_config_is_idempotent_and_preserves_identity(self):
        original=plistlib.loads((LEGACY_EFI / 'OC/config.plist').read_bytes())
        output=o.config(original)
        self.assertEqual(output,o.config(output))
        self.assertEqual(original['PlatformInfo'],output['PlatformInfo'])
        args=output['NVRAM']['Add'][g.GUID]['boot-args'].split()
        self.assertIn('-wex-edp-keep',args);self.assertIn('-wex-edp-blank',args)
        self.assertNotIn('-wex-edp-softsleep',args)
        self.assertIn('-auxdimctl',args)

    def test_overlay_and_previous_restore_preserve_other_files(self):
        with tempfile.TemporaryDirectory() as t:
            t=Path(t);shutil.copytree(LEGACY_EFI,t/'EFI')
            (t/'EFI/Microsoft').mkdir();(t/'EFI/Microsoft/boot').write_bytes(b'unchanged')
            g.save_graphics_rollback(t/'EFI',t/'previous')
            g.prepare(t/'EFI',t/'new',auxdim=True)
            cfg=plistlib.loads((t/'new/OC/config.plist').read_bytes())
            (t/'new/OC/config.plist').write_bytes(plistlib.dumps(o.config(cfg)))
            o.apply(t/'EFI',t/'new')
            self.assertEqual((t/'EFI/Microsoft/boot').read_bytes(),b'unchanged')
            o.apply(t/'EFI',t/'previous')
            self.assertEqual(g.digest(t/'EFI/OC/config.plist'),g.digest(LEGACY_EFI / 'OC/config.plist'))
            self.assertFalse(list((t/'EFI').glob('OC.yoga-*')))
