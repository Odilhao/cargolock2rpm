# Proposal — per-crate Rust vendoring for pulpcore-packaging (cargolock2rpm)

Status: draft for upstream discussion (no upstream issue/PR opened yet — this
document is the basis for that conversation).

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

## License finding (pre-existing, now fixable)

The pilot made a per-crate license audit mechanical (read the `license`
field of each vendored crate's `Cargo.toml`). For pydantic-core 2.50.4's
101 crates the aggregate is **not** plain MIT:

| Licenses | Count |
|---|---|
| MIT OR Apache-2.0 | 45 (+6 in deprecated `MIT/Apache-2.0` form) |
| Unicode-3.0 | 19 |
| MIT | 12 |
| Apache-2.0 OR MIT | 9 |
| Unlicense OR MIT | 2 |
| BSD-2-Clause OR Apache-2.0 OR MIT | 2 |
| Apache-2.0 WITH LLVM-exception OR Apache-2.0 OR MIT | 2 |
| Zlib | 1 |
| MIT OR Apache-2.0 OR LGPL-2.1-or-later | 1 |
| Apache-2.0 WITH LLVM-exception | 1 |
| (MIT OR Apache-2.0) AND Unicode-DFS-2016 | 1 |

The current upstream spec says `License: MIT` while bundling the same
crate set in the vendor tarball — the gap **predates** this proposal.
Per-crate vendoring makes the audit reproducible; a follow-up should set
the aggregate SPDX expression and decide how license texts/notices are
packaged (`%cargo_vendor_manifest` inventories the crates; it does not
collect their texts).

## Adoption shape (what we propose)

1. **Opt-in, package by package.** Convert one pilot package first
   (pydantic-core suggested); the one-archive workflow remains the fallback
   for everything else during rollout.
2. **New package intake for the macros.** `cargolock2rpm-macros` must be
   built in the Foreman COPR (not a personal one) before any permanent
   consumer `BuildRequires`. The pilot used a temporary
   `package_manifest.yaml` override pointing at `odilhao/cargolock2rpm`
   — that is bootstrap evidence only, not a production dependency. Add it
   via the repository's new-package intake rules (traceability record +
   upstream issue before the PR). Upstream repo: this project (or
   theforeman org fork, whichever upstream prefers).
3. **Spec changes per converted package** (mechanical):
   * `Source1..N` per-crate URLs + the checksums manifest as the last Source;
   * `BuildRequires: rust-toolset cargolock2rpm-macros`;
   * `%prep`: `%cargolock2rpm_prep` + `%cargo_vendor_manifest`;
   * `%files`: `%license cargo-vendor.txt`;
   * aggregate `License:` from the per-crate audit.
4. **Automation parity with npm2rpm:** `scripts/update_rust_package.sh`
   (add_npm_package.sh analog) and an example GitHub Actions workflow are
   in the repo; update_packages.sh can stop skipping Rust packages that
   carry `*-cargo-checksums.txt`.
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
* **Policy compliance:** automatic `bundled(crate(...))` Provides and
  `cargo-vendor.txt` inventories on every EL9/EL10 build — Fedora Rust
  packaging bundling requirements satisfied by construction.
