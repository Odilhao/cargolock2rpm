# Design — cargolock2rpm (M2)

## Problem statement

pulpcore-packaging ships Rust-bearing Python packages with one large manual
vendor archive (`Source1` on downloads.theforeman.org). Every crate bump
requires regenerating, re-uploading and re-pointing an opaque tarball by
hand. npm2rpm solved the equivalent npm problem by emitting **one small
SourceN per dependency** (git-annex tracked) plus a lockfile Source, making
updates automatic and reviewable. cargolock2rpm does the same for Cargo.lock.

## Core insight

1. A crates.io `.crate` file is a gzipped tar whose top dir is
   `<name>-<version>/` containing the **normalized** `Cargo.toml` — it *is*
   the `cargo vendor` directory content. Assembling `vendor/` = untarring
   `.crate` files; no cargo, no network needed at prep time.
2. Cargo.lock pins every crate with an sha256 — this is the integrity
   manifest for free (npm2rpm needs package-lock.json; cargo already ships
   it inside the sdist).
3. Fedora's `%cargo_prep -v <dir>` consumes an assembled vendor directory,
   so we reuse all upstream macro machinery and only add the assembly step.
   (Source of truth for availability is the *shipped buildroot content*,
   verified on real errata: EL9 `rust-toolset 1.97.1-4.el9_9` and EL10
   `rust-toolset-srpm-macros 1.97.1-5.el10_3` both provide `%cargo_prep -v`
   and `%cargo_vendor_manifest` — confirmed by the PR-CI scratch builds.
   Public c9s/c10s git branches carry the same macros today, but branch
   content can lag or diverge from shipped errata; don't rely on it.)
4. `for src in %{sources}` is a proven EL9/EL10 rpm idiom (used by
   nodejs-babel-core et al. in production) to iterate all SourceN in %prep.

## Components

```
┌──────────────────┐   Cargo.lock    ┌────────────────────────────┐
│ cargolock2rpm    │ ──────────────► │ sources.inc        (SourceN │
│ (python CLI,     │                 │                      lines) │
│  stdlib only)    │                 │ cargo-checksums.txt (git-   │
│                  │                 │                      tracked)│
│                  │                 │ provides.inc       (bundled │
│                  │                 │                      crates)│
└────────┬─────────┘                 │ prep.snippet       (%prep   │
         │ fetch                     │                      usage) │
         ▼                           └────────────────────────────┘
  *.crate files ──► git annex add ──► commit ──► obal scratch
```

1. **`cargolock2rpm`** — Python 3.10+, stdlib-only CLI (like npm2rpm is to
   npm: a generator run by humans and CI, never inside the buildroot).
2. **`cargolock2rpm-macros`** — a tiny RPM macros package providing
   `%cargolock2rpm_prep`, consumed by specs.

## CLI contract

```
cargolock2rpm generate [OPTIONS]
  --lockfile PATH          Cargo.lock to read (default: ./Cargo.lock)
  --name NAME              RPM-ish package name (for generated file names)
  --version VERSION        package version
  --first-source N         first SourceN index to use (default 1; Source0 is
                           assumed to be the upstream sdist)
  --output-dir DIR         where to write outputs (default .)
  --git-dep NAME=SHA:TARBALL
                           escape hatch: pre-built tarball for a git
                           dependency (generated once, annexed like a crate)
  --skip NAME[=VERSION]    exclude a crate (e.g. satisfied from system)
  --ignore-git-deps        fail-soft: warn instead of error on git deps
  --strict-checksums       error if any lock entry lacks a checksum
```

Outputs (all deterministic — sorted by (name, version), stable numbering):

| File | Annexed? | Content |
|---|---|---|
| `sources.inc` | — (snippet) | `SourceN: https://static.crates.io/crates/<n>/<n>-<v>.crate` per registry crate; last Source is `Source{last}: <name>-<version>-cargo-checksums.txt` |
| `<name>-<version>-cargo-checksums.txt` | **no, plain git** | sha256sum format: `<sha256>  <name>-<version>.crate`, one line per crate (incl. `git:` markers for git-dep tarballs) |
| `provides.inc` | — (snippet) | `Provides: bundled(crate(<name>)) = <version>` per crate (Fedora bundling policy) |
| `prep.snippet` | — (snippet) | `%cargolock2rpm_prep` usage for %prep |

```
cargolock2rpm fetch [--dir DIR]
  downloads every .crate listed in cargo-checksums.txt (from static.crates.io
  or the manifest URL), verifies sha256, refuses on mismatch

cargolock2rpm verify [--dir DIR]
  checks an existing directory of .crate files against the checksums
```

### Lock entry handling

| Cargo.lock entry | Action |
|---|---|
| `[[package]]` with `source = "registry+https://github.com/rust-lang/crates.io-index"` | one SourceN `.crate`, checksum from lock |
| other registry source | same, using that registry's download URL template (`--registry URL` override); error if unknown |
| `source = "git+https://…"` | no `.crate` exists → error by default (clear message listing the dep + commit), `--git-dep NAME=SHA:TARBALL` or `--ignore-git-deps` to proceed |
| no `source` (root package / path deps) | skipped; path deps are expected inside the sdist (warned about in output) |
| duplicate (name, version) impossible; same name different versions | fine — `.crate` dirs are versioned (`--versioned-dirs` equivalent) |

### Prep-time integrity

`cargolock2rpm fetch` verifies bytes at download time; `%cargolock2rpm_prep`
re-verifies each `.crate` against `cargo-checksums.txt` (`sha256sum -c`)
**before unpacking**, then untars it and writes
`vendor/<name>-<version>/.cargo-checksum.json` with a **full per-file sha256
map** exactly like `cargo vendor` emits (computed at prep time from the
verified tree; the manifest stays small and diffable) plus the
`package` checksum from Cargo.lock, or `null` for checksum-less git-dep
tarballs.

**Validated (M3 gate, cargo 1.98):** assembled tree passes
`cargo check --offline --locked`; the generated `.cargo-checksum.json` files
maps are identical to `cargo vendor`'s (strict superset — cargo omits
`.gitignore`/`.gitattributes`, we verify them too); wrong `package` shas are
rejected by cargo; `cargo tree --offline` (`%cargo_vendor_manifest` path)
works over the assembled tree.

