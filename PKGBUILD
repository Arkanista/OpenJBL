# Maintainer: Arkanista <68946052+Arkanista@users.noreply.github.com>
pkgname=openjbl
pkgver=0.3.0
pkgrel=1
pkgdesc="Native Linux USB-HID battery monitor and ANC controller for compatible JBL headphones and earbuds"
arch=('any')
url="https://github.com/Arkanista/OpenJBL"
license=('MIT')
depends=('python' 'python-pyqt6' 'qt6-svg' 'alsa-utils' 'libnotify' 'hicolor-icon-theme')
install=openjbl.install

package() {
    cd "$startdir"

    install -d "$pkgdir/usr/lib/openjbl/openjbl/ui"
    install -m 644 openjbl/*.py "$pkgdir/usr/lib/openjbl/openjbl/"
    install -m 644 openjbl/ui/*.py "$pkgdir/usr/lib/openjbl/openjbl/ui/"

    install -d "$pkgdir/usr/bin"
    cat <<'EOF' > "$pkgdir/usr/bin/openjbl"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl "$@"
EOF
    chmod 755 "$pkgdir/usr/bin/openjbl"

    cat <<'EOF' > "$pkgdir/usr/bin/openjbl-probe"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl.probe "$@"
EOF
    chmod 755 "$pkgdir/usr/bin/openjbl-probe"

    install -Dm 644 99-openjbl.rules \
        "$pkgdir/usr/lib/udev/rules.d/99-openjbl.rules"
    install -Dm 644 openjbl.desktop \
        "$pkgdir/usr/share/applications/openjbl.desktop"
    install -Dm 644 assets/openjbl.svg \
        "$pkgdir/usr/share/icons/hicolor/scalable/apps/openjbl.svg"
    install -Dm 644 LICENSE \
        "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm 644 README.md \
        "$pkgdir/usr/share/doc/$pkgname/README.md"
}
