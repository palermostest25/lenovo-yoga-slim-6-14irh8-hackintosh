#!/usr/bin/env python3
"""Open the matching upstream Graphics installer; never edit or select an EFI."""
import hashlib
from pathlib import Path
import subprocess
import sys
import urllib.request

URL = 'https://github.com/b00t0x/WhateverXe-Graphics/releases/download/v0.4.0/WhateverXe-Graphics-0.4.0.pkg'
SHA = '7a1b5015b3e6e8b522f26c25df85c313471c9142564a0b57356cddd2c88b9510'

def main():
    dest = Path.home() / 'Downloads/WhateverXe-Graphics-0.4.0.pkg'
    if not dest.exists() or hashlib.sha256(dest.read_bytes()).hexdigest() != SHA:
        print('Downloading the Graphics 0.4.0 installer for this EFI...')
        tmp = dest.with_suffix('.pkg.download')
        with urllib.request.urlopen(URL, timeout=120) as source, tmp.open('wb') as out:
            if not source.geturl().startswith('https://'):
                raise ValueError('Insecure redirect')
            while True:
                chunk = source.read(1024 * 1024)
                if not chunk:
                    break
                out.write(chunk)
        if hashlib.sha256(tmp.read_bytes()).hexdigest() != SHA:
            tmp.unlink()
            raise ValueError('Download incomplete or changed; please retry')
        tmp.replace(dest)
    if sys.platform == 'darwin':
        subprocess.run(['open', str(dest)], check=True)
        print('Finish the normal macOS installer, then reboot through the included EFI.')
    else:
        print('Downloaded:', dest)

if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, subprocess.CalledProcessError) as e:
        print('Could not open the installer:', e, file=sys.stderr)
        sys.exit(1)
