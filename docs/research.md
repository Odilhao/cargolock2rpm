# Research — cargolock2rpm (M1)

Goal: automate vendoring + RPM packaging of Rust crates for pulpcore-packaging,
mirroring what npm2rpm does for npm packages: one small source tarball per
dependency, tracked with git-annex, instead of one big opaque vendor archive.

## 1. Current state in pulpcore-packaging

Verified against the `theforeman/pulpcore-packaging` checkout (this repo's
`.research/pulpcore-packaging`, annex SHA256E backend).

### Pattern today
- Rust-bearing packages ship **one vendor archive per package** as `Source1`,
  next to the upstream sdist `Source0`:
  `Source1: https://downloads.theforeman.org/vendor/<name>-<version>-vendor.tar.{gz,xz}`
- Specs consume it with `%cargo_prep -V 1` (tarball unpacked to `./vendor`,
  crates-io replaced by the directory source). `BuildRequires: rust-toolset`.
- Packages with Rust content: python-cryptography, python-maturin,
  python-nh3, python-pydantic-core, python-pysequoia, python-rpm-rs,
  python-rpmrepo-metadata, python-rfc3161-client, python-truststore,
  python-uv, python-uv-build, python-dulwich, python-json-stream-rs-tokenizer,
  python-httpx2/httpcore2, python-setuptools-rust, meson, createrepo_c, …
- Vendor archive generation is **manual and inconsistent**:
  - `cargo vendor --versioned-dirs` (nh3)
  - `cargo vendor-filterer --all-features --platform=x86_64-unknown-linux-gnu`
    (pydantic-core, uv — in a container, since vendor-filterer needs network)
  - `python-cryptography/vendor_rust.py` — bespoke script with a
    reproducible-tar helper (fixed uid/gid/mtime/modes, sorted entries)
- Vendor archives are uploaded by hand to downloads.theforeman.org; spec
  comments document the manual recipe. `update_packages.sh` explicitly skips
  Rust packages: "vendor tarball must be regenerated manually".
- **Result: every CVE/dependabot bump of any crate requires a human to
  regenerate, upload and re-point a giant opaque tarball.** No per-crate
  provenance, no diff review, no automation.

### git-annex usage
- Both pulpcore-packaging and foreman-packaging (rpm/develop) use git-annex
  (SHA256E keys). Source files in package dirs are symlinks into
  `.git/annex/objects/`. Spec `SourceN:` URLs point to public URLs
  (registry.npmjs.org tarballs, downloads.theforeman.org vendor archives).

## 2. The npm2rpm model to replicate (foreman-packaging rpm/develop)

Verified against `theforeman/npm2rpm` master + `foreman-packaging` rpm/develop.

- npm2rpm generates **one `SourceN` per npm tarball** (URL taken from the
  lockfile's `resolved` field, so the annexed bytes are the pinned bytes by
  construction) **plus the `package-lock.json` itself as the final Source**.
