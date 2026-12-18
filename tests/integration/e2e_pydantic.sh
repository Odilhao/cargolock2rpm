#!/bin/bash
# End-to-end reproduction of a real pulpcore-packaging Rust package:
# pydantic-core (the package whose spec documents the manual cargo
# vendor-filterer workflow this tool replaces).
#
# Steps:
#   1. download the upstream sdist from PyPI
#   2. cargolock2rpm generate from its Cargo.lock
#   3. cargolock2rpm fetch (downloads + verifies every .crate)
#   4. assemble vendor/ via the REAL macro body (extract_macro.py)
#   5. compare against `cargo vendor --locked --versioned-dirs`
#   6. cargo check --offline --locked (if python3 headers allow)
#
# Usage: tests/integration/e2e_pydantic.sh [workdir]
set -euo pipefail

HERE="$(cd "$(dirname "$0")" && pwd)"
ROOT="$(cd "$HERE/../.." && pwd)"
WORK="${1:-$(mktemp -d)}"
PKG=pydantic_core
VERSION=2.50.4

command -v cargo > /dev/null || { echo "cargo not found" >&2; exit 1; }
CARGOLOCK2RPM="$ROOT/.venv/bin/cargolock2rpm"
test -x "$CARGOLOCK2RPM" || CARGOLOCK2RPM="$(command -v cargolock2rpm)"

mkdir -p "$WORK"; cd "$WORK"
echo "== workdir: $WORK"

if [ ! -d "$PKG-$VERSION" ]; then
    echo "== downloading $PKG-$VERSION sdist"
    curl -sL "https://files.pythonhosted.org/packages/source/p/$PKG/$PKG-$VERSION.tar.gz" -o sdist.tar.gz
    tar xzf sdist.tar.gz
fi

echo "== generate"
"$CARGOLOCK2RPM" generate --lockfile "$PKG-$VERSION/Cargo.lock" \
    --name python-pydantic-core --version "$VERSION" -o "$WORK/artifacts"

echo "== fetch"
"$CARGOLOCK2RPM" fetch "$WORK/artifacts/python-pydantic-core-$VERSION-cargo-checksums.txt" -d "$WORK/artifacts" --lockfile "$PKG-$VERSION/Cargo.lock"

echo "== assemble vendor/ via the real macro body"
python3 "$HERE/extract_macro.py" "$WORK/prep-standalone.sh"
cd "$PKG-$VERSION"
"$WORK/prep-standalone.sh" "$WORK/artifacts"

echo "== compare against cargo vendor"
cargo vendor --locked --versioned-dirs vendor-ref > /dev/null 2>&1
python3 - "$PKG-$VERSION" <<'EOF'
import json, sys, pathlib
ok = True
ours = pathlib.Path("vendor")
ref = pathlib.Path("vendor-ref")
ours_dirs = {p.name for p in ours.iterdir() if p.is_dir()}
ref_dirs = {p.name for p in ref.iterdir() if p.is_dir()}
if ours_dirs != ref_dirs:
    print("DIR MISMATCH:", ours_dirs ^ ref_dirs); ok = False
diffs = []
for d in sorted(ours_dirs & ref_dirs):
    o = json.loads((ours / d / ".cargo-checksum.json").read_text())
    r = json.loads((ref / d / ".cargo-checksum.json").read_text())
    if o["package"] != r["package"]:
        diffs.append((d, "package", o["package"], r["package"])); continue
    missing = set(r["files"]) - set(o["files"])
    wrong = {k: (o["files"][k], r["files"][k]) for k in set(o["files"]) & set(r["files"]) if o["files"][k] != r["files"][k]}
    extra = set(o["files"]) - set(r["files"])
    if missing or wrong:
        diffs.append((d, sorted(missing), wrong, sorted(extra)))
print(f"compared {len(ours_dirs)} crates")
if diffs:
    print("DIFFS:", diffs[:10]); ok = False
else:
    print("OK: package checksums identical; files maps identical or superset")
    extras = []
    for d in sorted(ours_dirs):
        o = json.loads((ours / d / ".cargo-checksum.json").read_text())
        r = json.loads((ref / d / ".cargo-checksum.json").read_text())
        extras.extend(set(o["files"]) - set(r["files"]))
    if extras:
        print(f"(superset: {len(extras)} extra verified files, e.g. {sorted(extras)[:3]})")
sys.exit(0 if ok else 1)
EOF

echo "== cargo check --offline --locked"
if cargo check --offline --locked 2>&1 | tail -3; then
    echo "E2E OK"
else
    echo "NOTE: cargo check failed (often python3 headers/pyo3 on this platform);"
    echo "vendor assembly itself was validated by the comparison above."
    exit 2
fi
