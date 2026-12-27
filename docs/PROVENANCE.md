# Provenance — where each source came from

Isolated snapshot of `../sc` (gus74vv/sc3-tilde). `../sc` **is not modified**.
The generation sources live vendored under `upstream/` (copies of `../sc`
@ `e67ee56`); the SC vendor is a local pinned clone (`vendor/PIN.md`,
Version-3.14.1), not versioned.

## Snapshot used

- Origin repo: `../sc`, commit **`ee05295`** ("docs: Known limits —
  Splay with a lazy multichannel input expands past stereo").
- Origin versions: `sc3~` **0.16.5**, `sc_code` **0.9.14**.
- Snapshot date: 2026-12-25.
- Partial update (2026-12-26): `phase1/compat/SCMaxCompat/SystemOverwrites/8_SC3Routing.sc` and `10_Sc3ThreadBus.sc` synced verbatim with `../sc` @ **`e67ee56`** (`+ Synth` injects `\i_out`/`\out` from `SC3ThreadBus.defaultBus` when the args carry no bus). The rest of the snapshot stays at `ee05295`.

## Copied verbatim

| This repo | Origin in `../sc` |
|---|---|
| `external/sc_*.h`, `external/sc_*.cpp`, `external/sc_*.mm` | `external/sc_code/` (editor helpers; without `sc_code.cpp`) |
| `external/Sc3Engine.cpp`, `Sc3Engine.h`, `Sc3LangClient.h` | `external/` |
| `external/scripts/stage_bundle.sh`, `build_sc.sh` | `external/scripts/` |
| `external/check_bundle.sh`, `check_flat_symbols.py` | `external/` |
| `upstream/` (generation sources + helps) | `external/sc_code/`, `external/` @ `e67ee56` |
| `phase1/compat/SCMaxCompat/`, `licenses/` | `phase1/compat/`, `licenses/` |

## Generated / patched

| File | How it was obtained |
|---|---|
| `external/scmax.cpp` | `tools/gen_scmax.py` over `sc_code.cpp` + `sc3_tilde.cpp` body (see `docs/SPIKE.md`) |
| `external/sc.mk` | Copy with `SC_ROOT ?= ../vendor/supercollider` (before: `../vendor`) |
| `external/Info.plist.in` | Copy with `scmax~` bundle / `org.scmax.scmax` |
| `external/Makefile`, `external/build.sh` | New recipe, mirror of the `sc3~`/`sc_code` one |

## Synchronization

**Open** (see `IDEAS.md` → Open questions): when `Sc3Engine` or the editor
change in `../sc`, manual re-copy registering the origin commit here, or
freeze the spike version? Decide before the first re-copy.

## Local divergences (branch `feat/server-strip`, 2026-12-26)

The local copy of `external/Sc3Engine.{h,cpp}` is no longer identical to `../sc`:

- `Sc3EngineStatus` gained `numGraphs`, `numGroups`, `numSynthDefs`,
  `avgCPU`, `peakCPU` (the `scmax~` title bar strip).
- `advanceLocked` (the only render path) times `World_Run` and updates the
  `World` counters + `HiddenWorld::mGraphDefLib->NumItems()`.
- `external/sc.mk` adds `-I$(SC)/external_libraries/libsndfile` (required
  by `SC_HiddenWorld.h`).

Re-copying from `../sc` without re-applying these deltas loses the mode-line.
