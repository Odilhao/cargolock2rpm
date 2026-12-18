"""Cargo.lock parsing.

Only the fields we need are modelled: name, version, source and checksum per
``[[package]]`` entry. Dependency graphs are irrelevant for vendoring — the
lock file already lists every crate that must be present.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass
from pathlib import Path

CRATES_IO_REGISTRY = "registry+https://github.com/rust-lang/crates.io-index"
# the sparse-index spelling of the same registry, used by newer cargo
CRATES_IO_SPARSE = "registry+https://index.crates.io"
CRATES_IO_DOWNLOAD_URL = "https://static.crates.io/crates/{name}/{name}-{version}.crate"

SUPPORTED_LOCK_VERSIONS = (1, 2, 3, 4)


@dataclass(frozen=True, order=True)
class LockEntry:
    """One ``[[package]]`` entry of a Cargo.lock."""

    name: str
    version: str
    source: str | None = None
    checksum: str | None = None

    @property
    def kind(self) -> str:
        """``registry``, ``git`` or ``path``."""
        if self.source is None:
            return "path"
        if self.source.startswith("git+"):
            return "git"
        if self.source.startswith("registry+"):
            return "registry"
        raise ValueError(f"unknown source type for {self.name}: {self.source!r}")

    @property
    def crate_filename(self) -> str:
        """The ``.crate`` filename as used by static.crates.io."""
        return f"{self.name}-{self.version}.crate"

    @property
    def vendor_dirname(self) -> str:
        """Directory name inside vendor/ (``--versioned-dirs`` layout)."""
        return f"{self.name}-{self.version}"

    def download_url(self, registry_templates: dict[str, str] | None = None) -> str:
        """URL to download this entry's tarball.

        ``registry_templates`` maps a registry source prefix to a
        ``str.format(name=..., version=...)`` template.
        """
        if self.kind != "registry":
            raise ValueError(f"{self.name} {self.version} is not a registry crate")
        if self.source in (CRATES_IO_REGISTRY, CRATES_IO_SPARSE):
            return CRATES_IO_DOWNLOAD_URL.format(name=self.name, version=self.version)
        for prefix, template in (registry_templates or {}).items():
            if self.source == prefix:
                return template.format(name=self.name, version=self.version)
        raise UnsupportedRegistryError(self.source, self.name)


class UnsupportedRegistryError(Exception):
    def __init__(self, source: str, crate: str):
        super().__init__(
            f"crate {crate} comes from non-crates.io registry {source!r}; "
            "pass --registry-template PREFIX=URL_TEMPLATE to handle it"
        )
        self.source = source
        self.crate = crate


def parse_lockfile(path: str | Path) -> list[LockEntry]:
    """Parse a Cargo.lock into LockEntry objects (order preserved as-is)."""
    path = Path(path)
    with path.open("rb") as f:
        data = tomllib.load(f)

    version = data.get("version", 1)
    if version not in SUPPORTED_LOCK_VERSIONS:
        raise ValueError(
            f"{path}: unsupported Cargo.lock format version {version!r} "
            f"(supported: {', '.join(map(str, SUPPORTED_LOCK_VERSIONS))})"
        )

    entries: list[LockEntry] = []
    seen: set[tuple[str, str]] = set()
    for pkg in data.get("package", []):
        entry = LockEntry(
            name=pkg["name"],
            version=pkg["version"],
            source=pkg.get("source"),
            checksum=pkg.get("checksum"),
        )
        # (name, version) pairs are unique in a lock file; a duplicate here
        # would indicate a corrupted lock.
        key = (entry.name, entry.version)
        if key in seen:
            raise ValueError(f"{path}: duplicate package entry {key}")
        seen.add(key)
        entries.append(entry)
    return entries
