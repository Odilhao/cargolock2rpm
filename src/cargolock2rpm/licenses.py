"""SPDX License tag generation from the vendored crates.

Reads the ``license`` field of each registry crate's normalized
``Cargo.toml`` (from the already-fetched ``.crate`` tarballs — the same
data ``%cargo_license_summary`` uses at build time, just earlier), builds
the aggregate SPDX expression in Fedora style (package license AND the
distinct per-crate expressions), and maintains a marked block in the spec:

    # BEGIN cargolock2rpm license
    # package license: (BSD-3-Clause OR Apache-2.0)
    # Generated from N vendored crates; verify against the cargo license
    # summary printed in the build log. Do not edit manually.
    License:        (BSD-3-Clause OR Apache-2.0) AND MIT AND (...)
    # END cargolock2rpm license

The build-time macros stay the verification: they cover the
runtime-linked subset (``--edges no-build,no-dev,no-proc-macro``) while
this covers the complete vendor set, matching the bundled() provides
inventory.
"""

from __future__ import annotations

import gzip
import re
import tarfile
from dataclasses import dataclass
from pathlib import Path

from .lockfile import LockEntry

LICENSE_BEGIN = "# BEGIN cargolock2rpm license"
LICENSE_END = "# END cargolock2rpm license"
PACKAGE_LICENSE_PREFIX = "# package license: "

_LICENSE_RE = re.compile(r'^license\s*=\s*"([^"]*)"', re.M)
_BLOCK_RE = re.compile(
    re.escape(LICENSE_BEGIN) + r"\n.*?\n" + re.escape(LICENSE_END),
    re.DOTALL,
)


class MissingCrateError(Exception):
    def __init__(self, crate: str, hint: str):
        super().__init__(
            f"{crate} not found in the crates directory ({hint}); "
            "run 'cargolock2rpm fetch' first"
        )


class NoLicenseFieldError(Exception):
    def __init__(self, crates: list[str]):
        super().__init__(
            "these vendored crates declare no license field: "
            + ", ".join(sorted(crates))
            + " — NOASSERTION; needs human review"
        )
        self.crates = crates


@dataclass(frozen=True)
class LicenseReport:
    licenses: dict[str, str]          # crate filename -> expression
    missing_field: list[str]          # crates without a license field
    normalized: list[str]             # expressions that were re-spelled

    @property
    def distinct(self) -> list[str]:
        return sorted(set(self.licenses.values()))


def read_crate_license(crate_path: Path) -> str | None:
    """Return the license expression from a .crate tarball's Cargo.toml."""
    name = crate_path.name[: -len(".crate")]
    with tarfile.open(crate_path, "r:gz") as tar:
        member = tar.extractfile(f"{name}/Cargo.toml")
        if member is None:
            raise ValueError(f"{crate_path}: no Cargo.toml inside archive")
        text = member.read().decode("utf-8", errors="replace")
    m = _LICENSE_RE.search(text)
    return m.group(1) if m else None


def collect_licenses(
    entries: list[LockEntry], crates_dir: str | Path
) -> LicenseReport:
    """Read license expressions for every registry entry.

    Requires the .crate files to be present (the update flow runs fetch
    first); missing archives are a hard error so the tag is never
    generated from partial data.
    """
    import os

    crates_dir = Path(crates_dir)
    licenses: dict[str, str] = {}
    missing_field: list[str] = []
    normalized: list[str] = []

    present = set(os.listdir(crates_dir))
    missing_crates = [
        e.crate_filename for e in entries if e.crate_filename not in present
    ]
    if missing_crates:
        raise MissingCrateError(
            ", ".join(sorted(missing_crates)[:5]), str(crates_dir)
        )

    for entry in entries:
        expr = read_crate_license(crates_dir / entry.crate_filename)
        if expr is None:
            missing_field.append(entry.crate_filename)
            continue
        # normalize the deprecated SPDX "/" spelling ("A/B" meant "A OR B")
        if "/" in expr and "OR" not in expr.upper():
            new = expr.replace("/", " OR ")
            normalized.append(f"{entry.name} {entry.version}: {expr} -> {new}")
            expr = new
        licenses[entry.crate_filename] = expr

    report = LicenseReport(
        licenses=licenses, missing_field=missing_field, normalized=normalized
    )
    if missing_field:
        raise NoLicenseFieldError(missing_field)
    return report


