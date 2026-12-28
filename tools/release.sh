#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-only
# release.sh — build a staged release zip for scmax~. No tagging, no upload:
# the push / tag / `gh release` step stays manual (see docs/SMOKE.md).
#
#   tools/release.sh 0.3.0
#
# Produces dist/scmax-<version>.zip + dist/scmax-<version>.zip.sha256
# after the full headless gate, a staged bundle build, and the bundle
# gates (check_bundle.sh --self-contained, check_flat_symbols.py).
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

[[ $# -eq 1 ]] || {
  echo "usage: tools/release.sh <version>   (e.g. tools/release.sh 0.3.0)" >&2
  exit 2; }
VERSION="$1"
[[ "$VERSION" =~ ^[0-9]+\.[0-9]+\.[0-9]+$ ]] || {
  echo "ERROR: version must be X.Y.Z, got: $VERSION" >&2; exit 2; }
command -v zip >/dev/null || { echo "ERROR: zip not found" >&2; exit 1; }

# Clean tree: a release zip must match a commit exactly.
[[ -z "$(git status --porcelain --untracked-files=all)" ]] || {
  echo "ERROR: working tree is not clean (commit or stash first)" >&2
  git status --short >&2; exit 1; }

# The version lives in tools/gen_scmax.py; the generated .cpp must match.
VER_CPP="$(sed -n 's/^#define SCMAX_VERSION "\(.*\)"/\1/p' external/scmax.cpp)"
[[ "$VER_CPP" == "$VERSION" ]] || {
  echo "ERROR: external/scmax.cpp is v$VER_CPP, expected v$VERSION" >&2
  echo "       (bump SCMAX_VERSION in tools/gen_scmax.py and regenerate)" >&2
  exit 1; }

# Generated file must be in sync (ide_themes.h depends on the local SC IDE
# config, so it is restored instead of checked, like in CI).
python3 tools/gen_scmax.py
git diff --exit-code -- external/scmax.cpp || {
  echo "ERROR: external/scmax.cpp is out of sync with tools/gen_scmax.py" >&2
  exit 1; }
git checkout -- external/ide_themes.h

echo "== headless gate"
make -C external test

echo "== staged bundle build (SCMAX_PKGDIR=dist, nothing installed)"
SCMAX_PKGDIR="$ROOT/dist" ./external/build.sh

PKG="$ROOT/dist/scmax"
[[ -d "$PKG/externals/scmax~.mxo" ]] || {
  echo "ERROR: staged package missing at $PKG" >&2; exit 1; }
grep -q "\"version\" : \"$VERSION\"" "$PKG/package-info.json" || {
  echo "ERROR: $PKG/package-info.json does not carry version $VERSION" >&2
  exit 1; }
external/check_bundle.sh "$PKG/externals/scmax~.mxo" arm64 11.0 --self-contained
python3 external/check_flat_symbols.py "$PKG/externals/scmax~.mxo/Contents/MacOS/scmax~"

ZIP="$ROOT/dist/scmax-$VERSION.zip"
rm -f "$ZIP" "$ZIP.sha256"
(cd dist && zip -qr "scmax-$VERSION.zip" scmax)
(cd dist && shasum -a 256 "scmax-$VERSION.zip" > "scmax-$VERSION.zip.sha256")

echo "== staged release"
ls -lh "$ZIP" "$ZIP.sha256"
cat "$ZIP.sha256"
echo "Next (manual): verify with docs/SMOKE.md, push, annotated tag v$VERSION,"
echo "then publish the zip + .sha256 with 'gh release create'."
