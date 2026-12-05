# Install and revert

Official WhateverXe 0.8.7 + Graphics 0.4.6 for this Lenovo on Intel macOS Tahoe 26.7+. This is a hardware-untested preview. Existing repository EFI remains unchanged.

## Install

1. Double-click **Install-Graphics.command**.
2. Choose your EFI from the numbered list, then answer **y** to install on the displayed macOS installation. Enter your administrator password when macOS asks.
3. When it finishes, reboot through that EFI into the same macOS installation.
4. Double-click **Install-Graphics.command** again. It resumes the package installation; answer **y**, then reboot when it finishes.

No typed MAIN/MAIN ROOT/device-confirmation phrases, no initial menu. Internal and external targets work the same way. Backups, downloads and file verification happen automatically. Nothing reboots automatically.

## Revert

Double-click **Revert.command** and answer **y**. It finds the latest backup for the current macOS installation and its recorded EFI automatically. If the new Graphics package was attempted, it reinstalls the cached original Graphics 0.4.0 and rebuilds AuxKC through that installer; then it restores the original OC/BOOT. Reboot manually afterward. If the package was never attempted, it only restores EFI. Other EFI vendor folders such as Microsoft are preserved.

An external monitor can help if the internal panel is black, but neither external output nor a usable desktop is guaranteed. Keep independent bootable recovery media and a full backup. Real hardware downgrade/recovery has not been tested. A failed package restore stops before replacing EFI; do not reboot a partially restored stack.

## If preview 2 stopped at “Copy verification failed”

Use this new archive. Run **Install-Graphics.command**, select the same EFI, and answer **y**. It restores the recorded interrupted attempt before retrying the installation, without another confirmation. Or run **Revert.command** to return to the original setup and stop there.

The copy implementation now avoids extended-attribute copying to FAT, recognizes Finder metadata separately from boot files, and verifies every new kext before replacing any active kext. Hash checks remain automatic; you do not need to compare hashes yourself. The exact cause on your laptop has not been established from the screenshot. CI exercises a real FAT disk image on macOS.

## Details and optional tools

- Python 3.9+ is required. The script never installs on your laptop remotely.
- Original Graphics 0.4.0 is cached before EFI changes. Apple-derived packages are downloaded directly from pinned upstream assets; none is redistributed in this archive.
- Backups/state are private at `~/Library/Application Support/YogaGraphics/migration-*/`. Keep these; do not publish them. Retain your original EFI on separate bootable media as well.
- The first migration replaces custom WEX 0.7.0 with unmodified official 0.8.7; installs AMFIAnchor 0.1.2 and its injector, disables AMFIPass Mod, removes custom keep/softsleep args, and changes configured SIP from 030A0000 to upstream-required 03080000. AMFI stays enabled; the anchor grants trust to the supported signing hierarchy. Unrelated EFI/identity settings and lid watcher are preserved.
- Official brightness is the default. To use the existing legacy AuxDim on the first migration, run `./Install-Graphics.command efi --auxdim`. Revert before changing this choice after a migration; this release only prepares rollback from the known original baseline.
- For read-only diagnostics: **Inspect-Recovery.command** compares the recorded backup with live EFI; it may offer to mount the UUID-matched EFI read-only. It does not install or restore files. **Collect-Yoga-Graphics.command** collects hardware diagnostics with its companion JS file.
- Preview only: `./Install-Graphics.command efi --dry-run`. Compatible updates: `./Install-Graphics.command check`. Offline stage: `python3 graphics.py stage --source /path/to/EFI --output /path/to/NEW-EFI --ocvalidate /path/to/matching/ocvalidate`.
- Revert verifies the same OS UUID/build and the saved EFI UUID. After an OS update or without a usable desktop, manual recovery may be necessary. Original config settings reapply at the next original EFI boot; the scripts do not globally reset NVRAM.
- Manual recovery: boot independent recovery, locate the recorded EFI by UUID, archive the damaged OC/BOOT and restore those folders from verified `backup-EFI`. EFI alone does not undo Graphics/AuxKC. The pinned upstream [uninstaller](https://github.com/b00t0x/WhateverXe-Graphics/blob/85767abfcebaa200b4fee22a1a198d08c9bdb1b0/uninstall.sh) removes graphics and rebuilds AuxKC but does not restore the old stack. Recreating an isolated test OS is a clean reset.
- FAT updates are not atomic. Original kext folders and complete pre-revert backups are retained. For an interrupted rename or failed restore, use the independent backup rather than guessing which folders to delete.

Read **COMPATIBILITY.md** for the eleven-patch audit and **VALIDATION.md** for verification limits. OLED fallback is not built/included. Hardware tests still needed: cold boot/restart, Metal, brightness, scaling, display sleep, existing lid/hibernate, external outputs, djay/video and Wi-Fi/Bluetooth/USB/audio. Keep the existing hibernation workaround unless deliberately testing system sleep.
