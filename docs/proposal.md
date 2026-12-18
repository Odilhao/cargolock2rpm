# Proposal — per-crate Rust vendoring for pulpcore-packaging (cargolock2rpm)

Status: **pilot proposal** for upstream discussion — not a repository-wide
policy change. One package, opt-in, with the one-archive workflow as
fallback. No upstream issue/PR opened yet; this document is the basis for
that conversation.

## The problem

pulpcore-packaging ships Rust-bearing Python packages (pydantic-core,
cryptography, nh3, uv, pysequoia, …) with **one large vendor archive per
package** as `Source1`, hosted at downloads.theforeman.org/vendor/. Every
crate bump — including CVE resolution — requires a human to run
`cargo vendor` / `cargo vendor-filterer`, create a reproducible tarball,
upload it, and update the spec. `update_packages.sh` explicitly skips these
packages. The tarballs are opaque: no per-crate provenance, no reviewable
diffs, no automation, no automatic `bundled()` metadata.

foreman-packaging solved the equivalent npm problem with npm2rpm's per-file
vendoring: one small `SourceN` per dependency tarball, individually
git-annexed, plus the lockfile as a Source. Updates are automated and each
dependency bump is a one-line diff.

## What cargolock2rpm does

The same model for crates:

* `cargolock2rpm` (Python CLI, stdlib-only) reads a `Cargo.lock` and
  generates: per-crate `SourceN` lines (static.crates.io URLs), a
  git-tracked `<pkg>-<version>-cargo-checksums.txt` manifest (sha256sum
  format, mirroring Cargo.lock checksums — the analog of npm2rpm's
  `package-lock.json` Source), `Provides: bundled(crate(...))` lines, and
  the `%prep` snippet.
* `cargolock2rpm-macros` (RPM, ~30 lines of shell) provides
  `%cargolock2rpm_prep`: verifies each `.crate` Source against the
  manifest **before unpacking**, untars them into `vendor/` (crates.io
  `.crate` archives already contain the `--versioned-dirs` layout and the
  normalized `Cargo.toml`), writes `.cargo-checksum.json` per crate with a
  full per-file sha256 map identical to `cargo vendor` output, and hands
  off to the stock `%cargo_prep -v vendor`.
* No network and no cargo needed in `%prep`. No uploads to
  downloads.theforeman.org at all: `.crate` Sources are annexed in the
  packaging repo; spec URLs point at static.crates.io directly (same
  pattern npm2rpm uses with registry.npmjs.org).

## Pilot results (what was actually verified)

**Package:** python-pydantic-core 2.50.4 — 101 registry crates, zero git
dependencies.

| Step | Result |
|---|---|
| Generation from `Cargo.lock` (v4) | 101 crate Sources + checksums manifest, deterministic byte-identical outputs |
| Fetch + verify (twice: fetch + %prep) | all 101 sha256 checks pass, incl. the `wasi 0.14.2+wasi-0.2.4` hyphenated-version edge case |
| Vendor tree parity | `.cargo-checksum.json` files maps identical to `cargo vendor --locked --versioned-dirs` (strict superset: also verifies `.gitignore`/`.gitattributes` cargo omits) |
| `cargo check --offline --locked` | passes on the assembled tree |
| `%cargo_vendor_manifest` | emits `cargo-vendor.txt`, shipped as `%license`; EL9/EL10 buildroots generate automatic `Provides: bundled(crate(<name>)) = <version>` for all 101 crates |
| **obal scratch builds** | **SUCCEEDED** rhel-9-x86_64 (COPR build 11545447) and rhel-10-x86_64 (COPR build 11545448), temporary project `@theforeman/pulpcore-3.118-staging-scratch-2a7c63f2-98e5-5d7b-90f6-7a1db512d2d4`; all 103 Sources embedded in the SRPM |
| Tooling | generator v0.1.2, macros v0.1.2 (`cargolock2rpm-macros-0.1.2-1.el9/el10`), built by packit from GitHub release into COPR `odilhao/cargolock2rpm` |

Tooling: <https://github.com/Odilhao/cargolock2rpm> (v0.1.2);
COPR: <https://copr.fedorainfracloud.org/coprs/odilhao/cargolock2rpm>.
Pilot branch: `cargolock2rpm-pilot` (disposable worktree of
pulpcore-packaging rpm/develop; not pushed upstream).

## Not yet verified (deliberate boundaries)

* Repository install / repoclosure / downstream consumer compatibility.
* Other package layouts (git dependencies, alternate registries,
  path/workspace deps beyond the sdist) — currently hard errors in the
  generator with a clear message; supported only after separate testing.
* uv-scale (~500 Sources): SRPM size, mock/COPR source-handling and annex
  hydration at that volume. (Precedent: nodejs-theforeman-builder ships
  150 Sources.)
* License expression and shipped notices — see below.

## License finding (open work, not yet resolved)

The pilot made a per-crate license audit mechanical: the `license` field
of each vendored crate's `Cargo.toml` can be read directly from the
assembled vendor tree. For the pilot's resolved lockfile (pydantic-core
2.50.4, 101 crates) the per-crate expressions are:

