#!/usr/bin/env python3
"""Extract the %cargolock2rpm_prep body into a standalone shell script.

Keeps the macros file as the single source of truth: the shell logic tested
here is byte-identical to what runs inside rpmbuild. RPM-specific expansions
(%{sources}, %cargo_prep) are replaced with plain-shell equivalents for
standalone execution.
"""

from __future__ import annotations

import sys
from pathlib import Path

MACROS = Path(__file__).resolve().parents[2] / "src" / "cargolock2rpm" / "data" / "cargolock2rpm.macros"

PROLOGUE = """\
#!/bin/bash
# Generated from src/cargolock2rpm/data/cargolock2rpm.macros — do not edit.
set -u
SRC_DIR="$1"
sources() {
    local f
    for f in "$SRC_DIR"/*.crate "$SRC_DIR"/*-cargo-checksums.txt; do
        echo "$f"
    done
}
cargo_prep_v() {
    # emulation of %cargo_prep -v vendor (source replacement only)
    mkdir -p .cargo
    cat >> .cargo/config.toml <<'CONF'
[source.vendored-sources]
directory = "vendor"

[source.crates-io]
registry = "https://crates.io"
replace-with = "vendored-sources"
CONF
}
"""

EPILOGUE = """\
"""


def extract() -> str:
    text = MACROS.read_text()
    start = text.index("%cargolock2rpm_prep\\\n") + len("%cargolock2rpm_prep\\\n")
    body = text[start:]
    # keep the wrapping subshell ( ... ) intact; drop only trailing blank lines

    lines = []
    for line in body.splitlines():
        if not line:
            continue
        if line.endswith("\\"):
            lines.append(line[:-1])
        else:
            # e.g. the closing paren of the wrapping subshell
            lines.append(line)
    script = "\n".join(lines)
    script = script.replace("%{sources}", "$(sources)")
    script = script.replace("%cargo_prep -v vendor", "cargo_prep_v")
    # emulate rpm expansion of the macro body:
    #   %% -> %   (literal percent)
    #   \\X -> \X (rpm eats one level of backslash escaping in macro files)
    script = script.replace("\\\\", "\\")
    script = script.replace("%%", "%")
    return PROLOGUE + script + "\n" + EPILOGUE


def main() -> int:
    out = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("prep-standalone.sh")
    out.write_text(extract())
    out.chmod(0o755)
    print(f"wrote {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
