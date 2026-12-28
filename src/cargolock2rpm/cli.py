"""cargolock2rpm command line interface."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .fetch import fetch, verify
from .generator import GitDepOverride, generate, write_outputs
from .spec import update_spec_sources


def _git_dep(spec: str) -> tuple[str, GitDepOverride]:
    """Parse NAME=sha256:tarball or NAME=tarball."""
    name, _, value = spec.partition("=")
    if not name or not value:
        raise argparse.ArgumentTypeError(f"--git-dep expects NAME=sha256:tarball, got {spec!r}")
    if value.startswith("sha256:"):
        sha, _, tarball = value[len("sha256:") :].partition(":")
        return name, GitDepOverride(name=name, version="", sha256=sha, tarball=tarball)
    return name, GitDepOverride(name=name, version="", sha256=None, tarball=value)


def _skip(spec: str) -> str:
    if not spec:
        raise argparse.ArgumentTypeError("--skip expects NAME or NAME=VERSION")
    return spec


def _registry_template(spec: str) -> tuple[str, str]:
    prefix, _, template = spec.partition("=")
    if not prefix or not template:
        raise argparse.ArgumentTypeError("--registry-template expects PREFIX=URL_TEMPLATE")
    return prefix, template


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cargolock2rpm",
        description="Generate per-crate RPM Source lists and vendor metadata from a Cargo.lock.",
    )
    parser.add_argument("--version", action="version", version=__version__)
    sub = parser.add_subparsers(dest="command", required=True)

    gen = sub.add_parser("generate", help="generate packaging artifacts from a Cargo.lock")
    gen.add_argument("--lockfile", "-l", default="Cargo.lock", help="path to Cargo.lock (default: ./Cargo.lock)")
    gen.add_argument("--name", required=True, help="RPM-ish package name, used in generated file names")
    gen.add_argument("--version", required=True, help="package version")
    gen.add_argument("--first-source", type=int, default=3,
                     help="first SourceN index for the crate list (default: 3; "
                          "Source1/2 hold the checksums manifest and Cargo.lock copy)")
    gen.add_argument("--spec-name-macro", default=None, metavar="MACRO",
                     help="emit metadata Source lines as MACRO-%%{version}-... "
                          "(e.g. '%%{pypi_name}') so they are static across updates; "
                          "the on-disk file names must match the macro expansion")
    gen.add_argument("--output-dir", "-o", default=".", help="directory to write artifacts to (default: .)")
    gen.add_argument("--skip", action="append", default=[], type=_skip, metavar="NAME[=VERSION]",
                     help="exclude a crate from vendoring (repeatable)")
    gen.add_argument("--git-dep", action="append", default=[], type=_git_dep, metavar="NAME=[sha256:]tarball",
                     help="pre-made tarball for a git dependency (repeatable)")
    gen.add_argument("--ignore-git-deps", action="store_true",
                     help="warn instead of failing on git dependencies")
    gen.add_argument("--strict-checksums", action="store_true",
                     help="error if any registry crate lacks a checksum")
    gen.add_argument("--registry-template", action="append", default=[], type=_registry_template,
                     metavar="PREFIX=URL_TEMPLATE", help="download URL template for a non-crates.io registry")

    f = sub.add_parser("fetch", help="download .crate files listed in a cargo-checksums.txt")
    f.add_argument("manifest", help="path to *-cargo-checksums.txt")
    f.add_argument("--dir", "-d", default=".", help="directory to download into (default: .)")
    f.add_argument("--lockfile", "-l", default=None,
                   help="Cargo.lock used to derive exact download URLs (recommended: "
                        "crate versions may contain hyphens, e.g. wasi '0.14.2+wasi-0.2.4')")

    u = sub.add_parser("update-spec", help="update the marked SourceN block in an already-converted spec (CI automation)")
    u.add_argument("--spec", required=True, help="path to the .spec file carrying the cargolock2rpm markers")
    u.add_argument("--lockfile", "-l", required=True, help="Cargo.lock of the new version")
    u.add_argument("--name", required=True, help="RPM-ish package name")
    u.add_argument("--version", required=True, help="new package version")
    u.add_argument("--first-source", type=int, default=3,
                   help="first SourceN index for the crate list (default: 3)")
    u.add_argument("--spec-name-macro", default=None, metavar="MACRO",
                   help="emit metadata Source lines as MACRO-%%{version}-... (e.g. '%%{pypi_name}')")

    v = sub.add_parser("verify", help="verify an existing directory of .crate files against a manifest")
    v.add_argument("manifest", help="path to *-cargo-checksums.txt")
    v.add_argument("--dir", "-d", default=".", help="directory holding the .crate files (default: .)")

    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "generate":
        git_deps = dict(args.git_dep)
        skips = set(args.skip)
        registry_templates = dict(args.registry_template)
        result = generate(
            args.lockfile,
            pkg_name=args.name,
            pkg_version=args.version,
            first_source=args.first_source,
            spec_name_macro=args.spec_name_macro,
            skips=skips,
            git_deps=git_deps,
            ignore_git_deps=args.ignore_git_deps,
            strict_checksums=args.strict_checksums,
            registry_templates=registry_templates,
        )
        # fill version on git-dep overrides from the lockfile when possible
        written = write_outputs(
            result, args.output_dir,
            pkg_name=args.name, pkg_version=args.version,
            lockfile=args.lockfile,
        )
        for warning in result.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        print(f"generated {result.crate_count} crate sources + checksums manifest")
        for path in written:
            print(f"  {path}")
        return 0

    if args.command == "fetch":
        ensured = fetch(args.manifest, target_dir=args.dir, lockfile=args.lockfile)
        print(f"fetched/verified {len(ensured)} files")
        return 0

    if args.command == "update-spec":
        result = generate(
            args.lockfile,
            pkg_name=args.name,
            pkg_version=args.version,
            first_source=args.first_source,
            spec_name_macro=args.spec_name_macro,
        )
        changed = update_spec_sources(args.spec, result.sources)
        print("spec updated" if changed else "spec already up to date")
        for warning in result.warnings:
            print(f"warning: {warning}", file=sys.stderr)
        return 0

    if args.command == "verify":
        return 0 if verify(args.manifest, target_dir=args.dir) else 1

    return 2


if __name__ == "__main__":
    raise SystemExit(main())