| Per-crate Cargo expression | Count |
|---|---|
| MIT OR Apache-2.0 | 45 |
| Unicode-3.0 | 19 |
| MIT | 12 |
| Apache-2.0 OR MIT | 9 |
| MIT/Apache-2.0 (deprecated SPDX slash form — normalize only after checking the crate's license/metadata semantics) | 6 |
| Unlicense OR MIT | 2 |
| BSD-2-Clause OR Apache-2.0 OR MIT | 2 |
| Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT | 2 |
| Zlib | 1 |
| MIT OR Apache-2.0 OR LGPL-2.1-or-later | 1 |
| Apache-2.0 WITH LLVM-exception | 1 |
| (MIT OR Apache-2.0) AND Unicode-DFS-2016 | 1 |

Open items before any converted package may claim license compliance —
none of these are done yet:

1. Build the RPM `License:` expression preserving each crate's
   parenthesized expression (NOT a flat AND of all identifiers), then
   validate it against Fedora's accepted-license data and the target RPM
   parser.
2. Audit the actual NVR proposed for conversion: the currently packaged
   pydantic-core and the pilot 2.50.4 may have different lockfiles/crate
   sets; this table describes the pilot lockfile only. The existing
   upstream spec's `License: MIT` is context, not evidence that the
   current spec is compliant.
3. Decide how required license texts/notices are copied into the binary
   RPM and reviewed. `%cargo_vendor_manifest`/`cargo-vendor.txt`
   inventories the bundled crates (and drives the automatic
   `bundled(crate(...))` Provides); it is **not** license text and does
   not by itself prove `License:` completeness.

## Adoption shape (what we propose)

1. **Opt-in, package by package.** Convert one pilot package first
   (pydantic-core suggested); the one-archive workflow remains the fallback
   for everything else during rollout.
2. **New package intake for the macros.** `cargolock2rpm-macros` must be
   built in the Foreman COPR (not a personal one) before any permanent
   consumer `BuildRequires`. The pilot used a temporary
   `package_manifest.yaml` override pointing at `odilhao/cargolock2rpm`
   — that is bootstrap evidence only, not a production dependency.
   Before any add-package PR: create a traceability record (why the
   package exists, which package/version requires it and in what
   dependency order, evidence that the macro RPM itself carries no
   Rust/vendored content) with the repository's new-package intake
   tooling, open the public upstream issue referencing that record (no
   internal/Jira references), and include EL9/EL10 build +
   install/repoclosure + consumer-matrix results. Upstream repo: this
   project (or theforeman org fork, whichever upstream prefers). The
   `cargolock2rpm` CLI itself stays a developer/CI tool (pip-installed)
   and is not part of the intake unless upstream wants it packaged too.
   Downstream (Brew): same new-package flow (traceability record, Stream
   Snap ticket, package-add MR), and the built NVR must be present in the
   relevant Brew build tags for EL9/EL10 **before** any converted
   consumer build. Consumers explicitly `BuildRequire` both
   `cargolock2rpm-macros` and `rust-toolset` (the custom macro expands to
   `%cargo_prep`, which rust-toolset provides). Brew is otherwise
   unverified — tag inheritance and buildroot contents must be confirmed
   with a converted-consumer scratch build, not assumed from COPR parity.
3. **Spec changes per converted package** (mechanical):
   * `Source1..N` per-crate URLs + the checksums manifest as the last Source;
   * `BuildRequires: rust-toolset cargolock2rpm-macros`;
   * `%prep`: `%cargolock2rpm_prep` + `%cargo_vendor_manifest`;
   * `%files`: `%license cargo-vendor.txt`;
   * aggregate `License:` from the per-crate audit.
4. **Automation parity with npm2rpm, at the CI level (proposed):** the
   existing `Update Lib Packages` workflow (generate-package-list.yml →
   update_packages.sh matrix → PR per bump) could stop skipping converted
   Rust packages entirely. The spec carries a `# BEGIN/END cargolock2rpm
   sources` marker block that `cargolock2rpm update-spec` replaces
   mechanically from the new version's Cargo.lock, and
   `scripts/update_rust_package.sh --ci` is a drop-in rust branch for
   update_packages.sh (regenerates artifacts, removes stale sources,
   stages spec + manifest + annexed crates; no manual spec edits),
   guard-tested with a simulated bump-rpms job (docs/usage.md "CI
   integration"). Unconverted Rust packages fail the job explicitly
   rather than silently shipping a stale vendor tarball. This is
   helper-side support plus a suggested upstream snippet — actual
   adoption requires the upstream workflow patch, the macros intake into
   the Foreman COPR, the annex-copy path, and validation in the real
   bump-rpms job.
5. **Staged follow-up matrix:** (a) install/repoclosure tests on the
   staging repos; (b) uv-scale prototype (~500 Sources); (c) git-dep
   handling design; (d) license-text packaging.

## Why this is worth it

* **CVE resolution speed:** a crate bump becomes: new `.crate` annexed +
  one manifest line + one Source line — mechanically reviewable, no
  manual tarball hosting, automatable end-to-end (the goal that motivated
  this work).
* **Deduplication:** annex SHA256E keys mean shared crate versions across
  packages (pydantic-core ↔ nh3 ↔ uv) store one object.
* **Integrity:** bytes verified three ways (fetch, %prep, cargo itself
  against Cargo.lock checksums).
* **Bundling transparency:** automatic `bundled(crate(...))` Provides and
  `cargo-vendor.txt` inventories on every EL9/EL10 build. (Bundling
  *metadata* is automatic; License expression/notice compliance remains
  open — see the license section above.)
