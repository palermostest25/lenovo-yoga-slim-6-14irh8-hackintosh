# Validation boundaries

Release checks cover Python/shell syntax, real upstream SHA256 downloads, archive traversal/symlink rejection, original and transformed plist schema, kext files/dependencies, identity/data/unrelated-file preservation, idempotence, fail-closed transformations, and release ZIP structure/checksums. CI repeats offline tests on Linux and macOS (including plutil on macOS) and runs OpenCore 1.0.8 ocvalidate against both configs.

No physical laptop, diskutil mount/write, administrator package installation, AuxKC rebuild, kernel loading, panel, brightness, sleep, hibernation or app testing was performed by the agent. Disk discovery and phase checks are simulated in tests. The original OpenCore binary does not expose its exact release version, so 1.0.8 validation establishes schema validity, not exact binary matching. Fallback not built/included. No stable compatibility claim.

Preview 2 adds five rollback fixture tests: baseline/tamper detection, OC/BOOT restore with Microsoft preservation, bad package refusal before cleanup, package failure stopping before EFI replacement with persistent retry state, and no-write/no-download revert preview. The old 0.4.0 pkg is actually downloaded and checked against published SHA256. Its installer source disables bundle version checks and rebuilds AuxKC in postinstall; cleanup scope is based on the reviewed upstream uninstall. No real downgrade or hardware recovery run.

Preview 3 adds strict metadata-vs-data regression tests, legacy backup normalization, read-only recovery inspection and an actual macOS FAT image test with quarantine xattrs. Previous CI only used the runner native filesystem, which missed the FAT failure mode.

Preview 4 simplifies the default entry point and confirmation flow, automatically selects only backups matching the current OS, and repairs a recorded interrupted EFI attempt before retrying. New fixtures run an internal-target install with exactly one selection and one yes/no prompt, and ensure backups from other OS installations are not selected. The first FAT CI attempt failed in the test harness because Darwin Python lacks os.setxattr; the fixture now uses the native xattr tool.

The actual FAT fixture reproduced extra AppleDouble sidecars from the old copy2 path. macOS can also attach metadata to newly created files, so the assertion checks all boot-file bytes and permits only positively recognized metadata extras, rather than demanding no metadata files exist. Actual payload corruption still fails.

Preview 5 adds cleanup-ownership, graphics-only rollback and nearly-full FAT-image regression tests. It removes the full OC duplication from the target filesystem and saves only changed graphics files/config off EFI.