- `%prep` (per spec) copies `SourceN` files into place and
  `npm ci` installs the exact tree recorded in the lockfile; the lockfile is
  the single source of truth ("Source list and lockfile derived from one
  resolution, cannot drift"). npm verifies each tarball against the lockfile's
  integrity hash.
- Repo tooling: `add_npm_package.sh` runs npm2rpm, `spectool --list-files` +
  `wget` downloads sources into the package dir, then
  `git annex add` (bundle `.tgz` are annexed individually; the lockfile is
  committed to plain git).
- Worked examples: `nodejs-babel-core` (~40 Sources), `nodejs-apollo-client`
  (~21 Sources), `nodejs-theforeman-builder` (150 Sources).
- CI updates npm packages automatically from upstream release feeds.

**The Rust equivalent is Cargo.lock + one `.crate` per lock entry**, since
Cargo.lock pins every crate with an sha256 checksum.

## 3. What the crates/RPM toolchain gives us

### `.crate` tarballs ARE the vendor layout
Verified: `https://static.crates.io/crates/<name>/<name>-<version>.crate` is a
gzipped tar whose top-level dir is exactly `<name>-<version>/` containing the
**normalized** `Cargo.toml`, `Cargo.toml.orig`, `.cargo_vcs_info.json` and all
crate files. `cargo vendor` output is simply these directories plus a
generated `.cargo-checksum.json` per crate. So a per-crate vendor tree can be
assembled by untarring `.crate` files — no cargo invocation needed at prep
time — and `.cargo-checksum.json` can be written as
`{"files": {}, "package": "<sha256 from Cargo.lock>"}` (empty files-map
skips per-file verification; the package checksum matches what cargo expects
from the lockfile; `cargo vendor` itself uses empty files-maps for non-registry
sources). To be validated with a real build in M4.

### Fedora macros (macros.rust-toolset, rpms/rust rawhide)
- `%cargo_prep -V <n>` — untar `%{S:<n>}` (big vendor tarball), use `./vendor`
  (deprecated form).
- `%cargo_prep -v <dir>` — use an already-assembled vendored directory.
  **A per-crate assembler can build `vendor/` from many small Sources and hand
  it to `%cargo_prep -v vendor`, reusing all upstream macro machinery.**
- `%cargo_prep -N` — no registry setup at all.
- The macro writes `.cargo/config.toml` (build profile, CFLAGS env, vendored
  directory source replacing crates-io).

### Fedora Rust packaging guidelines
Source: https://docs.fedoraproject.org/en-US/packaging-guidelines/Rust/
(plus review from the agentic-pulpcore-packaging expert session):

- Bundling SHOULD be avoided, but when vendored (the only realistic option for
  EL targets without a full rust-* dep tree):
  - **Each bundled crate MUST be represented**:
    `Provides: bundled(crate(<crate>)) = <version>` in the package containing
    the Rust component.
  - `%cargo_vendor_manifest` must generate `cargo-vendor.txt` and that file
    must be shipped as `%license`.
  - `%cargo_generate_buildrequires` must NOT be used with vendored deps.
  - A vendored library must not expose a Rust `-devel` interface.
- `License:` must be an SPDX expression covering the bundled crates
  (python-uv-build spec shows an aggregated SPDX expression; LicenseRef-* is
  not a blanket escape hatch).
- rust2rpm is the spec generator upstream; its vendor modes do not cover our
  per-crate assembly case.

**There is no existing Fedora/EPEL/Foreman macro or tool that assembles a
Cargo vendor tree from per-crate SourceN archives.** That gap is precisely
what cargolock2rpm fills.

## 4. Hermeto (for reference)

- Used at Red Hat for hermetic (offline) container builds; its cargo backend
  runs `cargo vendor --locked --versioned-dirs --no-delete
  --respect-source-config <dir>` and writes a sanitized `.cargo/config.toml`,
  producing one big vendor directory — no RPM integration, no per-crate
  sources. Confirms the lockfile-driven vendor model but offers nothing to
  reuse directly for RPM packaging.

## 5. Design implications for cargolock2rpm

- **Input:** a `Cargo.lock` (normally inside the upstream sdist).
- **Outputs:**
  1. spec snippet: `SourceN: https://static.crates.io/crates/<n>/<n>-<v>.crate`
     per registry crate (sorted for reproducibility; N must not collide with
     existing sources), plus a checksums manifest as the last Source
     (analogous to npm2rpm's lockfile Source) when the lock isn't already in
     the sdist or needs normalization;
  2. `Provides: bundled(crate(<name>)) = <version>` list (license-compliant
     bundling metadata) and license-summary support;
  3. a prep macro (own macros package, e.g. `cargolock2rpm-macros`) that
     untars every `.crate` Source into `vendor/`, writes
     `.cargo-checksum.json` from the manifest, then calls `%cargo_prep -v`;
  4. a fetch/annex helper for humans and CI:
     `spectool --list-files`-style list → wget → `git annex add`.
- **Reproducibility:** Cargo.lock sha256 checksums pin every crate; sorted
  output; no cargo/network at prep time.
- **Git deps / path deps / non-crates.io registries:** lock entries with
  `git+…` sources can't be a `.crate` tarball; MVP must detect and fail with
  a clear message; later, generate a git snapshot tarball at vendoring time
  (one-time, in CI) — flagged as an open design question.
- **Scale risk:** large trees (uv ≈ 500+ crates) mean hundreds of SourceN
  entries; rpm/spectool/mock handle many sources in principle but this needs
  an end-to-end prototype (SRPM size, obal scratch build, annex retrieval).
- **obal:** scratch builds only (`obal scratch <package>`, needs `--apply` in
  the agent harness); sources must be retrievable in the build environment,
  not just annex pointers. Validate in the target repo/CI context (upstream
  COPR vs downstream Brew behave differently).

## 6. Open questions / to validate

1. Does cargo accept `{"files":{},"package":"<sha>"}` checksums for registry
   crates assembled from `.crate` tarballs? (prototype + mock build)
2. `spectool`/mock/koji behavior with ~500 SourceN entries (uv-scale).
3. Whether `.cargo-checksum.json` with empty files-map passes
   `%cargo_vendor_manifest` and `cargo tree --offline`.
4. Best public URL for crates: static.crates.io direct vs
   downloads.theforeman.org mirrors (precedent: npm2rpm uses registry.npmjs.org
   URLs directly in specs).
5. EL9 `%cargo_prep` availability/version compatibility (rust-toolset macro
   set) — EL9 macros differ from rawhide; need `-v` support check.

## 7. Sources

- `.research/pulpcore-packaging` (spec examples: python-pydantic-core,
  python-uv, python-cryptography, python-nh3; update_packages.sh skip logic)
- `.research/npm2rpm` (lib/lockfile.js, lib/spec_file_generator.js)
- `.research/fpk` = foreman-packaging rpm/develop (add_npm_package.sh,
  nodejs-babel-core/nodejs-apollo-client specs)
- `.research/hermeto` (core/package_managers/cargo/main.py)
- Fedora rpms/rust `macros.rust-toolset` (rawhide)
- Expert review from session 01a274e3 (agentic-pulpcore-packaging), Dec 18 2026
