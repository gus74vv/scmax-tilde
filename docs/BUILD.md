# Build — scmax~

## Prerequisites

- macOS Apple Silicon, Xcode Command Line Tools.
- Max 9 with the **max-sdk** package installed:
  `~/Documents/Max 9/Packages/max-sdk/source/max-sdk-base`.
- SuperCollider 3.14.1 at `/Applications/SuperCollider.app` (**build-time
  only**: the payload shipped inside the `.mxo` is staged from it).
- A pre-built vendored SuperCollider at `vendor/supercollider` (pinned
  Version-3.14.1; clone and build once, see [`vendor/PIN.md`](../vendor/PIN.md)).
  It is *read* via `SC_ROOT` (default `../vendor/supercollider`), honoured
  by both `external/sc.mk` and `external/build.sh`; override with
  `SC_ROOT=<path>`. The runtime does not need it: the bundle is self-contained.

## Bare binary

```sh
python3 tools/gen_scmax.py          # regenerate external/scmax.cpp
cd external && make build/scmax~    # -> external/build/scmax~
```

## Bundle + install

```sh
./external/build.sh                 # -> ~/Documents/Max 9/Packages/scmax/
SCMAX_PKGDIR=/tmp/scmax ./external/build.sh   # different destination
SC_ROOT=/path/to/supercollider ./external/build.sh   # different vendored SC
```

`build.sh`: libsndfile from SC.app → `make build/scmax~` → build the `.mxo`
→ `scripts/stage_bundle.sh` (payload: class library, `.scx`, sounds,
`SCMaxCompat`, `licenses`, libsndfile) → ad-hoc signing + verification →
copy the package to `Packages/scmax/` (externals + help + licenses +
package-info.json). `phase1/compat/SCMaxCompat` and `licenses/` live in
this repo (verbatim from `../sc`); the build only *reads* the pre-built
vendored SC.

## Gates

```sh
make -C external test               # headless gate (no Max)
external/check_bundle.sh ~/Documents/Max\ 9/Packages/scmax/externals/scmax~.mxo arm64 11.0 --self-contained
python3 external/check_flat_symbols.py ~/Documents/Max\ 9/Packages/scmax/externals/scmax~.mxo/Contents/MacOS/scmax~
```

- `make test`: `engine_test` (48 kHz and 44.1 kHz), `multi_test`,
  `threadbus_logic_test`, `selfcontained_test` and the 16 editor tests
  (`editor_test`) — ported verbatim from `../sc @ e67ee56`.
- `check_bundle.sh`: a single slice (arm64), minos, ad-hoc signature that
  verifies, no dependencies outside macOS/Max/the bundle, complete payload.
- `check_flat_symbols.py`: flat symbols Max must export.

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| `missing $SC_ROOT/build` | The vendored SC is not built (default `../vendor/supercollider`) |
| `no Max SDK at …` | Missing max-sdk package or wrong `MAX_SDK` |
| `missing Frameworks/libsndfile.dylib` | Run `make Frameworks/libsndfile.dylib` in `external/` |
| `redefinition of 'ps_free'` in `jpatcher_syms.c` | Compiled as C++; it must be C (already in the Makefile) |
| Help does not reflect a change in `upstream/` | Regenerate with `python3 tools/make_help.py` and rebuild |
