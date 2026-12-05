# Yoga OLED fork fixes on WhateverXe 0.8.7

This is official **0.8.7 plus the nine code commits from instinct457's display13-edp-keep-086 fork**. The fork fixes are rebased onto 0.8.7 so this build keeps the official **Graphics 0.4.6** pairing. It is a custom build, not an unmodified upstream release. The exact patches and build provenance are included/published.

## Switching from your currently installed official 0.8.7 / Graphics 0.4.6

**Keep Graphics 0.4.6 installed. Do not downgrade or run Revert first.**

Full replacement: download `Lenovo-Yoga-OLED-0.8.7-Full-EFI.zip`, unzip, mount your intended EFI partition, and replace its existing EFI/OC and EFI/BOOT with the corresponding included folders. Do not make another full OC backup beside it on the small EFI partition. Preserve other vendor folders such as Microsoft. Reboot through that EFI. The complete config contains the same fixed generated identity already committed to this repository.

Smaller manual change preserving your current config/identity: download `WhateverXe-0.8.7-Yoga-OLED-Kext.zip`, replace `EFI/OC/Kexts/WhateverXe.kext`, and add **`-wex-edp-keep -wex-edp-blank`** to your current boot arguments. Remove `-wex-edp-softsleep` if still present. Keep AMFIAnchor + its injector enabled, AMFIPass Mod disabled, SIP 03080000, and Resolution=Max. Reboot. A kext swap alone without the two boot arguments is not the intended test.

The full EFI also re-enables the repository's existing AuxDim.kext with `-auxdimctl` for the known OLED brightness mechanism. If using the smaller manual change, enable your existing AuxDim entry and restore `-auxdimctl` if you want the same brightness setup. Do not update AuxDim to a different backend/version as part of this switch.

## What is changed

- Mailbox 5 EDID selection handles the base-block-only firmware case.
- Firmware link preservation follows its actual lane rate/depth; it does not assume old hard-coded caps.
- `-wex-edp-keep` preserves the firmware-trained panel link at startup/scaled mode changes where the guarded decision permits it.
- `-wex-edp-blank` blanks scanout for display sleep without tearing down the kept link. This differs from the original custom 0.7.0 AUX soft-sleep implementation.
- Combo PHY/display core and Intel TCON state restoration from the fork are included. Native retraining/panel-cycle paths exist in the fork but the chosen keep argument suppresses its initial panel cycle.
- Existing ACPI, CPU/USB/Bluetooth settings and lid/hibernation workaround remain from this repository. No global NVRAM reset or package installer is involved in this switch.

The Tahoe framebuffer in Graphics 0.4.5 and 0.4.6 has identical Git blob `2fb32ceff542e98e82fcb433c70c93a05f8511bb` and SHA256 `115a4616e862228a8c82df6e52ba41ac02b9750f116352ff3575aadcc950888e`. The donor-specific keep entry/prologue and same-mode call paths are checked against that actual binary; no old 0.4.0 offsets were guessed or guards disabled.

## Expected OS / limits

Intel Tahoe 26.7+, this Yoga i7-13700H/A7A0/1920x1200 OLED. The fork author's physical results were on an Alder Lake Lenovo with Graphics 0.4.5; this 0.8.7 port has **not been boot-tested on your laptop**. It is the next test after official failed your OLED, not a confirmed hardware fix.

Try native OLED boot first, then brightness, scaling, display sleep, external output and existing hibernation. Keep the lid watcher in place; don't assume full system sleep is fixed. The original custom watermark relaxations (0005–0009) are not blindly carried forward; demanding scaled modes remain unqualified. Do not use DSC/Type-C override arguments from another laptop.

If this fails, the external monitor may remain usable. The separate current Revert.command restores the original 0.7.0 + Graphics 0.4.0 stack from your existing local migration record; its new version detects manual package installs. Do not copy the old 0.7.0 EFI alone while leaving Graphics 0.4.6 installed.

No Apple driver payload is redistributed. The build uses pinned source/SDK/Lilu, runs CPU tests and exact-donor checks, and ships a compiled RELEASE kext. See provenance.json and cpu-tests.json for exact commits, binary hashes, passed/skipped boundaries. Compile/CPU tests do not establish OLED hardware behavior.
