%global python3_pkgversion 3.12
%global __python3 /usr/bin/python3.12

# Disable debug
%define debug_package %{nil}

# Created by pyp2rpm-3.3.8
%global pypi_name pydantic-core
%global srcname pydantic_core

Name:           python%{python3_pkgversion}-%{pypi_name}
Version:        2.50.4
Release:        1%{?dist}
Summary:        Data validation using Python type hints

License:        MIT
URL:            https://github.com/pydantic/pydantic/
Source0:        https://files.pythonhosted.org/packages/source/p/%{srcname}/%{srcname}-%{version}.tar.gz
Source1: https://static.crates.io/crates/ahash/ahash-0.8.12.crate
Source2: https://static.crates.io/crates/aho-corasick/aho-corasick-1.1.3.crate
Source3: https://static.crates.io/crates/arrayvec/arrayvec-0.7.8.crate
Source4: https://static.crates.io/crates/autocfg/autocfg-1.3.0.crate
Source5: https://static.crates.io/crates/base64/base64-0.23.1.crate
Source6: https://static.crates.io/crates/bitflags/bitflags-2.9.1.crate
Source7: https://static.crates.io/crates/bitvec/bitvec-1.0.1.crate
Source8: https://static.crates.io/crates/bumpalo/bumpalo-3.19.0.crate
Source9: https://static.crates.io/crates/cfg-if/cfg-if-1.0.0.crate
Source10: https://static.crates.io/crates/displaydoc/displaydoc-0.2.5.crate
Source11: https://static.crates.io/crates/enum_dispatch/enum_dispatch-0.3.13.crate
Source12: https://static.crates.io/crates/equivalent/equivalent-1.0.3.crate
Source13: https://static.crates.io/crates/foldhash/foldhash-0.2.0.crate
Source14: https://static.crates.io/crates/form_urlencoded/form_urlencoded-1.2.2.crate
Source15: https://static.crates.io/crates/funty/funty-2.0.0.crate
Source16: https://static.crates.io/crates/getrandom/getrandom-0.3.3.crate
Source17: https://static.crates.io/crates/hashbrown/hashbrown-0.17.1.crate
Source18: https://static.crates.io/crates/heck/heck-0.5.0.crate
Source19: https://static.crates.io/crates/hex/hex-0.4.3.crate
Source20: https://static.crates.io/crates/icu_collections/icu_collections-1.5.0.crate
Source21: https://static.crates.io/crates/icu_locid/icu_locid-1.5.0.crate
Source22: https://static.crates.io/crates/icu_locid_transform/icu_locid_transform-1.5.0.crate
Source23: https://static.crates.io/crates/icu_locid_transform_data/icu_locid_transform_data-1.5.0.crate
Source24: https://static.crates.io/crates/icu_normalizer/icu_normalizer-1.5.0.crate
Source25: https://static.crates.io/crates/icu_normalizer_data/icu_normalizer_data-1.5.0.crate
Source26: https://static.crates.io/crates/icu_properties/icu_properties-1.5.1.crate
Source27: https://static.crates.io/crates/icu_properties_data/icu_properties_data-1.5.0.crate
Source28: https://static.crates.io/crates/icu_provider/icu_provider-1.5.0.crate
Source29: https://static.crates.io/crates/icu_provider_macros/icu_provider_macros-1.5.0.crate
Source30: https://static.crates.io/crates/idna/idna-1.1.0.crate
Source31: https://static.crates.io/crates/idna_adapter/idna_adapter-1.2.0.crate
Source32: https://static.crates.io/crates/indexmap/indexmap-2.14.0.crate
Source33: https://static.crates.io/crates/itoa/itoa-1.0.11.crate
Source34: https://static.crates.io/crates/jiter/jiter-0.18.0.crate
Source35: https://static.crates.io/crates/js-sys/js-sys-0.3.77.crate
Source36: https://static.crates.io/crates/lexical-parse-float/lexical-parse-float-1.0.6.crate
Source37: https://static.crates.io/crates/lexical-parse-integer/lexical-parse-integer-1.0.6.crate
Source38: https://static.crates.io/crates/lexical-util/lexical-util-1.0.7.crate
Source39: https://static.crates.io/crates/libc/libc-0.2.185.crate
Source40: https://static.crates.io/crates/litemap/litemap-0.7.3.crate
Source41: https://static.crates.io/crates/log/log-0.4.27.crate
Source42: https://static.crates.io/crates/lru/lru-0.18.5.crate
Source43: https://static.crates.io/crates/memchr/memchr-2.7.4.crate
Source44: https://static.crates.io/crates/num-bigint/num-bigint-0.4.6.crate
Source45: https://static.crates.io/crates/num-integer/num-integer-0.1.46.crate
Source46: https://static.crates.io/crates/num-traits/num-traits-0.2.19.crate
Source47: https://static.crates.io/crates/once_cell/once_cell-1.21.3.crate
Source48: https://static.crates.io/crates/percent-encoding/percent-encoding-2.3.2.crate
Source49: https://static.crates.io/crates/portable-atomic/portable-atomic-1.6.0.crate
Source50: https://static.crates.io/crates/proc-macro2/proc-macro2-1.0.107.crate
Source51: https://static.crates.io/crates/pyo3/pyo3-0.30.1.crate
Source52: https://static.crates.io/crates/pyo3-build-config/pyo3-build-config-0.30.1.crate
Source53: https://static.crates.io/crates/pyo3-ffi/pyo3-ffi-0.30.1.crate
Source54: https://static.crates.io/crates/pyo3-macros/pyo3-macros-0.30.1.crate
Source55: https://static.crates.io/crates/pyo3-macros-backend/pyo3-macros-backend-0.30.1.crate
Source56: https://static.crates.io/crates/quote/quote-1.0.44.crate
Source57: https://static.crates.io/crates/r-efi/r-efi-5.2.0.crate
Source58: https://static.crates.io/crates/radium/radium-0.7.0.crate
Source59: https://static.crates.io/crates/regex/regex-1.13.1.crate
Source60: https://static.crates.io/crates/regex-automata/regex-automata-0.4.18.crate
Source61: https://static.crates.io/crates/regex-syntax/regex-syntax-0.8.11.crate
Source62: https://static.crates.io/crates/serde/serde-1.0.229.crate
Source63: https://static.crates.io/crates/serde_core/serde_core-1.0.229.crate
Source64: https://static.crates.io/crates/serde_derive/serde_derive-1.0.229.crate
Source65: https://static.crates.io/crates/serde_json/serde_json-1.0.151.crate
Source66: https://static.crates.io/crates/smallvec/smallvec-1.16.2.crate
Source67: https://static.crates.io/crates/speedate/speedate-0.18.0.crate
Source68: https://static.crates.io/crates/stable_deref_trait/stable_deref_trait-1.2.0.crate
Source69: https://static.crates.io/crates/strum/strum-0.28.0.crate
Source70: https://static.crates.io/crates/strum_macros/strum_macros-0.28.0.crate
Source71: https://static.crates.io/crates/syn/syn-2.0.82.crate
Source72: https://static.crates.io/crates/syn/syn-3.0.6.crate
Source73: https://static.crates.io/crates/synstructure/synstructure-0.13.1.crate
Source74: https://static.crates.io/crates/tap/tap-1.0.1.crate
Source75: https://static.crates.io/crates/target-lexicon/target-lexicon-0.13.4.crate
Source76: https://static.crates.io/crates/tinystr/tinystr-0.7.6.crate
Source77: https://static.crates.io/crates/unicode-ident/unicode-ident-1.0.12.crate
Source78: https://static.crates.io/crates/url/url-2.5.8.crate
Source79: https://static.crates.io/crates/utf16_iter/utf16_iter-1.0.5.crate
Source80: https://static.crates.io/crates/utf8_iter/utf8_iter-1.0.4.crate
Source81: https://static.crates.io/crates/uuid/uuid-1.23.4.crate
Source82: https://static.crates.io/crates/version_check/version_check-0.9.5.crate
Source83: https://static.crates.io/crates/wasi/wasi-0.14.2+wasi-0.2.4.crate
Source84: https://static.crates.io/crates/wasm-bindgen/wasm-bindgen-0.2.100.crate
Source85: https://static.crates.io/crates/wasm-bindgen-backend/wasm-bindgen-backend-0.2.100.crate
Source86: https://static.crates.io/crates/wasm-bindgen-macro/wasm-bindgen-macro-0.2.100.crate
Source87: https://static.crates.io/crates/wasm-bindgen-macro-support/wasm-bindgen-macro-support-0.2.100.crate
Source88: https://static.crates.io/crates/wasm-bindgen-shared/wasm-bindgen-shared-0.2.100.crate
Source89: https://static.crates.io/crates/wit-bindgen-rt/wit-bindgen-rt-0.39.0.crate
Source90: https://static.crates.io/crates/write16/write16-1.0.0.crate
Source91: https://static.crates.io/crates/writeable/writeable-0.5.5.crate
Source92: https://static.crates.io/crates/wyz/wyz-0.5.1.crate
Source93: https://static.crates.io/crates/yoke/yoke-0.7.4.crate
Source94: https://static.crates.io/crates/yoke-derive/yoke-derive-0.7.4.crate
Source95: https://static.crates.io/crates/zerocopy/zerocopy-0.8.25.crate
Source96: https://static.crates.io/crates/zerocopy-derive/zerocopy-derive-0.8.25.crate
Source97: https://static.crates.io/crates/zerofrom/zerofrom-0.1.4.crate
Source98: https://static.crates.io/crates/zerofrom-derive/zerofrom-derive-0.1.4.crate
Source99: https://static.crates.io/crates/zerovec/zerovec-0.10.4.crate
Source100: https://static.crates.io/crates/zerovec-derive/zerovec-derive-0.10.3.crate
Source101: https://static.crates.io/crates/zmij/zmij-1.0.6.crate
Source102: python-pydantic-core-2.50.4-cargo-checksums.txt
## cd /tmp && tar xzf pydantic_core-2.46.4.tar.gz && cd pydantic_core-2.46.4
## cargo vendor-filterer --all-features --platform=x86_64-unknown-linux-gnu
## tar czf ../pydantic_core-2.46.4-vendor.tar.gz vendor/



