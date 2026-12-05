from pathlib import Path
import hashlib
import subprocess
import tempfile
import unittest
from unittest.mock import patch
from test_graphics import g

class DownloadTests(unittest.TestCase):
    def test_completed_cache_is_reused_without_network(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'graphics.pkg';p.write_bytes(b'complete')
            with patch.object(g.subprocess,'run') as run:
                g.fetch('https://example.invalid/file',hashlib.sha256(b'complete').hexdigest(),p)
                run.assert_not_called()

    def test_failed_transfer_preserves_existing_cache(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)/'graphics.pkg';p.write_bytes(b'existing')
            def fail(*args,**kwargs):
                p.with_name(p.name+'.download').write_bytes(b'incomplete new download')
                raise subprocess.CalledProcessError(28,args[0])
            with patch.object(g.subprocess,'run',side_effect=fail):
                with self.assertRaisesRegex(ValueError,'No package was installed'):
                    g.fetch('https://example.invalid/file',hashlib.sha256(b'complete').hexdigest(),p)
            self.assertEqual(p.read_bytes(),b'existing')
