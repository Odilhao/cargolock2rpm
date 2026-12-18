# cargolock2rpm

Turn a `Cargo.lock` into per-crate RPM packaging artifacts, npm2rpm-style:
one small `SourceN` per crate tarball (git-annexed individually) instead of
one big opaque vendor archive — making crate updates and CVE bumps a
reviewable one-line diff and removing the manual vendor-tarball
regenerate/upload/host cycle.

Built for [theforeman/pulpcore-packaging](https://github.com/theforeman/pulpcore-packaging)
python packages with Rust extensions (pydantic-core, cryptography, nh3, uv,
pysequoia, …) but applicable to any RPM-packaged Cargo project targeting
EL9/EL10 where a full `rust-*` dependency tree is not available.

## How it works

1. A crates.io `.crate` file is a gzipped tar whose top-level directory
   `<name>-<version>/` already contains the normalized `Cargo.toml` — it is
   byte-for-byte what `cargo vendor` puts in `vendor/`. So assembling the
   vendor tree is just untarring the per-crate Sources.
2. `Cargo.lock` pins every crate with an sha256 checksum — that is the
   integrity manifest, shipped as a git-tracked
   `<pkg>-<version>-cargo-checksums.txt` Source (the analog of npm2rpm's
   `package-lock.json` Source).
3. The `%cargolock2rpm_prep` macro (from the companion
   `cargolock2rpm-macros` package) assembles `vendor/`, verifies each
   `.crate` against the manifest, writes `.cargo-checksum.json` per crate
   and calls the stock `%cargo_prep -v vendor` (available on EL9/EL10).

## Quick start

```console
$ pip install cargolock2rpm

$ cd packages/python-pydantic-core
$ cargolock2rpm generate --lockfile Cargo.lock \
    --name python-pydantic-core --version 2.50.4 -o .
generated 46 crate sources + checksums manifest
  ./sources.inc
  ./python-pydantic-core-2.50.4-cargo-checksums.txt
  ./provides.inc
  ./prep.snippet

$ cargolock2rpm fetch python-pydantic-core-2.50.4-cargo-checksums.txt -d .

$ git add *-cargo-checksums.txt sources.inc
$ find . -name '*.crate' -exec git annex add {} +
```

Paste `sources.inc` and `provides.inc` into the spec, use the
`%cargolock2rpm_prep` snippet in `%prep`, add
`BuildRequires: cargolock2rpm-macros`, and build with obal/mock as usual.

## Development

```console
$ pip install -e .[test]
$ pytest
```

Design and research notes live in `docs/research.md` and `docs/design.md`.
