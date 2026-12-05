#!/usr/bin/env python3
"""Package the current EFI or stage a candidate kext for testing."""

import argparse
from pathlib import Path
import plistlib
import shutil
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "graphics-preview"))
import graphics


def package(output, kext=None, version=None, validator=None):
    with tempfile.TemporaryDirectory() as workspace:
        root = Path(workspace)
        efi = root / "EFI"
        shutil.copytree(ROOT / "EFI", efi)
        if kext:
            built_version = plistlib.loads((kext / "Contents/Info.plist").read_bytes())["CFBundleVersion"]
            if built_version != version:
                raise ValueError(f"Expected WhateverXe {version}, built {built_version}")
            target = efi / "OC/Kexts/WhateverXe.kext"
            shutil.rmtree(target)
            shutil.copytree(kext, target)
        graphics.validate(efi, validator)
        if not (efi / "BOOT/BOOTx64.efi").is_file():
            raise ValueError("EFI is missing BOOTx64.efi")

        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(efi.rglob("*")):
                if file.is_file() and not graphics.metadata_file(file):
                    archive.write(file, file.relative_to(root))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--kext", type=Path)
    parser.add_argument("--version", help="Expected version when replacing the kext")
    parser.add_argument("--validator", type=Path)
    options = parser.parse_args()
    if bool(options.kext) != bool(options.version):
        parser.error("--kext and --version must be supplied together")
    package(options.output, options.kext, options.version, options.validator)
