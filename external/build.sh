#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# build.sh — scmax~ spike: builds scmax~.mxo (editor + engine, self-contained
# payload) and installs it in the Max Library (SCMAX_OUTDIR overrides).
#   ./build.sh
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$HERE"

MAXSDK="${MAX_SDK:-$HOME/Documents/Max 9/Packages/max-sdk/source/max-sdk-base}"
OUTDIR="${SCMAX_OUTDIR:-$HOME/Documents/Max 9/Library}"
MINOS="${SC3_MINOS:-11.0}"
ARCH="${SC3_ARCH:-arm64}"
VER="${SCMAX_VERSION:-$(sed -n 's/^#define SCMAX_VERSION "\(.*\)"/\1/p' scmax.cpp)}"
BUILD="$HERE/build"
BIN="$BUILD/scmax~"
BUNDLE="$OUTDIR/scmax~.mxo"

[[ -d "$MAXSDK/c74support/max-includes" ]] || {
  echo "ERROR: no Max SDK at $MAXSDK (MAX_SDK?)" >&2; exit 1; }
[[ -d ../../sc/vendor/supercollider/build ]] || {
  echo "ERROR: missing ../../sc/vendor/supercollider/build (build-time only)" >&2; exit 1; }

echo "== scmax~ v$VER"
echo "   SDK : $MAXSDK"
echo "   SC  : ../../sc/vendor/supercollider (build-time only)"
echo "   arch: $ARCH (minos $MINOS) -> $BUNDLE"

make -s "$HERE/Frameworks/libsndfile.dylib" MAX_SDK="$MAXSDK"
make -s build/scmax~ MAX_SDK="$MAXSDK" SC3_ARCH="$ARCH" SC3_MINOS="$MINOS"

rm -rf "$BUNDLE"
mkdir -p "$BUNDLE/Contents/MacOS"
cp "$BIN" "$BUNDLE/Contents/MacOS/scmax~"
sed -e "s/@VERSION@/$VER/g" Info.plist.in > "$BUNDLE/Contents/Info.plist"
printf 'iLaXmax2' > "$BUNDLE/Contents/PkgInfo"

scripts/stage_bundle.sh "$BUNDLE" "$ARCH" "${SC_APP:-/Applications/SuperCollider.app}"

codesign --force --deep --sign - "$BUNDLE"
codesign --verify --strict "$BUNDLE"

echo "   -> $BUNDLE"
file "$BUNDLE/Contents/MacOS/scmax~"
du -sh "$BUNDLE" | sed 's/^/   size: /'
