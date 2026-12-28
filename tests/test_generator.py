"""Tests for artifact generation: determinism, ordering, edge cases."""

from pathlib import Path

import pytest

from cargolock2rpm.generator import GitDependencyError, generate, write_outputs

FIXTURES = Path(__file__).parent / "fixtures"


def generate_pydantic(tmp_path, **kwargs):
    defaults = dict(
        lockfile=FIXTURES / "pydantic-core-2.50.4.lock",
        pkg_name="python-pydantic-core",
        pkg_version="2.50.4",
    )
    defaults.update(kwargs)
    return generate(**defaults)


def test_sources_sorted_and_numbered(tmp_path):
    result = generate_pydantic(tmp_path)
    sources = result.sources
    # 101 registry crates + manifest + lock copy = 103 Source lines
    assert len(sources) == 103
    assert sources[0] == "Source1: python-pydantic-core-2.50.4-cargo-checksums.txt"
    assert sources[1] == "Source2: python-pydantic-core-2.50.4-Cargo.lock"
    assert sources[2].startswith("Source3: https://static.crates.io/crates/")
    assert sources[-1].startswith("Source103: https://static.crates.io/crates/")
    # sorted by name
    urls = [s.split("crates.io/crates/")[1].split("/")[0] for s in sources[2:]]
    assert urls == sorted(urls)


def test_first_source_offset(tmp_path):
    # extra spec Sources 3..9 stay outside the block; crates start at 10
    result = generate_pydantic(tmp_path, first_source=10)
    assert result.sources[0] == "Source1: python-pydantic-core-2.50.4-cargo-checksums.txt"
    assert result.sources[2].startswith("Source10: https://static.crates.io/crates/")
    assert result.sources[-1].startswith("Source110: https://static.crates.io/crates/")


def test_checksums_match_lockfile(tmp_path):
    result = generate_pydantic(tmp_path)
    manifest = dict(
        line.split("  ", 1)[::-1] for line in result.checksums
    )
    assert manifest["libc-0.2.185.crate"] == (
        "52ff2c0fe9bc6cb6b14a0592c2ff4fa9ceb83eea9db979b0487cd054946a2b8f"
    )
    assert all(len(sha) == 64 for sha in manifest.values())


def test_provides_format(tmp_path):
    result = generate_pydantic(tmp_path)
    assert "Provides: bundled(crate(libc)) = 0.2.185" in result.provides
    assert len(result.provides) == 101


def test_deterministic_output(tmp_path):
    one = generate_pydantic(tmp_path)
    two = generate_pydantic(tmp_path)
    assert one.sources == two.sources
    assert one.checksums == two.checksums
    assert one.provides == two.provides


def test_write_outputs_and_rerun_stability(tmp_path):
    one = generate_pydantic(tmp_path)
    paths_one = write_outputs(one, tmp_path / "a", pkg_name="python-pydantic-core", pkg_version="2.50.4")
    two = generate_pydantic(tmp_path)
    paths_two = write_outputs(two, tmp_path / "b", pkg_name="python-pydantic-core", pkg_version="2.50.4")
    for p, q in zip(paths_one, paths_two):
        assert p.name == q.name
        assert p.read_bytes() == q.read_bytes()
    assert (tmp_path / "a" / "python-pydantic-core-2.50.4-cargo-checksums.txt").exists()
    assert (tmp_path / "a" / "sources.inc").exists()
    assert (tmp_path / "a" / "provides.inc").exists()
    assert (tmp_path / "a" / "prep.snippet").exists()


def test_skip(tmp_path):
    result = generate_pydantic(tmp_path, skips={"libc"})
    assert not any("libc-" in c for c in result.checksums)
    assert any("skipped libc" in w for w in result.warnings)


def test_skip_specific_version(tmp_path):
    result = generate_pydantic(tmp_path, skips={"libc=9.9.9"})
    assert any(c.endswith("libc-0.2.185.crate") for c in result.checksums)
    result2 = generate_pydantic(tmp_path, skips={"libc=0.2.185"})
    assert not any(c.endswith("libc-0.2.185.crate") for c in result2.checksums)