def parenthesize(expr: str) -> str:
    """Wrap compound expressions for safe AND-joining."""
    if any(kw in expr for kw in (" OR ", " AND ", " WITH ")) and not (
        expr.startswith("(") and expr.endswith(")")
    ):
        return f"({expr})"
    return expr


def aggregate_expression(package_license: str, distinct: list[str]) -> str:
    """Fedora-style aggregate: package license AND each distinct expression."""
    parts = [parenthesize(e) for e in sorted(set(distinct))]
    return " AND ".join([parenthesize(package_license), *parts])


def build_block(package_license: str, report: LicenseReport) -> str:
    lines = [
        LICENSE_BEGIN,
        f"{PACKAGE_LICENSE_PREFIX}{package_license}",
        f"# Generated from {len(report.licenses)} vendored crates; verify "
        "against the cargo license",
        "# summary printed in the build log. Do not edit manually.",
        "# Distinct expressions:",
    ]
    for expr in report.distinct:
        lines.append(f"# {expr}")
    lines.append(
        "License:        "
        + aggregate_expression(package_license, report.distinct)
    )
    lines.append(LICENSE_END)
    return "\n".join(lines)


def _license_line(spec_text: str) -> str | None:
    for line in spec_text.splitlines():
        if line.startswith("License:"):
            return line.split(":", 1)[1].strip()
    return None


def extract_package_license(spec_text: str) -> str | None:
    """Read the package license from an existing block (for updates)."""
    m = _BLOCK_RE.search(spec_text)
    if not m:
        return None
    for line in m.group(0).splitlines():
        if line.startswith(PACKAGE_LICENSE_PREFIX):
            return line[len(PACKAGE_LICENSE_PREFIX) :].strip()
    return None


def extract_vendored_expressions(spec_text: str) -> list[str] | None:
    """Read the vendored (non-package) part from an existing block."""
    m = _BLOCK_RE.search(spec_text)
    if not m:
        return None
    package = extract_package_license(spec_text) or ""
    agg = None
    for line in m.group(0).splitlines():
        if line.startswith("License:"):
            agg = line.split(":", 1)[1].strip()
            break
    if agg is None:
        return None
    prefix = parenthesize(package) + " AND " if package else ""
    if prefix and agg.startswith(prefix):
        agg = agg[len(prefix) :]
    return [e.strip() for e in agg.split(" AND ")]


def update_license_block(
    spec_path: str | Path, package_license: str, report: LicenseReport
) -> tuple[bool, list[str] | None]:
    """Rewrite the marked license block; returns (changed, old_expressions).

    ``old_expressions`` is the previous vendored aggregate split into
    parts (for the license-change guard); None when no block existed.
    """
    spec_path = Path(spec_path)
    text = spec_path.read_text()
    old = extract_vendored_expressions(text)

    new_block = build_block(package_license, report)
    if _BLOCK_RE.search(text):
        new_text = _BLOCK_RE.sub(lambda _: new_block, text, count=1)
    else:
        raise ValueError(
            f"{spec_path} has no '{LICENSE_BEGIN}' block; add it around "
            "the License tag first (see docs/usage.md)"
        )
    # "changed" means the License expression changed; comment wording
    # may differ without being a real change
    old_line = _license_line(text)
    new_line = _license_line(new_text)
    changed = old_line != new_line or old is None
    if new_text != text:
        spec_path.write_text(new_text)
    return changed, old


def license_changed(old: list[str] | None, report: LicenseReport) -> bool:
    """True when the vendored aggregate differs from the previous block."""
    if old is None:
        return False
    new = sorted(set(parenthesize(e) for e in report.distinct))
    old_norm = sorted(set(parenthesize(e) for e in old))
    return old_norm != new
