# Lenovo Yoga Slim 6 14IRH8 EFI

Read [README.md](README.md) first. The main `EFI/` folder is the stable macOS Tahoe 26.7.2 configuration for the i7-13700H, Iris Xe `8086:A7A0`, 1920×1200 OLED model.

- Keep the firmware-trained internal panel link. Channel equalization has failed on this OLED when retraining. The current patch series in `oc-drop/patches/` uses the stock Display13 modeset hook. Preserve that single hook and OpenCore's `UEFI > Output > Resolution = Max`.
- Keep the fixed generated MacBookPro16,2 identity in published EFI downloads. It is intentional and remains stable. Do not collect real hardware identifiers.
- Pair WhateverXe with the Graphics version recorded in `oc-drop/current.json`. Driver hooks depend on the exact donor. Review the hooks when the package changes. Redirect downloads to the upstream Graphics package rather than bundling Apple binaries.
- Validate config changes with OpenCore 1.0.x `ocvalidate`. Preserve any existing personalized values when editing a live EFI. Keep one change per hardware test boot and avoid full OC copies on the live EFI partition.
- A build is a candidate until the owner confirms it on the Yoga. Publish stable releases as a single ZIP containing the confirmed `EFI/BOOT` and `EFI/OC` folders.
- Keep the existing lid/hibernate workaround available. Full system sleep and long wake cycles still require hardware confirmation.

The older 0.7.0 / Graphics 0.4.0 build is preserved at tag `v0.2.0-reinstall.run-47503099350-1`. Its patch series and experimental migration tools remain for reference. Tests for those tools use the original EFI from that revision.
