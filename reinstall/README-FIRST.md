# Lenovo Yoga Slim 6 — complete known-good EFI

This archive contains the **complete EFI folder**, ready to copy. SMBIOS identity is already generated and filled in. You do not need to edit config.plist.

This is the original working graphics setup: custom WhateverXe 0.7.0 with the eleven OLED patches, AMFIPass Mod, AuxDim and matching **WhateverXe Graphics 0.4.0**. It is separate from the experimental stock-WhateverXe updater. Model: Yoga Slim 6 14IRH8, i7-13700H, 8086:A7A0, 1920x1200 OLED. Known baseline OS: Intel macOS Tahoe 26.7.2.

## Reinstall macOS

1. Create your macOS Tahoe USB installer as usual.
2. Mount the USB's EFI partition and copy the included **EFI** folder onto it. Its path should be `EFI/OC/config.plist`, not `EFI/EFI/OC/config.plist`.
3. Boot the USB through the laptop's boot menu and install macOS. Keep booting the installed macOS through this EFI afterward.
4. In the installed macOS, double-click **Install-Known-Good-Graphics.command**. It downloads and opens the matching upstream Graphics 0.4.0 package. Complete that normal installer and reboot.
5. Copy this EFI to your intended boot disk's EFI partition when ready. Preserve other vendors' EFI folders such as Microsoft. The included tools folder has the existing lid/hibernation setup and diagnostics if you want them.

Direct Graphics package if you prefer: https://github.com/b00t0x/WhateverXe-Graphics/releases/download/v0.4.0/WhateverXe-Graphics-0.4.0.pkg

This download does not include the macOS installer itself. The Graphics package is fetched from upstream rather than redistributed. No backup/restore software runs when you copy this EFI.

## Identity and limitations

The repo and archive now intentionally include one fixed **generated** MacBookPro16,2 identity (serial, MLB, UUID and locally administered ROM). These are not read from the owner's laptop. It is a fresh identity, not necessarily the same one as the current installation. Future downloads preserve the same generated values; rebuilding does not randomize them.

The EFI settings and binaries otherwise retain the previously working repository baseline. The new generated identity has not been boot-tested by the agent. Full system sleep and Thunderbolt remain problematic; use the existing hibernation workaround. The companion Graphics package must be **0.4.0**, not 0.4.6: the custom OLED hooks require that driver. Do not combine this EFI with the experimental stock profile's package.
