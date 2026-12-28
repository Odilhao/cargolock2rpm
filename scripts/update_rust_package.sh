#!/bin/bash
# Update (or add) a Rust-bearing package in a Foreman packaging repo
# (pulpcore-packaging / foreman-packaging style), npm2rpm's
# add_npm_package.sh equivalent for crates.
#
# EXAMPLE / PILOT tooling — the spec SourceN merge and %prep integration
# remain manual (printed as TODOs); this script stages everything else.
#
# Usage: update_rust_package.sh [--ci] <package> <version> [mode]
#
#   mode: update (default) | scratch
#         update  - regenerate artifacts, fetch crates, annex (no commit;
#                   see the printed TODOs if the spec is not yet converted)
#         scratch - also run `obal scratch <package>`
#
#   --ci: fully automated mode for packages ALREADY converted to per-crate
#         vendoring (spec carries '# BEGIN cargolock2rpm sources' markers).
#         Runs cargolock2rpm update-spec for the mechanical SourceN merge,
#         removes stale sources, and stages everything for the caller to
#         commit (CI workflows commit via their own PR machinery, like
#         pulpcore-packaging's generate-package-list.yml bump-rpms job).
#         Fails loudly if the spec lacks the markers — first-time
#         conversion stays a manual/pilot operation.
#
# Environment:
#   CARGOLOCK2RPM  path to the cargolock2rpm CLI (default: from PATH)
#
# Example:
#   scripts/update_rust_package.sh python-pydantic-core 2.50.5
#   scripts/update_rust_package.sh --ci python-pydantic-core 2.50.5
set -euo pipefail

CI_MODE=0
if [ "${1:-}" = "--ci" ]; then
    CI_MODE=1
    shift
fi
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
PACKAGE_DIR=""
for base in packages packages/foreman packages/plugins; do
    if [ -d "$base/$PACKAGE" ]; then
        PACKAGE_DIR="$base/$PACKAGE"
        break
    fi
done
[ -n "$PACKAGE_DIR" ] || { echo "package dir for $PACKAGE not found" >&2; exit 1; }
SPEC_FILE="$PACKAGE_DIR/$PACKAGE.spec"
test -f "$SPEC_FILE" || { echo "no spec at $SPEC_FILE" >&2; exit 1; }

echo "==> $PACKAGE_DIR (mode: $MODE)"

# resolve the sdist URL: expand %{version} and the spec's own
# %global-defined names (srcname / pypi_name) — no guessing from the
# directory name (e.g. python-pydantic-core -> pydantic_core, not
# pydantic-core).
# explicit override wins over anything parsed from the spec
SRC_URL_OVERRIDE="${SRC_URL_OVERRIDE:-${SRC_URL_ENV:-}}"
if [ -n "$SRC_URL_OVERRIDE" ]; then
    SRC_URL="$SRC_URL_OVERRIDE"
