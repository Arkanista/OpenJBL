#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking prerequisites..."
missing=0
if ! command -v python3 >/dev/null 2>&1; then
    echo "  [missing] python3"
    missing=1
elif ! python3 -c "import PyQt6, PyQt6.QtSvg" >/dev/null 2>&1; then
    echo "  [missing] PyQt6 / PyQt6.QtSvg for python3"
    missing=1
fi
if ! command -v amixer >/dev/null 2>&1; then
    echo "  [missing] amixer (alsa-utils)"
    missing=1
fi
if ! command -v notify-send >/dev/null 2>&1 && ! command -v gdbus >/dev/null 2>&1; then
    echo "  [warn] Neither notify-send nor gdbus found (tray notifications will still work)"
fi

if [ "$missing" -ne 0 ]; then
    echo ""
    echo "Please install missing packages first:"
    echo "  Arch Linux:    sudo pacman -S python python-pyqt6 qt6-svg alsa-utils libnotify"
    echo "  Debian/Ubuntu: sudo apt install python3 python3-pyqt6 python3-pyqt6.qtsvg alsa-utils libnotify-bin"
    echo "  Fedora:        sudo dnf install python3 python3-pyqt6 qt6-qtsvg alsa-utils libnotify"
    echo "  openSUSE:      sudo zypper install python3-PyQt6 alsa-utils libnotify-tools"
    exit 1
fi

echo "==> Installing OpenJBL to /usr/local..."
sudo install -d /usr/local/lib/openjbl/openjbl/ui
sudo install -m 644 "$SCRIPT_DIR"/openjbl/*.py /usr/local/lib/openjbl/openjbl/
sudo install -m 644 "$SCRIPT_DIR"/openjbl/ui/*.py /usr/local/lib/openjbl/openjbl/ui/

sudo install -d /usr/local/bin
sudo tee /usr/local/bin/openjbl >/dev/null <<'EOF'
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/local/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl "$@"
EOF
sudo chmod 755 /usr/local/bin/openjbl

sudo tee /usr/local/bin/openjbl-probe >/dev/null <<'EOF'
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/local/lib/openjbl${PYTHONPATH:+:$PYTHONPATH}" python3 -m openjbl.probe "$@"
EOF
sudo chmod 755 /usr/local/bin/openjbl-probe

echo "==> Installing udev rule for compatible JBL USB devices (0ecb:*)..."
sudo install -Dm 644 "$SCRIPT_DIR/99-openjbl.rules" /etc/udev/rules.d/99-openjbl.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw

echo "==> Installing desktop entry and icon..."
sudo install -Dm 644 "$SCRIPT_DIR/openjbl.desktop" /usr/local/share/applications/openjbl.desktop
sudo install -Dm 644 "$SCRIPT_DIR/assets/openjbl.svg" /usr/local/share/icons/hicolor/scalable/apps/openjbl.svg

if command -v update-desktop-database >/dev/null 2>&1; then
    sudo update-desktop-database /usr/local/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    sudo gtk-update-icon-cache -f /usr/local/share/icons/hicolor >/dev/null 2>&1 || true
fi

echo ""
echo "OpenJBL installation complete!"
echo "  Run GUI:          openjbl"
echo "  List devices:     openjbl-probe --list"
echo "  Probe hardware:   openjbl-probe"
echo "  Uninstall later:  bash $SCRIPT_DIR/uninstall.sh"
