"""Tests for Cargo.lock parsing."""

from pathlib import Path

import pytest

from cargolock2rpm.lockfile import (
    CRATES_IO_SPARSE,
    LockEntry,
    UnsupportedRegistryError,
    parse_lockfile,
)

FIXTURES = Path(__file__).parent / "fixtures"


def test_parse_pydantic_core():
    entries = parse_lockfile(FIXTURES / "pydantic-core-2.50.4.lock")
    registry = [e for e in entries if e.kind == "registry"]
    path = [e for e in entries if e.kind == "path"]
    assert not [e for e in entries if e.kind == "git"]
    # 102 [[package]] entries, one of them is the root pydantic-core
    assert len(entries) == 102
    assert len(registry) == 101
    assert len(path) == 1
    assert path[0].name == "pydantic-core"
    # every registry crate must carry a checksum (Cargo.lock v4 always does)
    assert all(e.checksum for e in registry)


def test_parse_nh3():
    entries = parse_lockfile(FIXTURES / "nh3-0.3.7.lock")
    assert len(entries) == 84
    assert all(e.checksum for e in entries if e.kind == "registry")


def test_parse_v3_lock():
    entries = parse_lockfile(FIXTURES / "v3.lock")
    assert [e.name for e in entries] == ["root-crate", "libc"]
    libc = entries[1]
    assert libc.kind == "registry"
    assert libc.checksum == (
        "b5aba8db14291edd000dfcc4d620c7ebfb122c613afb886ca8803fa4e128a20a"
    )


def test_parse_git_dep_lock():
    entries = parse_lockfile(FIXTURES / "git-dep.lock")
    kinds = {e.name: e.kind for e in entries}
    assert kinds == {
        "example-project": "path",
        "libc": "registry",
        "vendored-git-crate": "git",
        "workspace-member": "path",
    }
    git_entry = next(e for e in entries if e.name == "vendored-git-crate")
    assert git_entry.checksum is None


def test_unsupported_version():
    with pytest.raises(ValueError, match="unsupported Cargo.lock format version"):
        parse_lockfile(FIXTURES / "unsupported.lock")


def test_entry_properties():
    entry = LockEntry(name="libc", version="0.2.169", source=None, checksum=None)
    assert entry.kind == "path"
    assert entry.crate_filename == "libc-0.2.169.crate"
    assert entry.vendor_dirname == "libc-0.2.169"

    registry = LockEntry(
        name="libc",
        version="0.2.169",
        source="registry+https://github.com/rust-lang/crates.io-index",
    )
    assert registry.download_url() == (
        "https://static.crates.io/crates/libc/libc-0.2.169.crate"
    )
    sparse = LockEntry(name="libc", version="0.2.169", source=CRATES_IO_SPARSE)
    assert sparse.download_url() == registry.download_url()


def test_unknown_registry_needs_template():
    entry = LockEntry(
        name="foo",
        version="1.0.0",
        source="registry+https://gitlab.example.com/api/v4/projects/1/packages/cargo",
    )
    with pytest.raises(UnsupportedRegistryError):
        entry.download_url()
    url = entry.download_url(
        {
            "registry+https://gitlab.example.com/api/v4/projects/1/packages/cargo": (
                "https://gitlab.example.com/cargo/{name}-{version}.crate"
            )
        }
    )
    assert url == "https://gitlab.example.com/cargo/foo-1.0.0.crate"


def test_ordering_is_deterministic():
    a = LockEntry(name="b", version="1.0.0", source=None)
    b = LockEntry(name="a", version="2.0.0", source=None)
    assert sorted([a, b]) == [b, a]
