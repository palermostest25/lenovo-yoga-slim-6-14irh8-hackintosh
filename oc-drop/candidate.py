#!/usr/bin/env python3
"""Pick a published WhateverXe version that can use the current Graphics package."""

import json
import os
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
UPSTREAM = "repos/b00t0x/WhateverXe"
VERSION = re.compile(r"v?(\d+\.\d+\.\d+)")
PAIRING = re.compile(
    r"^(?:use with|requires)\s+WhateverXe Graphics\s+v?(\d+\.\d+\.\d+)\b",
    re.IGNORECASE | re.MULTILINE,
)


def github(path):
    return json.loads(subprocess.check_output(["gh", "api", path], text=True))


def main():
    current = json.loads((ROOT / "oc-drop/current.json").read_text())
    release = github(UPSTREAM + "/releases/latest")
    tag = release["tag_name"]
    match = VERSION.fullmatch(tag)
    latest = match.group(1) if match else None
    same = latest == current["whateverxe"]
    rebuild = os.environ.get("REBUILD_CURRENT") == "true"
    newer = latest and tuple(map(int, latest.split("."))) > tuple(map(int, current["whateverxe"].split(".")))

    paired = set(PAIRING.findall(release.get("body", "").replace("`", "").replace("*", "")))
    eligible = bool(newer or (same and rebuild)) and paired == {current["graphics"]}
    if eligible:
        commit = current["upstream_commit"] if same else github(UPSTREAM + f"/commits/{tag}")["sha"]
        if not re.fullmatch("[a-f0-9]{40}", commit):
            raise ValueError("Could not pin the upstream release to a commit")
        with open(os.environ["GITHUB_OUTPUT"], "a") as output:
            output.write(f"version={latest}\ncommit={commit}\n")
        result = f"Building a candidate for WhateverXe {latest} with Graphics {current['graphics']}."
    elif same:
        result = f"The current Yoga EFI already uses WhateverXe {current['whateverxe']}."
    elif newer:
        result = (
            f"WhateverXe {latest} needs review before building. Its release notes do not "
            f"explicitly pair it with Graphics {current['graphics']}."
        )
    else:
        result = f"No newer numbered WhateverXe release found (upstream tag {tag})."
    with open(os.environ["GITHUB_STEP_SUMMARY"], "a") as summary:
        summary.write(f"{result}\n\n[Upstream release notes]({release['html_url']})\n")
    print(result)


if __name__ == "__main__":
    main()
