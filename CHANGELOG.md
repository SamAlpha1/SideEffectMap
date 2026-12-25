# Changelog

All notable changes to SideEffectMap are documented in this file.

## [0.1.0] - Unreleased

### Added

- Before/after directory snapshots around one command run without a shell.
- Deterministic map of created, modified, and deleted regular files.
- JSON report with exit code, duration, timeout state, stdout, and stderr.
- Before/after hashes, sizes, and modes for changed files, plus an effects_sha256 fingerprint.
- Exclude patterns for generated paths and default ignores for dependency and VCS directories.
- Fail-on-change mode for CI, with exit code 10 when a write is found.
- No runtime dependencies and no daemon.
