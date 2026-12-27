# Vendored SuperCollider — pin

The build links against a pre-built SuperCollider, kept as a local clone
under `vendor/supercollider/` (never committed; see `.gitignore`). The
runtime bundle is self-contained — this is build-time only.

## Pin

- Tag: **Version-3.14.1**
- Commit: `426edf6` (merge of `Version-3.14.1` into `main`)
- Remote: https://github.com/superCollider/supercollider

## Clone and build

```sh
git clone --recurse-submodules https://github.com/superCollider/supercollider vendor/supercollider
git -C vendor/supercollider checkout Version-3.14.1
external/scripts/build_sc.sh          # configure + build into vendor/supercollider/build
external/scripts/build_sc.sh --check  # verify the artifacts already there
```

`build_sc.sh` builds arm64 only, deployment target 11.0. `external/sc.mk`
takes the headers and static libs from `../vendor/supercollider/build`
(relative to `external/`); override with `SC_ROOT=<path>` to use another
checkout instead.
