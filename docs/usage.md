# Usage — cargolock2rpm

cargolock2rpm replaces the manual "regenerate vendor tarball, upload to
downloads.theforeman.org, update the spec" cycle for Rust-bearing packages
with npm2rpm-style per-crate vendoring:

| Before | After |
|---|---|
| 1 opaque `Source1` vendor tarball (~20-100 MB), manually regenerated | 1 small `SourceN` per crate (annexed; ~KB each, deduped across packages) |
| manual `cargo vendor` + upload to downloads.theforeman.org | `cargolock2rpm fetch` from static.crates.io + `git annex add` |
| opaque tarball diffs; CVE triage = open tarball | one-line diff per crate bump; checksums from `Cargo.lock` |
| `Provides: bundled(crate(...))` handwritten or missing | automatic via `%cargo_vendor_manifest` + `%license cargo-vendor.txt` (EL9/EL10) |

Validated end-to-end: python-pydantic-core 2.50.4 builds with `obal scratch`
on rhel-9/rhel-10 with 101 per-crate sources
([pilot details](proposal.md#pilot-results)).

## Install

```console
$ pip install cargolock2rpm        # the generator tool (developers + CI)
$ # the buildroot only needs the macros package:
$ dnf install cargolock2rpm-macros # from COPR odilhao/cargolock2rpm
```

The COPR <https://copr.fedorainfracloud.org/coprs/odilhao/cargolock2rpm/>
publishes `cargolock2rpm-macros` for rhel-9/rhel-10 x86_64 (built by
[packit](https://packit.dev) on each GitHub release of
[Odilhao/cargolock2rpm](https://github.com/Odilhao/cargolock2rpm)).

## Packaging workflow

Given a package `python-foo` version `1.2.3` whose sdist contains a
`Cargo.lock`:

```console
# 1. download the sdist and extract Cargo.lock (upstream release)
$ spectool --get-files --directory packages/python-foo python-foo.spec
$ tar xOf foo-1.2.3.tar.gz foo-1.2.3/Cargo.lock > /tmp/Cargo.lock

# 2. generate the packaging artifacts (deterministic, offline)
$ cargolock2rpm generate --lockfile /tmp/Cargo.lock \
    --name python-foo --version 1.2.3 -o packages/python-foo

# 3. download the crates, verifying each against the Cargo.lock checksum
$ cargolock2rpm fetch packages/python-foo/python-foo-1.2.3-cargo-checksums.txt \
    --dir packages/python-foo --lockfile /tmp/Cargo.lock

# 4. commit: manifest to git, crates to git-annex
$ cd packages/python-foo
$ git add *-cargo-checksums.txt *.spec
$ find . -name '*.crate' -exec git annex add {} +
```

Or use the helper script (the `add_npm_package.sh` analog):
`scripts/update_rust_package.sh python-foo 1.2.3`.

### Generated artifacts

| File | Treatment | Purpose |
|---|---|---|
| `sources.inc` | paste into spec | `SourceN: https://static.crates.io/crates/<n>/<n>-<v>.crate` lines + the checksums manifest as the final Source |
| `<pkg>-<version>-cargo-checksums.txt` | plain git (never annexed) | sha256sum-format manifest mirroring `Cargo.lock`; consumed by `%cargolock2rpm_prep` at build time |
| `provides.inc` | optional (see below) | `Provides: bundled(crate(...)) = <version>` lines |
| `prep.snippet` | paste into spec | the `%prep` invocation |

### Spec integration

```rpm
Source0: https://files.pythonhosted.org/packages/source/f/foo/foo-%{version}.tar.gz
# ... Source1..SourceN from sources.inc ...
Source{last}: %{name}-%{version}-cargo-checksums.txt

BuildRequires:  rust-toolset
BuildRequires:  cargolock2rpm-macros

# EL9/EL10 generate bundled(crate(...)) Provides automatically from
# cargo-vendor.txt; provides.inc is only a fallback for older targets.
%files
%license cargo-vendor.txt

%prep
%autosetup -n foo-%{version}
%cargolock2rpm_prep
%cargo_vendor_manifest
```

What `%cargolock2rpm_prep` does at build time (no network, no cargo needed
in %prep):

1. finds the `*-cargo-checksums.txt` Source among `%{sources}`;
2. for every `*.crate` Source: verifies the tarball's sha256 against the
   manifest (which mirrors `Cargo.lock`) **before unpacking**, untars it
   into `vendor/<name>-<version>/` (crates.io `.crate` archives already
   contain the `--versioned-dirs` layout and the normalized `Cargo.toml`);
3. writes `.cargo-checksum.json` per crate with a full per-file sha256 map
   (same scheme as `cargo vendor`) and the package checksum from the
   manifest (`null` for unverified/git-dep tarballs);
4. hands off to the stock `%cargo_prep -v vendor`.

### Scratch builds (obal)

```console
$ cd pulpcore-packaging   # worktree/branch with the converted package
$ obal scratch python-foo
```

The scratch COPR project needs the macros package. In
`package_manifest.yaml`, add the COPR repo to the target's
`copr_project_chroots` → `external_repos` (per chroot):

```yaml
external_repos:
  - "{{ pulpcore_staging }}/rhel-{{ rhel_9 }}-x86_64"
  - "https://download.copr.fedorainfracloud.org/results/odilhao/cargolock2rpm/rhel-{{ rhel_9 }}-x86_64"
```

`obal scratch` copies `external_repos` into the temporary scratch project,
so this works from a disposable worktree without touching the persistent
staging project.

## CLI reference

```
cargolock2rpm generate [-l Cargo.lock] --name NAME --version VERSION
    [-o DIR] [--first-source N] [--skip NAME[=VERSION]]
    [--git-dep NAME=[sha256:]tarball] [--ignore-git-deps]
    [--strict-checksums] [--registry-template PREFIX=URL_TEMPLATE]

cargolock2rpm fetch MANIFEST [-d DIR] [--lockfile Cargo.lock]
    # downloads + verifies every .crate; idempotent; retries per file

cargolock2rpm verify MANIFEST [-d DIR]
    # checks an existing directory against the manifest
```

Notes:

* `--lockfile` on `fetch` gives exact download URLs; without it the
  name/version split is inferred from the filename (crate versions may
  contain hyphens — e.g. `wasi 0.14.2+wasi-0.2.4` — so prefer `--lockfile`).
* Git dependencies (`source = "git+https://..."`) have no `.crate` tarball:
  `generate` fails loudly listing them; provide pre-made tarballs via
  `--git-dep` (top-level dir `<name>-<version>/`, annexed like a crate,
  `package:null` in `.cargo-checksum.json`) or `--ignore-git-deps`.
* `Cargo.lock` formats v1–v4 are supported (stdlib `tomllib`).

## Reproducibility guarantees

* Generation is a pure function of `Cargo.lock`: sorted (name, version)
  order, stable `SourceN` numbering, byte-identical outputs (golden-file
  tested).
* Crate bytes are pinned by the `Cargo.lock` sha256 — verified twice
  (`fetch` and `%cargolock2rpm_prep`), and a third time by cargo itself
  against `.cargo-checksum.json`.
* A crate bump is exactly: one new annexed `.crate`, one manifest line
  changed, one spec Source line changed — trivially reviewable and
  CVE-triage friendly.

## Testing this repo

```console
$ pip install -e .[test]
$ pytest                                   # unit tests
$ tests/integration/e2e_pydantic.sh        # real end-to-end (downloads ~10 MB)
```

`tests/integration/extract_macro.py` keeps the macros file as the single
source of truth: it extracts the `%cargolock2rpm_prep` body into a
standalone script (simulating rpm's `%`/`\` expansion) so the same shell
logic is tested without a buildroot.