BuildRequires:  python%{python3_pkgversion}-devel
BuildRequires:  python%{python3_pkgversion}-pip
BuildRequires:  python%{python3_pkgversion}-packaging
BuildRequires:  python%{python3_pkgversion}-maturin
BuildRequires:  python%{python3_pkgversion}-typing-extensions >= 4.14.1
BuildRequires:  pyproject-rpm-macros

BuildRequires:  rust-toolset
BuildRequires:  openssl-devel
BuildRequires:  gcc

Requires:  python%{python3_pkgversion}-typing-extensions >= 4.16.0


%{?python_provide:%python_provide python%{python3_pkgversion}-%{pypi_name}}

%description
%{summary}


%prep
set -ex
%autosetup -n %{srcname}-%{version}
# Fix PEP 639 license field (RHEL 9 setuptools does not support SPDX string format)
sed -i 's/^license = "\(.*\)"/license = {text = "\1"}/' pyproject.toml
sed -i '/^license-files/d' pyproject.toml
# cargolock2rpm pilot: macro defined inline (long-term this is
# BuildRequires: cargolock2rpm-macros and the definition goes away)
%cargolock2rpm_prep\
(\
set -euo pipefail\
CHECKSUMS=""\
for src in %{sources}; do\
    case "$src" in\
        *-cargo-checksums.txt) CHECKSUMS="$src" ;;\
    esac\
