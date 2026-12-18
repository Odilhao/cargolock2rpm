"""Tests for the fetch/verify manifest machinery (local file:// mirror)."""

import shutil
import tarfile
from pathlib import Path

import pytest

from cargolock2rpm.fetch import fetch, parse_manifest, sha256sum, verify

FIXTURES = Path(__file__).parent / "fixtures"
LIBC_SHA = "b5aba8db14291edd000dfcc4d620c7ebfb122c613afb886ca8803fa4e128a20a"


def make_crate(directory: Path, name: str, version: str) -> Path:
    """Create a minimal .crate-like tarball (top dir name-version/)."""
    (directory / name).mkdir(parents=True, exist_ok=True)
    crate_dir = directory / name / f"{name}-{version}"
    (crate_dir / "src").mkdir(parents=True)
    (crate_dir / "Cargo.toml").write_text(
        f'[package]\nname = "{name}"\nversion = "{version}"\nedition = "2021"\n'
    )
    (crate_dir / "src" / "lib.rs").write_text("pub fn hi() {}\n")
    crate_file = directory / name / f"{name}-{version}.crate"
    with tarfile.open(crate_file, "w:gz") as tar:
        tar.add(crate_dir, arcname=crate_dir.name)
    shutil.rmtree(crate_dir)
    return crate_file


@pytest.fixture
def mirror(tmp_path):
    """A file:// mirror laid out like static.crates.io."""
    root = tmp_path / "mirror"
    root.mkdir()
    return root


@pytest.fixture
def manifest(tmp_path):
    path = tmp_path / "test-cargo-checksums.txt"
    path.write_text(f"{LIBC_SHA}  libc-0.2.169.crate\n")
    return path


def test_parse_manifest(manifest):
    assert parse_manifest(manifest) == [(LIBC_SHA, "libc-0.2.169.crate")]
    commented = manifest.parent / "with-comments.txt"
    commented.write_text("# a comment\n\n" + manifest.read_text() + "\n")
    assert parse_manifest(commented) == [(LIBC_SHA, "libc-0.2.169.crate")]


def test_fetch_verifies_and_is_idempotent(tmp_path, mirror, manifest):
    crate = make_crate(mirror, "libc", "0.2.169")
    # recompute: the manifest sha is the real libc checksum, so build the
    # manifest from the bytes we actually have
    sha = sha256sum(crate)
    manifest.write_text(f"{sha}  libc-0.2.169.crate\n")

    dest = tmp_path / "dest"
    template = "file://" + str(mirror) + "/{name}/{name}-{version}.crate"
    ensured = fetch(manifest, target_dir=dest, url_template=template)
    assert ensured == [dest / "libc-0.2.169.crate"]

    # idempotent: second run re-verifies, does not redownload
    ensured2 = fetch(manifest, target_dir=dest, url_template=template)
    assert len(ensured2) == 1


def test_fetch_rejects_bad_checksum(tmp_path, mirror, manifest):
    crate = make_crate(mirror, "libc", "0.2.169")
    bad = "0" * 64
    manifest.write_text(f"{bad}  libc-0.2.169.crate\n")
    dest = tmp_path / "dest"
    template = "file://" + str(mirror) + "/{name}/{name}-{version}.crate"
    with pytest.raises(ValueError, match="checksum mismatch"):
        fetch(manifest, target_dir=dest, url_template=template)
    assert not (dest / "libc-0.2.169.crate").exists()


def test_fetch_rejects_missing_checksum(tmp_path, mirror, manifest):
    make_crate(mirror, "libc", "0.2.169")
    manifest.write_text("-  libc-0.2.169.crate\n")
    with pytest.raises(ValueError, match="no checksum"):
        fetch(manifest, target_dir=tmp_path / "dest")


def test_fetch_missing_tarball(tmp_path, mirror, manifest):
    manifest.write_text(f"{LIBC_SHA}  libc-0.2.169.crate\n")
    template = "file://" + str(mirror) + "/{name}/{name}-{version}.crate"
    with pytest.raises(RuntimeError, match="failed to download"):
        fetch(manifest, target_dir=tmp_path / "dest", url_template=template, retries=1)


def test_verify(tmp_path, mirror, manifest):
    crate = make_crate(mirror, "libc", "0.2.169")
    sha = sha256sum(crate)
    manifest.write_text(f"{sha}  libc-0.2.169.crate\n")
    dest = mirror / "libc"  # static.crates.io layout: <name>/<name>-<version>.crate

    assert verify(manifest, target_dir=dest) is True

    # corrupt the file
    crate.write_bytes(b"garbage")
    assert verify(manifest, target_dir=dest) is False

    # missing file
    crate.unlink()
    assert verify(manifest, target_dir=dest) is False
