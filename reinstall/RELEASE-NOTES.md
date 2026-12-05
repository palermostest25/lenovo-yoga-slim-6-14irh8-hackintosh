**Complete EFI download for reinstalling macOS on the Lenovo Yoga Slim 6 14IRH8.** Download Lenovo-Yoga-Slim6-Known-Good-EFI.zip; the full EFI folder is inside and its generated MacBookPro16,2 identity is already filled in. No config.plist editing is required.

This uses the original working OLED graphics setup: custom WEX 0.7.0 with eleven patches, AMFIPass Mod, AuxDim and Graphics 0.4.0. It is separate from the optional official-WEX preview/updater. ACPI, USB, Bluetooth, CPU settings, Resolution=Max and original SIP/boot arguments are preserved.

Copy the EFI folder onto your macOS USB installer's EFI partition, boot it and install Intel macOS Tahoe (known baseline 26.7.2). After booting installed macOS through this EFI, double-click Install-Known-Good-Graphics.command. It downloads/opens the matching upstream Graphics 0.4.0 package; complete the normal macOS installer and reboot. The macOS installer itself and Apple-derived Graphics payloads are not bundled.

The identity is freshly generated and deliberately committed at the owner's request. It is fixed across downloads and not extracted from the laptop. It may differ from the owner's current installation identity. No real hardware serial/MAC was read. The remaining EFI is the previous repository baseline; the agent has not boot-tested the new generated identity or performed a macOS reinstall. Existing system-sleep/Thunderbolt limitations remain.

Validation: OpenCore 1.0.8 config schema; enabled kext paths/dependencies; original custom graphics binary hashes; complete archive readback, identity population, executable launcher, all EFI file hashes and release checksums. Exact original OpenCore binary release is unknown. See README-FIRST.md in the archive for short setup instructions.
