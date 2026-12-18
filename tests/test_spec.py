"""Tests for the CI-facing spec update (marker-based SourceN replacement)."""

from pathlib import Path

import pytest

from cargolock2rpm.spec import (
    BEGIN_MARKER,
    END_MARKER,
    MissingMarkerError,
    spec_uses_cargolock2rpm,
    update_spec_sources,
)


def make_spec(tmp_path: Path, sources: list[str], markers: bool = True) -> Path:
    body = "\n".join(sources) if sources else ""
    block = f"{BEGIN_MARKER}\n{body}\n{END_MARKER}\n" if markers else (body + "\n" if body else "")
    spec = tmp_path / "pkg.spec"
    spec.write_text(
        "Name: pkg\n"
        "Version: 1.0.0\n"
        "Release: 1%{?dist}\n"
        "Summary: t\n"
        "License: MIT\n"
        "Source0: https://example.com/pkg-%{version}.tar.gz\n"
        + block
        + "\n"
        "%prep\n"
        "%autosetup -n pkg-%{version}\n"
        "%cargolock2rpm_prep\n"
        "%cargo_vendor_manifest\n"
    )
    return spec


OLD_SOURCES = [
    "Source1: https://static.crates.io/crates/libc/libc-0.2.169.crate",
    "Source2: pkg-1.0.0-cargo-checksums.txt",
]

NEW_SOURCES = [
    "Source1: https://static.crates.io/crates/libc/libc-0.2.185.crate",
    "Source2: pkg-1.1.0-cargo-checksums.txt",
]


def test_update_replaces_block(tmp_path):
    spec = make_spec(tmp_path, OLD_SOURCES)
    assert update_spec_sources(spec, NEW_SOURCES) is True
    text = spec.read_text()
    assert "libc-0.2.185.crate" in text
    assert "libc-0.2.169.crate" not in text
    assert "pkg-1.1.0-cargo-checksums.txt" in text
    # markers survive exactly once
    assert text.count(BEGIN_MARKER) == 1
    assert text.count(END_MARKER) == 1
    # everything outside the block is untouched
    assert "%cargolock2rpm_prep" in text
    assert "Source0: https://example.com/pkg-%{version}.tar.gz" in text


def test_update_no_change(tmp_path):
    spec = make_spec(tmp_path, OLD_SOURCES)
    assert update_spec_sources(spec, OLD_SOURCES) is False


def test_update_idempotent(tmp_path):
    spec = make_spec(tmp_path, OLD_SOURCES)
    update_spec_sources(spec, NEW_SOURCES)
    assert update_spec_sources(spec, NEW_SOURCES) is False


def test_update_with_empty_new_block(tmp_path):
    # a lockfile with zero registry crates yields only the manifest source
    spec = make_spec(tmp_path, OLD_SOURCES)
    update_spec_sources(spec, ["Source1: pkg-2.0.0-cargo-checksums.txt"])
    text = spec.read_text()
    assert "Source1: pkg-2.0.0-cargo-checksums.txt" in text
    assert "static.crates.io" not in text


def test_missing_marker_raises(tmp_path):
    spec = make_spec(tmp_path, OLD_SOURCES, markers=False)
    with pytest.raises(MissingMarkerError):
        update_spec_sources(spec, NEW_SOURCES)
    # spec is untouched on failure
    assert "libc-0.2.169.crate" in spec.read_text()


def test_spec_uses_cargolock2rpm(tmp_path):
    converted = make_spec(tmp_path, OLD_SOURCES)
    assert spec_uses_cargolock2rpm(converted) is True

    plain = tmp_path / "plain.spec"
    plain.write_text("Name: p\nVersion: 1\nSource0: https://x/y.tar.gz\n")
    assert spec_uses_cargolock2rpm(plain) is False


def test_real_pilot_spec_is_ci_updatable():
    # the shipped pilot spec must carry the markers and stay updatable
    pilot = (
        Path(__file__).resolve().parents[1]
        / "rpm/pilot/python-pydantic-core/python-pydantic-core.spec"
    )
    assert spec_uses_cargolock2rpm(pilot) is True
    text = pilot.read_text()
    assert text.count(BEGIN_MARKER) == 1
    assert text.count(END_MARKER) == 1