done\
if [ -z "$CHECKSUMS" ]; then\
    echo "cargolock2rpm: no *-cargo-checksums.txt Source found" 1>&2\
    exit 1\
fi\
mkdir -p vendor\
for src in %{sources}; do\
    case "$src" in\
        *.crate)\
            base=$(basename "$src" .crate)\
            sha=$(grep "  $base.crate\$" "$CHECKSUMS" | head -n1 | cut -d" " -f1)\
            if [ "$sha" = "-" ] || [ -z "$sha" ]; then\
                echo "cargolock2rpm: $src has no checksum in manifest; vendoring unverified" 1>&2\
                sha=""\
            else\
                echo "$sha  $src" | sha256sum -c - > /dev/null\
            fi\
            tar -xf "$src" -C vendor\
            files=$(\
                cd "vendor/$base" &&\
                find . -type f ! -name .cargo-checksum.json -print0 |\
                    LC_ALL=C sort -z | xargs -0 -r sha256sum |\
                    awk '{ sha = $1; $1 = ""; sub(/^ +/, ""); f = $0;\
                           sub(/^\.\//, "", f); gsub(/\\/, "\\\\", f);\
                           gsub(/"/, "\\\"", f);\
                           printf "\"%s\":\"%s\",\n", f, sha }'\
            )\
            if [ -n "$sha" ]; then\
                printf '{"files":{%s},"package":"%s"}\n' "${files%,*}" "$sha" > "vendor/$base/.cargo-checksum.json"\
            else\
                printf '{"files":{%s},"package":null}\n' "${files%,*}" > "vendor/$base/.cargo-checksum.json"\
            fi\
            ;;\
    esac\
