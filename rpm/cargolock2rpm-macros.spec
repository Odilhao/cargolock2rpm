Name:           cargolock2rpm-macros
Version:        0.1.2
Release:        1%{?dist}
Summary:        RPM macros for per-crate Cargo vendoring from a Cargo.lock

License:        GPL-3.0-or-later
URL:            https://github.com/Odilhao/cargolock2rpm
Source0:        %{url}/archive/v%{version}/cargolock2rpm-%{version}.tar.gz
BuildArch:      noarch

%description
%cargolock2rpm_prep assembles a Cargo vendor/ directory from per-crate
SourceN .crate tarballs (git-annexed in the packaging repo) plus the
*-cargo-checksums.txt manifest Source, verifies every tarball against the
Cargo.lock checksums, and hands off to the stock %cargo_prep -v vendor.

%prep
%autosetup -n cargolock2rpm-%{version}

%build

%install
mkdir -p %{buildroot}%{_rpmmacrodir}
install -m 0644 src/cargolock2rpm/data/cargolock2rpm.macros \
    %{buildroot}%{_rpmmacrodir}/macros.cargolock2rpm

%files
%{_rpmmacrodir}/macros.cargolock2rpm

%changelog
* Thu Dec 17 2026 Odilon Sousa <osousa@redhat.com> - 0.1.0-1
- Initial packaging of cargolock2rpm macros
