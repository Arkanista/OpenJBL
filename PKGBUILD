# Maintainer: Arkanista <68946052+Arkanista@users.noreply.github.com>
pkgname=jbl-tour-hub
pkgver=0.1.0
pkgrel=1
pkgdesc="Native Linux USB-HID battery monitor and ANC controller for JBL Tour Pro 3"
arch=('any')
url="https://github.com/Arkanista/jbl-tour-hub"
license=('MIT')
depends=('python' 'python-pyqt6' 'alsa-utils' 'libnotify')
install=jbl-tour-hub.install

package() {
    cd "$startdir"

    install -d "$pkgdir/usr/lib/jbl-hub/jbl_hub/ui"
    install -m 644 jbl_hub/*.py "$pkgdir/usr/lib/jbl-hub/jbl_hub/"
    install -m 644 jbl_hub/ui/*.py "$pkgdir/usr/lib/jbl-hub/jbl_hub/ui/"

    install -d "$pkgdir/usr/bin"
    cat <<'EOF' > "$pkgdir/usr/bin/jbl-hub"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/jbl-hub${PYTHONPATH:+:$PYTHONPATH}" python3 -m jbl_hub "$@"
EOF
    chmod 755 "$pkgdir/usr/bin/jbl-hub"

    cat <<'EOF' > "$pkgdir/usr/bin/jbl-hub-probe"
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/lib/jbl-hub${PYTHONPATH:+:$PYTHONPATH}" python3 -m jbl_hub.probe "$@"
EOF
    chmod 755 "$pkgdir/usr/bin/jbl-hub-probe"

    install -Dm 644 99-jbl-tour-pro-3.rules \
        "$pkgdir/usr/lib/udev/rules.d/99-jbl-tour-pro-3.rules"
    install -Dm 644 jbl-hub.desktop \
        "$pkgdir/usr/share/applications/jbl-hub.desktop"
    install -Dm 644 assets/jbl-hub.svg \
        "$pkgdir/usr/share/icons/hicolor/scalable/apps/jbl-hub.svg"
    install -Dm 644 LICENSE \
        "$pkgdir/usr/share/licenses/$pkgname/LICENSE"
    install -Dm 644 README.md \
        "$pkgdir/usr/share/doc/$pkgname/README.md"
}