done\
%cargo_prep -v vendor\
)

# cargolock2rpm: assemble vendor/ from the per-crate Sources
%cargolock2rpm_prep
%cargo_vendor_manifest



%build
set -ex
%pyproject_wheel


%install
set -ex
%pyproject_install

%files -n python%{python3_pkgversion}-%{pypi_name}
%{python3_sitearch}/%{srcname}
%{python3_sitearch}/%{srcname}-%{version}.dist-info/
%license cargo-vendor.txt


%changelog
* Tue Nov 10 11:42:56 UTC 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.50.4-1
- Update to 2.50.4
- Require Python packaging for pyproject wheel file processing on EL9

* Fri Oct 30 20:36:33 UTC 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.50.2-1
- Update to 2.50.2

* Fri Oct 16 18:55:51 UTC 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.50.1-1
- Update to 2.50.1

* Fri Sep 18 14:13:26 UTC 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.46.5-1
- Update to 2.46.5

* Wed Jul 29 2026 Odilon Sousa <osousa@redhat.com> - 2.46.4-3
- Bump release for EL10 rebuild

* Wed May 27 2026 Odilon Sousa <osousa@redhat.com> - 2.46.4-2
- Update typing-extensions lower bound to >= 4.14.1 to match upstream 2.46.4

* Wed May 13 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.46.4-1
- Update to 2.46.4
- Regenerate vendor tarball for 2.46.4

* Wed Apr 22 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.46.3-1
- Update to 2.46.3
- Regenerate vendor tarball for 2.46.3

* Wed Apr 15 2026 Foreman Packaging Automation <packaging@theforeman.org> - 2.46.0-1
- Update to 2.46.0

* Thu Apr 02 2026 Odilon Sousa <osousa@redhat.com> - 2.41.5-1
- Release python-pydantic-core 2.41.5

* Thu Oct 02 2025 Foreman Packaging Automation <packaging@theforeman.org> - 2.33.2-1
- Update to 2.33.2
- Fix PEP 639 license field in pyproject.toml for RHEL 9 setuptools
- Fix Source1: vendor tarball uses .tar.gz format for 2.33.2

* Thu Apr 03 2025 Odilon Sousa <osousa@redhat.com> - 2.33.1-1
- Initial Release

