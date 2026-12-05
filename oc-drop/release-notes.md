From Windows, extract the ZIP and replace `EFI\OC` on the EFI partition you boot macOS from. Keep Graphics **0.4.6** installed.

This build keeps the Yoga OLED firmware link through 0.8.7’s existing mode hook. It includes the fork’s EDID and display blanking fixes and the Yoga’s scaling fixes. The prior build could hook the same driver function twice. The changes have yet to boot on the physical Yoga.
