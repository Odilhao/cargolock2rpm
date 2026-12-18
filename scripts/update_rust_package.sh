#!/bin/bash
# Update (or add) a Rust-bearing package in a Foreman packaging repo
# (pulpcore-packaging / foreman-packaging style), npm2rpm's
# add_npm_package.sh equivalent for crates.
#
# Usage: update_rust_package.sh <package> <version> [mode]
#
#   mode: update (default) | scratch
#         update - regenerate artifacts, fetch crates, annex, commit
#         scratch - also run `obal scratch <package>`
#
# Environment:
#   CARGOLOCK2RPM  path to the cargolock2rpm CLI (default: from PATH)
#
# Example:
#   scripts/update_rust_package.sh python-pydantic-core 2.50.5
set -euo pipefail

PACKAGE=$1
VERSION=$2
MODE=${3:-update}
SCRIPT_DIR=$(cd "$(dirname "$0")" && pwd)

command -v git > /dev/null
CARGOLOCK2RPM="${CARGOLOCK2RPM:-cargolock2rpm}"
command -v "$CARGOLOCK2RPM" > /dev/null || {
    echo "cargolock2rpm not found; pip install cargolock2rpm" >&2
    exit 1
}

# locate the package directory
for base in packages packages/foreman packages/plugins; do
    if [ -d "$base/$PACKAGE" ]; then
        PACKAGE_DIR="$base/$PACKAGE"
        break
    fi
done
[ -n "${PACKAGE_DIR:-}" ] || { echo "package dir for $PACKAGE not found" >&2; exit 1; }
SPEC_FILE="$PACKAGE_DIR/$PACKAGE.spec"
test -f "$SPEC_FILE" || { echo "no spec at $SPEC_FILE" >&2; exit 1; }

echo "==> $PACKAGE_DIR (mode: $MODE)"

# 1. download the sdist and extract Cargo.lock
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
SRC_URL=$(grep -m1 '^Source0:' "$SPEC_FILE" | awk '{print $2}')
# expand common macros in the URL
PYPI_NAME=$(grep -m1 '%{srcname}\|%{pypi_name}\|%{name}' "$SPEC_FILE" | head -1 || true)
SRC_URL=${SRC_URL//\%\{version\}/$VERSION}
SRC_URL=$(echo "$SRC_URL" | sed -e "s/%{srcname}/$(echo "$PACKAGE" | sed 's/^python-//; s/python[0-9.]*-//')/g")
echo "==> fetching sdist: $SRC_URL"
curl -sL "$SRC_URL" -o "$WORK/sdist.tar"
FILE_OPTS=-z
tar tzf "$WORK/sdist.tar" > /dev/null 2>&1 || FILE_OPTS=
# find the Cargo.lock inside the sdist
LOCK_PATH=$(tar t$FILE_OPTS -f "$WORK/sdist.tar" | grep -E '(^|/)Cargo.lock$' | head -1)
[ -n "$LOCK_PATH" ] || { echo "no Cargo.lock in sdist" >&2; exit 1; }
tar x$FILE_OPTS -f "$WORK/sdist.tar" -C "$WORK" "$LOCK_PATH"
LOCKFILE="$WORK/$LOCK_PATH"
echo "==> using $LOCKFILE"

# 2. generate artifacts + 3. fetch crates
"$CARGOLOCK2RPM" generate --lockfile "$LOCKFILE" \
    --name "$PACKAGE" --version "$VERSION" -o "$PACKAGE_DIR"
"$CARGOLOCK2RPM" fetch "$PACKAGE_DIR/$PACKAGE-$VERSION-cargo-checksums.txt" \
    --dir "$PACKAGE_DIR" --lockfile "$LOCKFILE"

# 4. commit: manifest to git, crates to annex
cd "$PACKAGE_DIR"
git add "$PACKAGE-$VERSION-cargo-checksums.txt"
find . -maxdepth 1 -name '*.crate' -exec git annex add {} +

# note about spec edits: sources.inc / prep.snippet were written to the
# package dir — merge their content into the spec (SourceN list and %prep).
echo ""
echo "Artifacts written to $PACKAGE_DIR:"
ls -1 "$PACKAGE-$VERSION-cargo-checksums.txt" sources.inc prep.snippet 2>/dev/null
echo ""
echo "TODO before committing:"
echo "  1. merge sources.inc Source lines into $SPEC_FILE"
echo "  2. ensure %prep calls %cargolock2rpm_prep (+ %cargo_vendor_manifest)"
echo "  3. BuildRequires: rust-toolset cargolock2rpm-macros"
echo "  4. %files: %license cargo-vendor.txt"
echo "  5. git add $SPEC_FILE && git commit"

if [ "$MODE" = "scratch" ]; then
    echo "==> obal scratch $PACKAGE"
    cd "$SCRIPT_DIR/.."
    obal scratch "$PACKAGE"
fi
