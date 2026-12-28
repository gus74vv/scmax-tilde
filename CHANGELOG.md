# Changelog

All notable changes to `scmax~` are documented here. The format is based
on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and the
project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html)
for 0.x releases (breaking changes may still occur).

## [0.4.0] - 2026-12-28

### Added

- `@postraw 0/1`: when set, the `post` outlet emits plain symbols (no
  `post` selector) with the `-> ` result marker stripped, so `postln`
  data can be routed to other Max objects without `[route]`/`[regexp]`.
  The Max console mirror is unaffected; `error` outlet unchanged.
- `info` reports the audio history size (`histFrames`) and the largest
  cursor lag observed (`maxLag`), in samples.

### Changed (optimization pass — audio history path)

- `copyToHistory` writes one copy per bus per block (the previous double
  write, `histFrames` apart, is gone); `pullChunk` reads windows that
  cross the history boundary in two segments. Measured in Max: `hist`
  segment 24.1 → 9.3 µs/block, `pull` 32.4 → 16.2 µs/block.
- Lazy-zero for untouched buses: `copyToHistory` no longer `memset`s the
  62 served buses no UGen wrote; a per-bus block-validity ring
  (`histValid`) lets `pullChunk` emit silence for invalid blocks per
  block segment, never stale data. Idle CPU with the server booted:
  3–4% → 1% (Max meter).
- `histFrames` stays at 4096: measured `maxLag` of 1536 samples (24
  blocks) with two instances running, above the 1024-frame window, so a
  smaller history would have underrun. `maxLag` ignores unreset
  (`pos == 0`) startup cursors, whose lag is stream age, not drift.

## [0.3.0] - 2026-12-28

### Added

- Context-menu **Regenerate index**: rewrites the call-aid index from the
  current VM state (the index still writes itself when missing).
- Manual smoke checklist in `docs/SMOKE.md` for release verification
  in Max.
- `CHANGELOG.md` and a CI workflow that checks `external/scmax.cpp`
  is in sync with `tools/gen_scmax.py` and runs the editor tests.

### Changed

- `external/build.sh` honours `SC_ROOT` (default
  `../vendor/supercollider`), like `external/sc.mk`.
- Development notes (`docs/SPIKE.md`, `docs/PROVENANCE.md`) are now
  local-only; public docs are `README.md`, `docs/BUILD.md`,
  `docs/MESSAGES.md` and `docs/SMOKE.md`.

### Fixed

- Package metadata: `package-info.json` website points to
  `gus74vv/scmax-tilde`; `Info.plist` text is in English with the
  `GPL-3.0-only` identifier. Restored `x64` alongside `aarch64` in
  the declared platforms — Max 9 rejects an `aarch64`-only list
  ("64-bit architecture unsupported") even though the binary is
  arm64-only.
- Index generation reports as `scmax~ index:` instead of the leftover
  `sc_code index:` branding from the pre-merge editor.

## [0.2.1] - 2026-12-28 (pre-release)

### Fixed

- Completion pool is populated on the first keystroke (class names
  were missing until a dot was typed and deleted).

### Added

- Clicking the title bar outside the status dot toggles
  `@serverstatus` (live server counters on/off; default stays 0).
- `webhelp` / `⌘⇧D` prefers the local SCDoc-rendered HTML under
  `~/Library/Application Support/SuperCollider/Help`, falling back
  to online `doc.sccode.org`.

## [0.2.0] - 2026-12-27 (pre-release)

First public pre-release: `sc3~` (engine) and `sc_code` (editor)
merged into a single `scmax~` box — eval and audio in one object,
per-instance buses on a shared engine, title bar with engine state,
local-first `webhelp`, and the headless test gate ported from
sc3-tilde.
