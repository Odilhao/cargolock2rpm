"""Fetch and verify .crate files listed in a cargo-checksums.txt manifest."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

from .lockfile import CRATES_IO_DOWNLOAD_URL

CHUNK = 64 * 1024


def parse_manifest(path: str | Path) -> list[tuple[str, str]]:
    """Parse sha256sum-style manifest lines -> (sha256_or_dash, filename)."""
    entries: list[tuple[str, str]] = []
    for line in Path(path).read_text().splitlines():
        line = line.strip()
        if not line or line.startswith("#"):
            continue
        sha, _, filename = line.partition("  ")
        entries.append((sha.strip(), filename.strip()))
    return entries


def sha256sum(path: str | Path) -> str:
    digest = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(CHUNK), b""):
            digest.update(chunk)
    return digest.hexdigest()


def download(url: str, dest: Path) -> None:
    with urllib.request.urlopen(url) as response, dest.open("wb") as out:
        for chunk in iter(lambda: response.read(CHUNK), b""):
            out.write(chunk)


def fetch(
    manifest: str | Path,
    *,
    target_dir: str | Path,
    retries: int = 3,
) -> list[Path]:
    """Download every .crate in the manifest, verifying checksums.

    Files already present with a good checksum are skipped, so the command
    is idempotent and CI-friendly. Returns paths of the files ensured.
    """
    target_dir = Path(target_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    ensured: list[Path] = []

    for sha, filename in parse_manifest(manifest):
        if not filename.endswith(".crate"):
            # git-dep tarballs and other local files are not fetched
            continue
        dest = target_dir / filename
        crate_name, crate_version = filename[: -len(".crate")].rsplit("-", 1)
        if sha == "-":
            raise ValueError(
                f"{filename} has no checksum in the manifest; refusing to "
                "download unverified"
            )
        if dest.exists() and sha256sum(dest) == sha:
            ensured.append(dest)
            continue
        url = CRATES_IO_DOWNLOAD_URL.format(name=crate_name, version=crate_version)
        last_error: Exception | None = None
        for attempt in range(1, retries + 1):
            try:
                download(url, dest)
                break
            except Exception as exc:  # noqa: BLE001 - network errors vary
                last_error = exc
                dest.unlink(missing_ok=True)
        else:
            raise RuntimeError(f"failed to download {url} after {retries} attempts: {last_error}")
        actual = sha256sum(dest)
        if actual != sha:
            dest.unlink(missing_ok=True)
            raise ValueError(
                f"checksum mismatch for {filename}: expected {sha}, got {actual}"
            )
        ensured.append(dest)
    return ensured


def verify(manifest: str | Path, *, target_dir: str | Path) -> bool:
    """Verify an existing directory against the manifest; True if all good."""
    target_dir = Path(target_dir)
    ok = True
    for sha, filename in parse_manifest(manifest):
        path = target_dir / filename
        if not path.exists():
            print(f"MISSING {filename}")
            ok = False
        elif sha != "-" and sha256sum(path) != sha:
            print(f"BAD SHA256 {filename}")
            ok = False
        else:
            print(f"OK {filename}")
    return ok