**EL9/EL10 provide `%cargo_vendor_manifest` and `cargo_vendor.attr`**
(verified c9s/c10s), which generates automatic
`Provides: bundled(crate(...))` from a `%license cargo-vendor.txt`. Specs
should therefore use `%cargo_vendor_manifest` + `%license cargo-vendor.txt`
as the primary bundling-metadata path; `provides.inc` is the fallback for
targets without those macros.

## The macros package

`cargolock2rpm-macros` ships one macro (pure sh, no python in buildroot):

```rpm
%cargolock2rpm_prep(VENDORDIR=vendor)\
(\
set -euo pipefail\
CHECKSUMS=""\
%{__mkdir} -p "%{VENDORDIR}"\
for src in %{sources}; do\
  case "$src" in\
    *.crate)\
      %{__tar} -xf "$src" -C "%{VENDORDIR}"\
      ;;\
    *-cargo-checksums.txt) CHECKSUMS="$src" ;;\
  esac\
done\
test -n "$CHECKSUMS" || { echo "no *-cargo-checksums.txt Source found" >&2; exit 1; }\
for src in %{sources}; do\
  case "$src" in\
    *.crate) sha256_check_one "$src" "$CHECKSUMS" ;;\
  esac\
done\
# write .cargo-checksum.json per crate dir from CHECKSUMS\
... awk/sh loop ...\
%cargo_prep -v "%{VENDORDIR}"\
)
```

(Named helper functions live in the macros file; the exact body is worked
out in M3. `sha256sum -c` is applied per file to avoid failing on
non-crate sources.)

Example spec usage (python package with maturin):

```rpm
Source0: https://files.pythonhosted.org/.../%{srcname}-%{version}.tar.gz
#include sources.inc   (or paste the SourceN lines)

BuildRequires:  rust-toolset
BuildRequires:  cargolock2rpm-macros
Provides:       bundled(crate(aho-corasick)) = 1.1.3
...

%prep
%autosetup -n %{srcname}-%{version}
%cargolock2rpm_prep

%build
%pyproject_wheel
```

