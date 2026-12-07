#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${1:-$REPO_ROOT/dist/rpm}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

VERSION="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from openjbl.version import __version__; print(__version__)' "$REPO_ROOT")"

TOPDIR="$(mktemp -d)"
trap 'rm -rf "$TOPDIR"' EXIT
mkdir -p "$TOPDIR"/{BUILD,BUILDROOT,RPMS,SOURCES,SPECS,SRPMS}

cat <<EOF > "$TOPDIR/SPECS/openjbl.spec"
%global debug_package %{nil}

Name:           openjbl
Version:        ${VERSION}
Release:        1%{?dist}
Summary:        Native Linux USB-HID battery monitor and ANC controller for compatible JBL devices
License:        MIT
URL:            https://github.com/Arkanista/OpenJBL
BuildArch:      noarch

Requires:       python3 >= 3.10
Requires:       python3-pyqt6
Requires:       qt6-qtsvg
Requires:       alsa-utils
Requires:       hicolor-icon-theme
Recommends:     libnotify

%description
OpenJBL monitors Left/Right earbud and Charging Case battery levels,
switches ANC / Ambient Aware / TalkThru modes over USB-HID (Airoha RACE),
controls the JBL USB ALSA audio mixer, and delivers DE-agnostic battery
notifications without Bluetooth pairing.

%install
install -d %{buildroot}%{_prefix}/lib/openjbl/openjbl/ui
install -m 644 %{sourcedir}/openjbl/*.py %{buildroot}%{_prefix}/lib/openjbl/openjbl/
install -m 644 %{sourcedir}/openjbl/ui/*.py %{buildroot}%{_prefix}/lib/openjbl/openjbl/ui/

install -d %{buildroot}%{_bindir}
cat <<'WRAPPER' > %{buildroot}%{_bindir}/openjbl
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl\${PYTHONPATH:+:\$PYTHONPATH}" python3 -m openjbl "\$@"
WRAPPER
chmod 755 %{buildroot}%{_bindir}/openjbl

cat <<'WRAPPER' > %{buildroot}%{_bindir}/openjbl-probe
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl\${PYTHONPATH:+:\$PYTHONPATH}" python3 -m openjbl.probe "\$@"
WRAPPER
chmod 755 %{buildroot}%{_bindir}/openjbl-probe

install -Dm 644 %{sourcedir}/99-openjbl.rules %{buildroot}%{_prefix}/lib/udev/rules.d/99-openjbl.rules
install -Dm 644 %{sourcedir}/openjbl.desktop %{buildroot}%{_datadir}/applications/openjbl.desktop
install -Dm 644 %{sourcedir}/assets/openjbl.svg %{buildroot}%{_datadir}/icons/hicolor/scalable/apps/openjbl.svg
install -Dm 644 %{sourcedir}/LICENSE %{buildroot}%{_defaultlicensedir}/%{name}/LICENSE
install -Dm 644 %{sourcedir}/README.md %{buildroot}%{_docdir}/%{name}/README.md

%post
udevadm control --reload-rules >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=hidraw >/dev/null 2>&1 || :
update-desktop-database -q %{_datadir}/applications >/dev/null 2>&1 || :
gtk-update-icon-cache -f %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%postun
udevadm control --reload-rules >/dev/null 2>&1 || :
udevadm trigger --subsystem-match=hidraw >/dev/null 2>&1 || :
update-desktop-database -q %{_datadir}/applications >/dev/null 2>&1 || :
gtk-update-icon-cache -f %{_datadir}/icons/hicolor >/dev/null 2>&1 || :

%files
%license LICENSE
%doc README.md
%{_bindir}/openjbl
%{_bindir}/openjbl-probe
%{_prefix}/lib/openjbl/
%{_prefix}/lib/udev/rules.d/99-openjbl.rules
%{_datadir}/applications/openjbl.desktop
%{_datadir}/icons/hicolor/scalable/apps/openjbl.svg
EOF

rpmbuild -bb \
    --define "_topdir $TOPDIR" \
    --define "sourcedir $REPO_ROOT" \
    "$TOPDIR/SPECS/openjbl.spec"

cp "$TOPDIR"/RPMS/noarch/*.rpm "$OUT_DIR/"
ls -la "$OUT_DIR"/*.rpm
