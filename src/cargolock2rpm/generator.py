"""Generation of RPM packaging artifacts from a Cargo.lock."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

from .lockfile import LockEntry, parse_lockfile

CHECKSUM_MISSING = "-"


@dataclass
class GitDepOverride:
    """A user-supplied tarball replacing a git dependency."""

    name: str
    version: str
    sha256: str | None  # None -> no verification, .cargo-checksum.json package=null
    tarball: str  # filename (basename) as committed in the packaging repo


@dataclass
class GenerationResult:
    sources: list[str] = field(default_factory=list)
    checksums: list[str] = field(default_factory=list)
    provides: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def crate_count(self) -> int:
        return len([s for s in self.checksums if s.split("  ", 1)[1].endswith(".crate")])


def generate(
    lockfile: str | Path,
    *,
    pkg_name: str,
    pkg_version: str,
    first_source: int = 3,
    metadata_source_start: int = 1,
    skips: set[str] | None = None,
    git_deps: dict[str, GitDepOverride] | None = None,
    ignore_git_deps: bool = False,
    strict_checksums: bool = False,
    registry_templates: dict[str, str] | None = None,
    ship_lockfile: bool = True,
    spec_name_macro: str | None = None,
) -> GenerationResult:
    """Produce all artifact contents from a Cargo.lock.

    Deterministic: output ordering is sorted by (name, version) and Source
    numbering is stable across updates; identical lock files yield
    byte-identical artifacts.

    Layout (stable by default, so package updates produce minimal diffs):

    * ``Source{metadata_source_start}``:   the checksums manifest
    * ``Source{metadata_source_start+1}``: the provenance Cargo.lock copy
      (with ``ship_lockfile``, the default) — the npm2rpm
      ``package-lock.json`` analog: the MR diff shows the full resolution
      and the SRPM carries the lock the vendoring was generated from, for
      traceback and independent verification. Provenance only: %prep does
      not consume it; the sdist's own lock governs the build and any drift
      is caught by cargo's checksum verification.
    * ``Source{first_source}..``:          the per-crate .crate Sources

    With ``spec_name_macro`` (e.g. ``%{pypi_name}``), the two metadata
    Source lines are emitted as ``<macro>-%{version}-cargo-checksums.txt``
    so they are static spec text across updates; the on-disk file names
    still use the expanded ``pkg_name``/``pkg_version`` and must match the
    macro expansion in the target spec.
    """
    skips = skips or set()
    git_deps = git_deps or {}
    result = GenerationResult()

    registry: list[LockEntry] = []
    entries = parse_lockfile(lockfile)

    for entry in entries:
        kind = entry.kind
        if kind == "path":
            # the crate being packaged and its in-sdist workspace members
            continue
        skip_key_version = f"{entry.name}={entry.version}"
        if entry.name in skips or skip_key_version in skips:
            result.warnings.append(
                f"skipped {entry.name} {entry.version} per --skip; "
                "make sure the build can resolve it without vendoring"
            )
            continue
        if kind == "git":
            override = git_deps.get(entry.name)
            if override is None and not ignore_git_deps:
                raise GitDependencyError(entry)
            continue  # handled below via git_deps
        registry.append(entry)

    registry.sort()

    # metadata Sources at fixed head positions: static across updates
    name_ref = f"{spec_name_macro}-%{{version}}" if spec_name_macro else f"{pkg_name}-{pkg_version}"
    manifest_name = f"{pkg_name}-{pkg_version}-cargo-checksums.txt"
    lock_name = f"{pkg_name}-{pkg_version}-Cargo.lock"
    result.sources.append(f"Source{metadata_source_start}: {name_ref}-cargo-checksums.txt")
    meta_last = metadata_source_start
    if ship_lockfile:
        result.sources.append(f"Source{metadata_source_start + 1}: {name_ref}-Cargo.lock")
        meta_last = metadata_source_start + 1
    if first_source <= meta_last:
        raise ValueError(
            f"first_source ({first_source}) must be greater than the last "
            f"metadata source ({meta_last})"
        )

    last_source = first_source
    for entry in registry:
        if entry.checksum is None:
            if strict_checksums:
                raise ValueError(
                    f"{entry.name} {entry.version} has no checksum in the lock "
                    "file and --strict-checksums is set"
                )
            result.warnings.append(
                f"{entry.name} {entry.version} has no checksum in the lock file; "
                "it will be vendored without integrity verification"
            )
            sha = CHECKSUM_MISSING
        else:
            sha = entry.checksum
        result.sources.append(
            f"Source{last_source}: {entry.download_url(registry_templates)}"
        )
        result.checksums.append(f"{sha}  {entry.crate_filename}")
        result.provides.append(f"Provides: bundled(crate({entry.name})) = {entry.version}")
        last_source += 1

    # git-dependency overrides come after registry crates, in sorted order
    for name in sorted(git_deps):
        override = git_deps[name]
        result.sources.append(f"Source{last_source}: {override.tarball}")
        result.checksums.append(
            f"{override.sha256 or CHECKSUM_MISSING}  {Path(override.tarball).name}"
        )
        result.provides.append(f"Provides: bundled(crate({name})) = {override.version}")
        last_source += 1

    return result


class GitDependencyError(Exception):
    def __init__(self, entry: LockEntry):
        super().__init__(
            f"{entry.name} {entry.version} is a git dependency "
            f"({entry.source}); there is no .crate tarball to vendor. "
            "Provide a pre-made tarball via "
            f"--git-dep {entry.name}=sha256:<tarball>, or pass "
            "--ignore-git-deps to skip it (only valid if the sdist "
            "contains it or the build does not need it)."
        )
        self.entry = entry


def write_outputs(
    result: GenerationResult,
    output_dir: str | Path,
    *,
    pkg_name: str,
    pkg_version: str,
    lockfile: str | Path | None = None,
) -> list[Path]:
    """Write all artifacts to ``output_dir``; returns the written paths.

    ``lockfile`` is the original Cargo.lock; when the generated Source
    list ships a lock copy, it is written next to the artifacts.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    manifest_name = f"{pkg_name}-{pkg_version}-cargo-checksums.txt"
    prep = (
        "# cargolock2rpm: assemble vendor/ from the per-crate Sources\n"
        "# %prep:\n"
        "%cargolock2rpm_prep\n"
        "# %build (after the Rust build, e.g. %pyproject_wheel):\n"
        "# %cargo_vendor_manifest\n"
    )

    written: list[Path] = []
    contents = {
        "sources.inc": "\n".join(result.sources) + "\n",
        manifest_name: "\n".join(result.checksums) + "\n",
        "provides.inc": "\n".join(result.provides) + "\n",
        "prep.snippet": prep,
    }
    lock_copy = f"{pkg_name}-{pkg_version}-Cargo.lock"
    if lockfile is not None and any(
        line.endswith(" " + lock_copy) for line in result.sources
    ):
        contents[lock_copy] = Path(lockfile).read_text()

    for filename, text in contents.items():
        path = output_dir / filename
        path.write_text(text)
        written.append(path)
    return written