else
    srcname=$(sed -n 's/^%global[[:space:]]\+srcname[[:space:]]\+//p' "$SPEC_FILE" | head -1 || true)
    pypi_name=$(sed -n 's/^%global[[:space:]]\+pypi_name[[:space:]]\+//p' "$SPEC_FILE" | head -1 || true)
    SRC_URL=$(grep -m1 '^Source0:' "$SPEC_FILE" | awk '{print $2}')
    SRC_URL=${SRC_URL//\%\{version\}/$VERSION}
    [ -n "$srcname" ] && SRC_URL=${SRC_URL//\%\{srcname\}/$srcname}
    [ -n "$pypi_name" ] && SRC_URL=${SRC_URL//\%\{pypi_name\}/$pypi_name}
    case "$SRC_URL" in
        http://*|https://*) ;;
        *) echo "could not resolve Source0 URL for $PACKAGE (got: $SRC_URL); expand spec macros manually" >&2
           echo "or pass the sdist URL via the SRC_URL_OVERRIDE env var" >&2
           exit 1
           ;;
    esac
    case "$SRC_URL" in
        *%{*) echo "unresolved RPM macro in Source0 URL: $SRC_URL" >&2
             echo "expand it manually or pass the sdist URL via SRC_URL_OVERRIDE" >&2
             exit 1
             ;;
    esac
fi

# 1. download the sdist and extract Cargo.lock
WORK=$(mktemp -d)
trap 'rm -rf "$WORK"' EXIT
echo "==> fetching sdist: $SRC_URL"
curl -fsL "$SRC_URL" -o "$WORK/sdist.tar"
if tar -tzf "$WORK/sdist.tar" > /dev/null 2>&1; then
    LOCK_PATH=$(tar -tzf "$WORK/sdist.tar" | grep -E '(^|/)Cargo.lock$' | head -1)
    [ -n "$LOCK_PATH" ] || { echo "no Cargo.lock in sdist" >&2; exit 1; }
    tar -xzf "$WORK/sdist.tar" -C "$WORK" "$LOCK_PATH"
else
    LOCK_PATH=$(tar -tf "$WORK/sdist.tar" | grep -E '(^|/)Cargo.lock$' | head -1)
    [ -n "$LOCK_PATH" ] || { echo "no Cargo.lock in sdist" >&2; exit 1; }
    tar -xf "$WORK/sdist.tar" -C "$WORK" "$LOCK_PATH"
fi
LOCKFILE="$WORK/$LOCK_PATH"
echo "==> using $LOCKFILE"

# 2. generate artifacts + 3. fetch crates
"$CARGOLOCK2RPM" generate --lockfile "$LOCKFILE" \
    --name "$PACKAGE" --version "$VERSION" -o "$PACKAGE_DIR"
"$CARGOLOCK2RPM" fetch "$PACKAGE_DIR/$PACKAGE-$VERSION-cargo-checksums.txt" \
    --dir "$PACKAGE_DIR" --lockfile "$LOCKFILE"

ABS_SPEC_FILE="$PWD/$SPEC_FILE"
cd "$PACKAGE_DIR"

if [ "$CI_MODE" = "1" ]; then
    # ---- fully automated path for converted packages ----
    # 4a. mechanical SourceN merge via the spec markers
    "$CARGOLOCK2RPM" update-spec --spec "$ABS_SPEC_FILE" \
        --lockfile "$LOCKFILE" --name "$PACKAGE" --version "$VERSION"

    # 4b. remove stale sources from the previous version: every
    #     old manifest, and every .crate not listed in the new one
    NEW_MANIFEST="$PACKAGE-$VERSION-cargo-checksums.txt"
    for old in *-cargo-checksums.txt; do
        [ "$old" = "$NEW_MANIFEST" ] || git rm -q --ignore-unmatch -- "$old"
    done
    awk '{print $2}' "$NEW_MANIFEST" | sort > "$WORK/keep.txt"
    for old in *.crate; do
        grep -qx "$old" "$WORK/keep.txt" || git rm -q --ignore-unmatch -- "$old"
    done

    # 4b2. rewrite the marked License block from the vendored crates;
    #      fails loudly when the license set changed (human review)
    if grep -q '^# BEGIN cargolock2rpm license' "$ABS_SPEC_FILE"; then
        "$CARGOLOCK2RPM" update-license --spec "$ABS_SPEC_FILE" \
            --lockfile "$LOCKFILE" --crates-dir "$PACKAGE_DIR" || {
            echo "vendored license set changed for $PACKAGE $VERSION" >&2
            echo "review the aggregate, rerun with --allow-license-change if acceptable" >&2
            exit 1
        }
    fi

    # 4c. stage everything for the CI caller to commit; drop transient
    #     artifacts from the generator (the spec was updated directly)
    NEW_LOCK="$PACKAGE-$VERSION-Cargo.lock"
    for old in *-Cargo.lock; do
        [ "$old" = "$NEW_LOCK" ] || git rm -q --ignore-unmatch -- "$old"
    done
    git add "$NEW_MANIFEST" "$NEW_LOCK" "$ABS_SPEC_FILE"
    rm -f sources.inc provides.inc prep.snippet
    find . -maxdepth 1 -name '*.crate' -exec git annex add {} +
    echo ""
    echo "CI mode: staged spec + manifest + crates for $PACKAGE $VERSION"
    echo "Caller (CI workflow) is responsible for committing / opening the PR."
    echo "NOTE: git push moves annex POINTERS only; the annex remote needs"
    echo "      the content (git annex copy / sync --content) before the"
    echo "      branch is buildable by others."
else
    # ---- interactive path: stage + print manual TODOs ----
    git add "$PACKAGE-$VERSION-cargo-checksums.txt"
    find . -maxdepth 1 -name '*.crate' -exec git annex add {} +
    echo ""
    echo "Artifacts written to $PACKAGE_DIR:"
    ls -1 "$PACKAGE-$VERSION-cargo-checksums.txt" sources.inc prep.snippet 2>/dev/null
    echo ""
    echo "TODO before committing (manual spec integration):"
    echo "  1. merge sources.inc Source lines into $SPEC_FILE (or add the"
    echo "     '# BEGIN/END cargolock2rpm sources' markers and use --ci)"
    echo "  2. ensure %prep calls %cargolock2rpm_prep (+ %cargo_vendor_manifest)"
    echo "  3. BuildRequires: rust-toolset cargolock2rpm-macros"
    echo "  4. %files: %license cargo-vendor.txt"
    echo "  5. audit License: against the generated vendor set"
    echo "  6. git add $SPEC_FILE && git commit"
fi

if [ "$MODE" = "scratch" ]; then
    echo "==> obal scratch $PACKAGE"
    (cd "$SCRIPT_DIR/.." && obal scratch "$PACKAGE")
fi
