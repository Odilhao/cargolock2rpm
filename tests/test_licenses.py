"""Tests for SPDX license generation from vendored crates."""

import tarfile
from pathlib import Path

import pytest

from cargolock2rpm.licenses import (
    LICENSE_BEGIN,
    LICENSE_END,
    aggregate_expression,
    build_block,
    collect_licenses,
    extract_package_license,
    extract_vendored_expressions,
    license_changed,
    parenthesize,
    update_license_block,
)
from cargolock2rpm.lockfile import LockEntry, parse_lockfile

FIXTURES = Path(__file__).parent / "fixtures"


def make_crate(directory: Path, name: str, version: str, license_expr: str | None) -> Path:
    # build the crate in a scratch dir, then place the .crate flat in
    # `directory` — the layout cargolock2rpm fetch produces
    import shutil

    scratch = directory / f".scratch-{name}-{version}"
    crate_dir = scratch / f"{name}-{version}"
    (crate_dir / "src").mkdir(parents=True, exist_ok=True)
    toml = f'[package]\nname = "{name}"\nversion = "{version}"\n'
    if license_expr is not None:
        toml += f'license = "{license_expr}"\n'
    (crate_dir / "Cargo.toml").write_text(toml)
    (crate_dir / "src" / "lib.rs").write_text("pub fn x() {}\n")
    crate_file = directory / f"{name}-{version}.crate"
    with tarfile.open(crate_file, "w:gz") as tar:
        tar.add(crate_dir, arcname=crate_dir.name)
    shutil.rmtree(scratch)
    return crate_file


@pytest.fixture
def crates(tmp_path):
    """A fetched-crate directory for the git-dep.lock registry entry set."""
    make_crate(tmp_path, "libc", "0.2.169", "MIT OR Apache-2.0")
    return tmp_path


def make_spec(tmp_path: Path, block: bool = True) -> Path:
    license_block = ""
    if block:
        license_block = (
            f"{LICENSE_BEGIN}\n"
            "# package license: (BSD-3-Clause OR Apache-2.0)\n"
            "# Generated from 1 vendored crates; verify against the cargo license\n"
            "# summary printed in the build log. Do not edit manually.\n"
            "License:        (BSD-3-Clause OR Apache-2.0) AND (MIT OR Apache-2.0)\n"
            f"{LICENSE_END}\n"
        )
    spec = tmp_path / "pkg.spec"
    spec.write_text(
        "Name: pkg\n"
        "Version: 1.0.0\n"
        "Release: 1%{?dist}\n"
        "Summary: t\n"
        + license_block +
        "\n"
        "Source0: https://example.com/pkg-%{version}.tar.gz\n"
    )
    return spec


def entries_from_lock():
    lock = parse_lockfile(FIXTURES / "git-dep.lock")
    return [e for e in lock if e.kind == "registry"]


def test_collect_and_aggregate(crates):
    report = collect_licenses(entries_from_lock(), crates)
    assert report.licenses == {"libc-0.2.169.crate": "MIT OR Apache-2.0"}
    assert report.distinct == ["MIT OR Apache-2.0"]
    agg = aggregate_expression("(BSD-3-Clause OR Apache-2.0)", report.distinct)
    assert agg == "(BSD-3-Clause OR Apache-2.0) AND (MIT OR Apache-2.0)"


def test_collect_missing_crate(tmp_path):
    with pytest.raises(Exception, match="not found in the crates directory"):
        collect_licenses(entries_from_lock(), tmp_path)


def test_collect_no_license_field(tmp_path):
    make_crate(tmp_path, "libc", "0.2.169", None)
    with pytest.raises(Exception, match="declare no license field"):
        collect_licenses(entries_from_lock(), tmp_path)


def test_deprecated_slash_normalized(tmp_path):
    make_crate(tmp_path, "libc", "0.2.169", "MIT/Apache-2.0")
    report = collect_licenses(entries_from_lock(), tmp_path)
    assert report.distinct == ["MIT OR Apache-2.0"]
    assert any("MIT/Apache-2.0 -> MIT OR Apache-2.0" in n for n in report.normalized)


def test_build_block_and_extract(crates, tmp_path):
    report = collect_licenses(entries_from_lock(), crates)
    block = build_block("(BSD-3-Clause OR Apache-2.0)", report)
    assert block.startswith(LICENSE_BEGIN)
    assert block.endswith(LICENSE_END)
    assert "License:        (BSD-3-Clause OR Apache-2.0) AND (MIT OR Apache-2.0)" in block

    # the block round-trips through the extractors
    spec = make_spec(tmp_path)
    text = spec.read_text()
    assert extract_package_license(text) == "(BSD-3-Clause OR Apache-2.0)"
    assert extract_vendored_expressions(text) == ["(MIT OR Apache-2.0)"]


def test_parenthesize():
    assert parenthesize("MIT") == "MIT"
    assert parenthesize("MIT OR Apache-2.0") == "(MIT OR Apache-2.0)"
    assert parenthesize("(MIT OR Apache-2.0) AND Unicode-3.0") == "((MIT OR Apache-2.0) AND Unicode-3.0)"
    assert parenthesize("Apache-2.0 WITH LLVM-exception") == "(Apache-2.0 WITH LLVM-exception)"


def test_update_license_block_roundtrip(crates, tmp_path):
    spec = make_spec(tmp_path)
    report = collect_licenses(entries_from_lock(), crates)
    # same aggregate -> no change
    changed, old = update_license_block(spec, "(BSD-3-Clause OR Apache-2.0)", report)
    assert changed is False
    assert old == ["(MIT OR Apache-2.0)"]


def test_update_license_block_no_markers(crates, tmp_path):
    spec = make_spec(tmp_path, block=False)
    report = collect_licenses(entries_from_lock(), crates)
    with pytest.raises(ValueError, match="has no"):
        update_license_block(spec, "(BSD-3-Clause OR Apache-2.0)", report)


def test_license_changed_guard(crates, tmp_path):
    spec = make_spec(tmp_path)
    report = collect_licenses(entries_from_lock(), crates)

    # vendored set unchanged -> no change flagged
    _, old = update_license_block(spec, "(BSD-3-Clause OR Apache-2.0)", report)
    assert license_changed(old, report) is False

    # a new crate with a different license appears in the lock resolution
    make_crate(tmp_path, "vendored-git-crate", "0.5.1", "Apache-2.0 WITH LLVM-exception")
    report2 = collect_licenses(
        entries_from_lock()
        + [
            LockEntry(
                name="vendored-git-crate",
                version="0.5.1",
                source="registry+https://github.com/rust-lang/crates.io-index",
                checksum="0" * 64,
            )
        ],
        tmp_path,
    )
    assert license_changed(old, report2) is True
