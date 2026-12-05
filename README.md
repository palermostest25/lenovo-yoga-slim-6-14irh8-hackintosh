# Lenovo Yoga Slim 6 14IRH8 — macOS Tahoe

**[Download the full EFI](https://github.com/palermostest25/lenovo-yoga-slim-6-14irh8-hackintosh/releases/latest/download/Yoga-EFI.zip)** · [Release notes](https://github.com/palermostest25/lenovo-yoga-slim-6-14irh8-hackintosh/releases/latest)

For the **Core i7-13700H** model with **Intel Iris Xe (8086:A7A0)** and the **1920×1200 internal OLED**. The owner confirmed this exact OpenCore configuration works on their Yoga running **macOS Tahoe 26.7.2**. It pairs **WhateverXe 0.8.7 with the Yoga OLED patches** and **WhateverXe Graphics 0.4.6**.

## Update an existing installation from Windows

1. Download and extract `Yoga-EFI.zip`.
2. Open the EFI partition you actually boot macOS from. Replace its `EFI\OC` folder with the new `OC` folder from the ZIP. Leave `EFI\Microsoft` in place.
3. Reboot into macOS through OpenCore.

If **Graphics 0.4.6** is already installed, the EFI copy is the whole update. If you are coming from the legacy **0.7.0 / Graphics 0.4.0** setup, boot through the new EFI and install Graphics 0.4.6 as described below. The ZIP has the repository's fixed generated MacBookPro16,2 identity. If your current EFI uses a different identity that you want to keep, carry over the existing `PlatformInfo > Generic` values before replacing it.

## Install macOS from USB

1. Prepare a macOS Tahoe installer USB. Mount its EFI partition and copy the ZIP's `EFI` folder to the root. You should see `EFI/BOOT/BOOTx64.efi` and `EFI/OC/config.plist`.
2. Pick the USB in the Lenovo boot menu and install macOS using OpenCore. Boot the installed system through that same EFI.
3. Open the upstream Graphics 0.4.6 package in macOS, finish installation, and reboot through the new EFI. [Download WhateverXe Graphics 0.4.6](https://github.com/b00t0x/WhateverXe-Graphics/releases/download/v0.4.6/WhateverXe-Graphics-0.4.6.pkg)
4. To boot without the USB, copy `OC` and `BOOT` into the target drive's `EFI` folder while preserving the other folders there.

The ZIP contains the full OpenCore EFI. The macOS installer and the Graphics package come separately.

## Graphics and sleep

- The internal OLED uses the link trained by Lenovo's firmware. The Yoga patch uses the existing 0.8.7 mode switch hook, and the included config sets `-wex-edp-keep`, `-wex-edp-blank` and `-auxdimctl`. Keep OpenCore's `UEFI > Output > Resolution` at `Max`.
- The EFI includes AMFIAnchor 0.1.2 and its injector for Graphics 0.4.6. Keep the kext and Graphics package paired. The stock 0.8.7 build left this Yoga's OLED black.
- The patch supports blanking the display while keeping its link and includes fixes for scaled resolutions. Full system sleep and long wake cycles remain unconfirmed on the current build. The existing lid/hibernation workaround is available separately. [Lid watcher](tools/Install-Lid-Hibernate.command)
- The EFI retains the Yoga USB map and the Intel AX211 Bluetooth setup. Thunderbolt and AirDrop remain unsupported.

If **Sleep** is greyed out in the Apple menu, run `sudo pmset -a disablesleep 0` in Terminal. If you previously installed the lid/hibernation workaround, stop it and prevent it from restarting before changing the setting. The workaround also sets `hibernatemode 25`. Use `hibernatemode 0` if you want to try sleep in RAM.

```sh
sudo launchctl disable system/local.lid-hibernate
sudo launchctl bootout system/local.lid-hibernate
sudo pmset -a disablesleep 0
sudo pmset -a hibernatemode 0
```

If `bootout` reports the service is already unloaded, continue with the `pmset` commands.

## Future WhateverXe updates

GitHub Actions checks weekly for a new published WhateverXe release. To check immediately, open **Build a WhateverXe update** and select **Run workflow**. If the upstream release supports the same Graphics package and the Yoga patches apply and compile, the run provides a full EFI under **Artifacts**. Candidates need a laptop boot before promoting them to stable. [Build a WhateverXe update](https://github.com/palermostest25/lenovo-yoga-slim-6-14irh8-hackintosh/actions/workflows/graphics-candidates.yml)

You can build a compatible candidate yourself. If the run reports a different Graphics requirement, a patch conflict, or a build failure, that release needs a manual port before it can be used. For routine updates, download a stable EFI and repeat the Windows copy steps.

The current source pins and patch series live in [`oc-drop/`](oc-drop/). For the legacy WhateverXe 0.7.0 setup, use its matching 0.4.0 release. [Legacy EFI](https://github.com/palermostest25/lenovo-yoga-slim-6-14irh8-hackintosh/releases/tag/v0.2.0-reinstall.run-47503099350-1)

## Credits

Thanks to b00t0x for WhateverXe, WhateverXe Graphics and AMFIAnchor, instinct457 and nickk19 for the OLED work and AuxDim, and Thatisjigen and retropineaple for the scaling fixes. Thanks to Acidanthera and the other OpenCore and kext maintainers. [WhateverXe](https://github.com/b00t0x/WhateverXe) · [OLED fork](https://github.com/instinct457/WhateverXe/tree/display13-edp-keep-086) · [OpenCore](https://github.com/acidanthera/OpenCorePkg)
