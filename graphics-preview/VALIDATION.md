# Validation boundaries

Release checks cover Python/shell syntax, real upstream SHA256 downloads, archive traversal/symlink rejection, original and transformed plist schema, kext files/dependencies, identity/data/unrelated-file preservation, idempotence, fail-closed transformations, and release ZIP structure/checksums. CI repeats offline tests on Linux and macOS (including plutil on macOS) and runs OpenCore 1.0.8 ocvalidate against both configs.

No physical laptop, diskutil mount/write, administrator package installation, AuxKC rebuild, kernel loading, panel, brightness, sleep, hibernation or app testing was performed by the agent. Disk discovery and phase checks are simulated in tests. The original OpenCore binary does not expose its exact release version, so 1.0.8 validation establishes schema validity, not exact binary matching. Fallback not built/included. No stable compatibility claim.
