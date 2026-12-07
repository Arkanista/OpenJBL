#!/usr/bin/env bash
set -euo pipefail

if [ "$#" -lt 1 ] || [ "$#" -gt 2 ]; then
    echo "Usage: $0 <distro-tag> [output-dir]" >&2
    exit 1
fi

DISTRO_TAG="$1"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${2:-$REPO_ROOT/dist/deb}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

VERSION="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from openjbl.version import __version__; print(__version__)' "$REPO_ROOT")"
PKG_VERSION="${VERSION}-1~${DISTRO_TAG}"
DEB_NAME="openjbl_${PKG_VERSION}_all.deb"

STAGE_DIR="$(mktemp -d)"
trap 'rm -rf "$STAGE_DIR"' EXIT

PKG_ROOT="$STAGE_DIR/openjbl"
mkdir -p \
    "$PKG_ROOT/DEBIAN" \
    "$PKG_ROOT/usr/lib/openjbl/openjbl/ui" \
    "$PKG_ROOT/usr/bin" \
    "$PKG_ROOT/usr/lib/udev/rules.d" \
    "$PKG_ROOT/usr/share/applications" \
    "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps" \
    "$PKG_ROOT/usr/share/doc/openjbl"

install -m 644 "$REPO_ROOT"/openjbl/*.py "$PKG_ROOT/usr/lib/openjbl/openjbl/"
install -m 644 "$REPO_ROOT"/openjbl/ui/*.py "$PKG_ROOT/usr/lib/openjbl/openjbl/ui/"

cat <<'EOF' > "$PKG_ROOT/usr/bin/openjbl"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl "$@"
EOF
chmod 755 "$PKG_ROOT/usr/bin/openjbl"

cat <<'EOF' > "$PKG_ROOT/usr/bin/openjbl-probe"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl.probe "$@"
EOF
chmod 755 "$PKG_ROOT/usr/bin/openjbl-probe"

install -m 644 "$REPO_ROOT/99-openjbl.rules" "$PKG_ROOT/usr/lib/udev/rules.d/99-openjbl.rules"
install -m 644 "$REPO_ROOT/openjbl.desktop" "$PKG_ROOT/usr/share/applications/openjbl.desktop"
install -m 644 "$REPO_ROOT/assets/openjbl.svg" "$PKG_ROOT/usr/share/icons/hicolor/scalable/apps/openjbl.svg"
install -m 644 "$REPO_ROOT/LICENSE" "$PKG_ROOT/usr/share/doc/openjbl/copyright"
install -m 644 "$REPO_ROOT/README.md" "$PKG_ROOT/usr/share/doc/openjbl/README.md"

cat <<EOF > "$PKG_ROOT/DEBIAN/control"
Package: openjbl
Version: ${PKG_VERSION}
Section: sound
Priority: optional
Architecture: all
Maintainer: Arkanista <68946052+Arkanista@users.noreply.github.com>
Homepage: https://github.com/Arkanista/OpenJBL
Depends: python3 (>= 3.10), python3-pyqt6, python3-pyqt6.qtsvg, alsa-utils
Recommends: libnotify-bin
Description: Native Linux USB-HID controller for compatible JBL headphones and earbuds
 OpenJBL monitors Left/Right earbud and Charging Case battery levels,
 switches ANC / Ambient Aware / TalkThru modes over USB-HID (Airoha RACE),
 controls the JBL USB ALSA audio mixer, and delivers DE-agnostic battery
 notifications without Bluetooth pairing.
EOF

cat <<'EOF' > "$PKG_ROOT/DEBIAN/postinst"
#!/bin/sh
set -e
if [ "$1" = "configure" ]; then
    if command -v udevadm >/dev/null 2>&1; then
        udevadm control --reload-rules >/dev/null 2>&1 || true
        udevadm trigger --subsystem-match=hidraw >/dev/null 2>&1 || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
    fi
fi
exit 0
EOF
chmod 755 "$PKG_ROOT/DEBIAN/postinst"

cat <<'EOF' > "$PKG_ROOT/DEBIAN/postrm"
#!/bin/sh
set -e
if [ "$1" = "remove" ] || [ "$1" = "purge" ]; then
    if command -v udevadm >/dev/null 2>&1; then
        udevadm control --reload-rules >/dev/null 2>&1 || true
        udevadm trigger --subsystem-match=hidraw >/dev/null 2>&1 || true
    fi
    if command -v update-desktop-database >/dev/null 2>&1; then
        update-desktop-database -q /usr/share/applications >/dev/null 2>&1 || true
    fi
    if command -v gtk-update-icon-cache >/dev/null 2>&1; then
        gtk-update-icon-cache -f /usr/share/icons/hicolor >/dev/null 2>&1 || true
    fi
fi
exit 0
EOF
chmod 755 "$PKG_ROOT/DEBIAN/postrm"

dpkg-deb --build --root-owner-group "$PKG_ROOT" "$OUT_DIR/$DEB_NAME"
echo "Built $OUT_DIR/$DEB_NAME"