`%cargo_prep -v` writes `.cargo/config.toml` replacing crates-io with the
vendored directory — everything downstream (`%pyproject_wheel` → maturin →
cargo build) already works offline exactly as with `-V 1` today.

## git-annex workflow (parity with npm2rpm)

```
cargolock2rpm generate --lockfile Cargo.lock --name python-pydantic-core --version 2.50.4 -o packages/python-pydantic-core/
cargolock2rpm fetch --dir packages/python-pydantic-core/
cd packages/python-pydantic-core/
git add *-cargo-checksums.txt *.spec
find . -name '*.crate' -exec git annex add {} +
```

- `.crate` files: `git annex add` (SHA256E dedup across packages — same
  crate versions shared by pydantic-core and nh3 store one object).
- `cargo-checksums.txt`: plain git (like `*-package-lock.json`).
- Spec `SourceN:` URLs point at `https://static.crates.io/...` directly —
  same pattern npm2rpm uses with registry.npmjs.org, so mock/spectool
  fetches work without uploads to downloads.theforeman.org. No manual
  hosting step at all.

## obal / sat-pkg-tools compatibility

- obal scratch: sources must be present/annexed in the packaging repo
  checkout (getcontent before scratch); the generated SRPM carries all
  `.crate` files + checksums file; buildroot-side requirements are only
  `cargolock2rpm-macros`, `rust-toolset`, `python3`-free (pure sh macro).
- Scratch-build validation loop (M4): run via the sat-pkg-tools wrapper
  against pulpcore-packaging; scratch only, never release; agent harness
  needs `--apply`.
- Downstream (Brew) parity is validated in the target repo/CI context, not
  assumed (per expert session guidance).

## Reproducibility strategy

- Generation is a pure function of Cargo.lock: sorted crate order, stable
  SourceN numbering, byte-identical outputs (golden-file tests in M4).
- Bytes pinned by Cargo.lock sha256; verified twice (fetch + prep).
- No timestamps/paths in outputs; `cargo-checksums.txt` uses sha256sum
  format for diffability (crate bumps = one-line diffs, reviewable, and
  diff-friendly for CVE triage).
- For git-dep tarballs (when needed): generated via
  `git archive --format=tar.gz --prefix=<name>-<version>/ <commit>` which is
  reproducible given the commit; sha256 recorded in the manifest.

## GitHub Actions / automation parity

Like npm2rpm's update CI: on a new upstream release, checkout packaging
repo, download sdist, run `cargolock2rpm generate` + `fetch`, annex, commit,
open PR (in our proposal; pulpcore-packaging itself keeps commit-only).
A reusable workflow example ships in `.github/workflows/` (M5).

## Scale considerations

- Large trees (uv ≈ 500+ crates) mean ~500 Sources. rpm handles it
  (nodejs-theforeman-builder already has 150). Risks to validate in M4:
  SRPM size/time, spectool download time, mock/koki source count limits,
  COPR-side timeouts. If blocking, fallback design: `--bundle-when
  <N>` to group beyond N crates into one annexed tarball (loses per-crate
  granularity only for the largest trees).
- crates.io rate limits: fetch is parallel-but-bounded; CI caches annex
  objects.

## Out of scope (documented, not built)

- Full rust2rpm-style spec generation (specs stay hand-maintained in
  pulpcore-packaging; we only emit snippets to paste).
- Automatic license expression aggregation (needs crates.io API metadata;
  can be added later as `cargolock2rpm licenses`).
- Path/workspace dependency vendoring beyond what ships in the sdist.

## Open items to settle during M3/M4

1. ~~empty files-map acceptance~~ — resolved: full per-file maps are
   generated at prep time; validated against `cargo vendor` output.
2. ~~`%cargo_vendor_manifest` over assembled vendor~~ — validated
   (`cargo tree --offline` works).
3. RPM Provides version escaping for pre-release semver (`1.0.0-beta.1`).
4. Where `cargolock2rpm-macros` is hosted long-term (this repo → propose to
   foreman-packaging/pulpcore-packaging; scratch-buildable SRPM in-repo for
   M4).
