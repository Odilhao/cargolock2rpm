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
| `sources.inc` | paste into spec | `Source1: <manifest>` + `Source2: <Cargo.lock copy>` at fixed head positions (static across updates; macro-named with `--spec-name-macro`, e.g. `%{pypi_name}-%{version}-cargo-checksums.txt`), then the per-crate `SourceN: https://static.crates.io/crates/<n>/<n>-<v>.crate` lines from `Source3` |
| `<pkg>-<version>-cargo-checksums.txt` | plain git (never annexed) | sha256sum-format manifest mirroring `Cargo.lock`; consumed by `%cargolock2rpm_prep` at build time |
| `<pkg>-<version>-Cargo.lock` | plain git (never annexed) | **provenance**: the exact lock the vendoring was generated from — the npm2rpm `package-lock.json` analog. The MR diff shows the full resolution change; the SRPM carries it for traceback (e.g. foreman-packaging#14528's package-lock.json diff). `%prep` does not consume it; the sdist's own lock governs the build (and any drift between the two is caught by cargo's checksum verification) |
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

%build
%pyproject_wheel
# cargo-vendor.txt is generated AFTER the Rust build (guidelines: %build)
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

### Brew (downstream)

Same `BuildRequires` story as COPR but with a real intake step:
`cargolock2rpm-macros` is a normal new package (noarch, macro-only — the
existing `pyproject-rpm-macros` spec is the precedent: install under
`%{_rpmmacrodir}`, own the macro file in `%files`). Prepare the
traceability record, add the package via the Stream Snap ticket, and
ensure the built NVR lands in the Brew build tags for EL9/EL10 **before**
any converted consumer build. Consumers `BuildRequire` both
`cargolock2rpm-macros` and `rust-toolset` (the custom macro expands to
`%cargo_prep`, which rust-toolset provides). Brew remains unverified
until a converted consumer scratch-builds there — do not assume COPR
parity for tag inheritance or buildroot contents.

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

## CI integration (generate-package-list.yml style)

pulpcore-packaging's `Update Lib Packages` workflow
(`.github/workflows/generate-package-list.yml`) resolves which packages
need updates and runs `update_packages.sh` per package in a matrix, opening
a PR per bump. It currently **skips Rust-bearing packages** after
`rpmdev-bumpspec` ("vendor tarball must be regenerated manually"), so those
PRs would be incomplete.

With per-crate vendoring the same flow *can* complete automatically
(guard-tested helper-side; see the note below on adoption status),
because the spec carries a marked SourceN block that is replaced
mechanically:

```rpm
# BEGIN cargolock2rpm sources
Source1: https://static.crates.io/crates/ahash/ahash-0.8.12.crate
...
Source{last}: %{name}-%{version}-cargo-checksums.txt
# END cargolock2rpm sources
```

Integration pieces (all shipped here):

* `cargolock2rpm update-spec --spec <spec> --lockfile <Cargo.lock> --name
  <pkg> --version <ver>` — replaces the marked block from a fresh
  Cargo.lock resolution; fails loudly if the markers are missing
  (first-time conversion stays a manual/pilot operation).
* `scripts/update_rust_package.sh --ci <pkg> <ver>` — the full
  `update_packages.sh` rust branch, run from the packaging repo root:
  resolves the sdist URL, extracts `Cargo.lock`, runs `generate` +
  `update-spec` + `fetch`, removes stale manifests/crates no longer in the
  lockfile, and stages spec + manifest + annexed crates. No commit — the
  CI workflow commits via its own PR machinery.
* Suggested upstream change to `update_packages.sh` (replacing the skip):

```bash
if grep -q '^# BEGIN cargolock2rpm sources' "$SPEC_FILE"; then
    # per-crate vendoring: regenerate mechanically
    ../path/to/update_rust_package.sh --ci "$pkg" "$NEW_VERSION"
elif grep -qE 'rust-toolset|%cargo_prep|downloads\.theforeman\.org/vendor/' "$SPEC_FILE"; then
    # unconverted Rust package: an automated bump would leave the spec
    # pointing at a stale vendor tarball, so FAIL the job explicitly.
    # (If upstream prefers a soft skip — letting humans handle these —
    # replace exit 1 with an explicit skip marker AND make the PR body
    # carry the warning; do not let the bump finish silently.)
    echo "Rust package not yet converted to per-crate vendoring — vendor tarball must be regenerated manually" >&2
    exit 1
fi
```

* Job prerequisites in `generate-package-list.yml`'s `bump-rpms` matrix:
  `git-annex` (already installed there), `pip install cargolock2rpm`,
  and — for pushing buildable branches — an authenticated
  `git annex copy --to <remote>` step (plain `git push` moves annex
  pointers only).

Note: everything above is **helper-side CI support plus a suggested
upstream snippet** — it is not yet an adopted pulpcore-packaging CI
integration. That requires the actual workflow patch, the
cargolock2rpm-macros intake into the Foreman COPR/staging, the
annex-copy path, and validation in the real bump-rpms job.

Guard-tested flow (simulated bump-rpms job): spec with markers for an old
version + stale manifest + stale crate → `--ci` update → spec block
replaced, stale sources removed, 101 crates staged, spec/manifest/annex
ready for commit — zero manual spec edits.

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
