Full EFI for the Lenovo Yoga Slim 6 14IRH8 with the i7-13700H and 1920×1200 OLED. This release uses the exact `OC` folder the owner confirmed on their Yoga, paired with the existing `BOOT` files.

- **From Windows**, extract `Yoga-EFI.zip` and replace `EFI\OC` on your macOS boot partition. Keep Graphics **0.4.6** installed.
- **For a fresh macOS installation**, copy the complete `EFI` folder to your installer USB's EFI partition. Install Graphics 0.4.6 after booting the installed system through OpenCore. [Graphics 0.4.6 package](https://github.com/b00t0x/WhateverXe-Graphics/releases/download/v0.4.6/WhateverXe-Graphics-0.4.6.pkg)

Includes WhateverXe **0.8.7** with the Yoga OLED link, scaling and display blanking patches, plus AMFIAnchor **0.1.2** and AuxDim. The owner's Yoga failed to wake from system sleep with `hibernatemode 0`. Use `sudo pmset -a disablesleep 1` to avoid the failed wake. [Setup and update instructions](https://github.com/palermostest25/lenovo-yoga-slim-6-14irh8-hackintosh#readme)
