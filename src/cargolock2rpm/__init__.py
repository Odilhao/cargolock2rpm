"""cargolock2rpm — per-crate RPM vendoring for Cargo projects.

Reads a Cargo.lock and generates the RPM packaging artifacts npm2rpm-style:

* one small ``SourceN`` per crate (``.crate`` tarball from static.crates.io),
  individually git-annexed,
* a git-tracked ``*-cargo-checksums.txt`` manifest (sha256sum format),
* ``Provides: bundled(crate(...))`` lines,
* a prep snippet for the ``%cargolock2rpm_prep`` macro.
"""

__version__ = "0.1.1"