def test_git_dep_fails_by_default(tmp_path):
    with pytest.raises(GitDependencyError, match="vendored-git-crate"):
        generate(
            FIXTURES / "git-dep.lock",
            pkg_name="example-project",
            pkg_version="0.1.0",
        )


def test_git_dep_ignore(tmp_path):
    result = generate(
        FIXTURES / "git-dep.lock",
        pkg_name="example-project",
        pkg_version="0.1.0",
        ignore_git_deps=True,
    )
    # only the registry crate is vendored
    assert result.checksums == [
        "b5aba8db14291edd000dfcc4d620c7ebfb122c613afb886ca8803fa4e128a20a  libc-0.2.169.crate"
    ]


def test_git_dep_override(tmp_path):
    from cargolock2rpm.generator import GitDepOverride

    result = generate(
        FIXTURES / "git-dep.lock",
        pkg_name="example-project",
        pkg_version="0.1.0",
        git_deps={
            "vendored-git-crate": GitDepOverride(
                name="vendored-git-crate",
                version="0.5.1",
                sha256="0" * 64,
                tarball="vendored-git-crate-0.5.1.tar.gz",
            )
        },
    )
    assert "Source3: https://static.crates.io/crates/libc/libc-0.2.169.crate" in result.sources
    assert "Source4: vendored-git-crate-0.5.1.tar.gz" in result.sources
    assert f"{'0' * 64}  vendored-git-crate-0.5.1.tar.gz" in result.checksums
    assert "Provides: bundled(crate(vendored-git-crate)) = 0.5.1" in result.provides
    assert result.sources[0] == "Source1: example-project-0.1.0-cargo-checksums.txt"
    assert result.sources[1] == "Source2: example-project-0.1.0-Cargo.lock"


def test_strict_checksums(tmp_path):
    lock = tmp_path / "Cargo.lock"
    lock.write_text(
        "version = 3\n"
        "\n"
        "[[package]]\n"
        'name = "checksumless"\n'
        'version = "1.0.0"\n'
        'source = "registry+https://github.com/rust-lang/crates.io-index"\n'
    )
    with pytest.raises(ValueError, match="--strict-checksums"):
        generate(lock, pkg_name="t", pkg_version="1", strict_checksums=True)
    # without --strict it warns instead
    result = generate(lock, pkg_name="t", pkg_version="1")
    assert any("no checksum" in w for w in result.warnings)
    assert result.checksums == ["-  checksumless-1.0.0.crate"]


def test_ship_lockfile_provenance(tmp_path):
    """The lock copy is shipped at a fixed head Source (npm2rpm package-lock.json analog)."""
    result = generate_pydantic(tmp_path)
    assert result.sources[1] == "Source2: python-pydantic-core-2.50.4-Cargo.lock"

    # --no-ship-lockfile drops it; Source2 is simply unused
    result_nolock = generate_pydantic(tmp_path, ship_lockfile=False)
    assert result_nolock.sources[0] == "Source1: python-pydantic-core-2.50.4-cargo-checksums.txt"
    assert result_nolock.sources[1].startswith("Source3: https://static.crates.io/crates/")
    assert not any("Cargo.lock" in src for src in result_nolock.sources)


def test_write_outputs_ships_lock_copy(tmp_path):
    import shutil

    lock = tmp_path / "Cargo.lock"
    shutil.copy(FIXTURES / "pydantic-core-2.50.4.lock", lock)
    result = generate_pydantic(tmp_path, lockfile=lock)
    written = write_outputs(
        result, tmp_path / "out",
        pkg_name="python-pydantic-core", pkg_version="2.50.4",
        lockfile=lock,
    )
    names = [p.name for p in written]
    assert "python-pydantic-core-2.50.4-Cargo.lock" in names
    copy = tmp_path / "out" / "python-pydantic-core-2.50.4-Cargo.lock"
    assert copy.read_text() == lock.read_text()
