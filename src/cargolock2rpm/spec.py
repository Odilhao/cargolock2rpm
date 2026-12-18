"""Mechanical spec updates for CI (bump-rpms style workflows).

For packages already converted to per-crate vendoring, the spec carries a
marked SourceN block:

    # BEGIN cargolock2rpm sources
    Source1: https://static.crates.io/crates/...
    ...
    Source{last}: <pkg>-<version>-cargo-checksums.txt
    # END cargolock2rpm sources

`update_spec_sources()` replaces the block content from a fresh Cargo.lock
resolution, so an upstream CI job (like pulpcore-packaging's
generate-package-list.yml → update_packages.sh → PR flow) can bump a
Rust-bearing package end-to-end without manual spec edits.
"""

from __future__ import annotations

import re
from pathlib import Path

BEGIN_MARKER = "# BEGIN cargolock2rpm sources"
END_MARKER = "# END cargolock2rpm sources"

# the %prep side is macro-driven and stable between versions; nothing to edit
PREP_USAGE = "%cargolock2rpm_prep"


class MissingMarkerError(Exception):
    """The spec does not carry the cargolock2rpm SourceN markers."""

    def __init__(self, spec_path: str):
        super().__init__(
            f"{spec_path} has no '{BEGIN_MARKER}' block; convert the package "
            "first (see docs/usage.md) or add the markers around the "
            "per-crate Source lines"
        )
        self.spec_path = spec_path


def update_spec_sources(spec_path: str | Path, sources: list[str]) -> bool:
    """Replace the marked SourceN block; True if the spec changed.

    ``sources`` is the freshly generated list of Source lines (crates +
    checksums manifest last), as produced by ``generator.generate()``.
    """
    spec_path = Path(spec_path)
    text = spec_path.read_text()

    pattern = re.compile(
        re.escape(BEGIN_MARKER) + r"\n.*?\n" + re.escape(END_MARKER),
        re.DOTALL,
    )
    if not pattern.search(text):
        raise MissingMarkerError(str(spec_path))

    new_block = BEGIN_MARKER + "\n" + "\n".join(sources) + "\n" + END_MARKER
    new_text = pattern.sub(lambda _: new_block, text, count=1)

    changed = new_text != text
    if changed:
        spec_path.write_text(new_text)
    return changed


def spec_uses_cargolock2rpm(spec_path: str | Path) -> bool:
    """True if the spec already consumes per-crate vendoring."""
    text = Path(spec_path).read_text()
    return (
        BEGIN_MARKER in text
        and PREP_USAGE in text
        and "cargo-checksums.txt" in text
    )
