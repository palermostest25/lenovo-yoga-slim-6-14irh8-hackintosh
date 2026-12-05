#!/usr/bin/env python3
"""Package the complete Windows-copyable OC directory."""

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


def package(kext, output):
    with tempfile.TemporaryDirectory() as workspace:
        oc = Path(workspace) / "OC"
        shutil.copytree(ROOT / "EFI/OC", oc)
        config_file = oc / "config.plist"
        original = plistlib.loads(config_file.read_bytes())
        config = graphics.transform(original, auxdim=True)
        options = config["NVRAM"]["Add"][graphics.GUID]
        args = options["boot-args"].split()
        args = [arg for arg in args if arg not in ("-wex-edp-keep", "-wex-edp-blank")]
        options["boot-args"] = " ".join(args + ["-wex-edp-keep", "-wex-edp-blank"])
        config_file.write_bytes(plistlib.dumps(config, sort_keys=False))
        kexts = oc / "Kexts"
        shutil.rmtree(kexts / "WhateverXe.kext")
        shutil.copytree(kext, kexts / "WhateverXe.kext")

        anchor = graphics.MANIFEST["anchor"]
        archive = Path(workspace) / "anchor.zip"
        graphics.fetch(anchor["url"], anchor["sha256"], archive)
        graphics.extract(archive, Path(workspace) / "anchor")
        anchor_kext = next((Path(workspace) / "anchor").rglob("AMFIAnchor.kext"))
        shutil.copytree(anchor_kext, kexts / "AMFIAnchor.kext")
        injector = kexts / "AMFIAnchorInjector.kext/Contents/Info.plist"
        injector.parent.mkdir(parents=True)
        graphics.fetch(
            "https://raw.githubusercontent.com/b00t0x/AMFIAnchor/"
            "a53eb2f4187ea7c83163ef68c21288d8fa1781f1/Injectors/"
            "AMFIAnchorInjector.kext/Contents/Info.plist",
            "787000ebd869d2654d169098daa6e8dac646caf29b842695833f9d5847e2ec68",
            injector,
        )

        # Keep the archive a single OC folder, including the binary licenses.
        licenses = oc / "Licenses"
        licenses.mkdir(exist_ok=True)
        graphics.fetch(
            "https://raw.githubusercontent.com/b00t0x/WhateverXe/"
            "9092eb48c4865df1136d5f472339ae5c8c735e5c/LICENSE.txt",
            "8f99f6082ccc808df2ece79446108bfd5c0c04da9ba81c5463568ced862a0b05",
            licenses / "WhateverXe.txt",
        )
        for file in (Path(workspace) / "anchor").rglob("*"):
            if file.is_file() and (file.name in ("LICENSE.txt", "NOTICES.md") or file.parent.name == "LICENSES"):
                shutil.copy2(file, licenses / ("AMFIAnchor-" + file.name))

        output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(output, "w", zipfile.ZIP_DEFLATED) as archive:
            for file in sorted(oc.rglob("*")):
                if file.is_file() and not graphics.metadata_file(file):
                    archive.write(file, file.relative_to(workspace))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--kext", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    package(args.kext, args.output)
