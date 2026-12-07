#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "==> Checking prerequisites..."
missing=0
if ! command -v python3 >/dev/null 2>&1; then
    echo "  [missing] python3"
    missing=1
elif ! python3 -c "import PyQt6" >/dev/null 2>&1; then
    echo "  [missing] PyQt6 for python3"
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
    echo "  Arch Linux:    sudo pacman -S python python-pyqt6 alsa-utils libnotify"
    echo "  Debian/Ubuntu: sudo apt install python3 python3-pyqt6 alsa-utils libnotify-bin"
    echo "  Fedora:        sudo dnf install python3 python3-pyqt6 alsa-utils libnotify"
    echo "  openSUSE:      sudo zypper install python3-qt6 alsa-utils libnotify-tools"
    exit 1
fi

echo "==> Installing jbl-hub to /usr/local..."
sudo install -d /usr/local/lib/jbl-hub/jbl_hub/ui
sudo install -m 644 "$SCRIPT_DIR"/jbl_hub/*.py /usr/local/lib/jbl-hub/jbl_hub/
sudo install -m 644 "$SCRIPT_DIR"/jbl_hub/ui/*.py /usr/local/lib/jbl-hub/jbl_hub/ui/

sudo install -d /usr/local/bin
sudo tee /usr/local/bin/jbl-hub >/dev/null <<'EOF'
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/local/lib/jbl-hub${PYTHONPATH:+:$PYTHONPATH}" python3 -m jbl_hub "$@"
EOF
sudo chmod 755 /usr/local/bin/jbl-hub

sudo tee /usr/local/bin/jbl-hub-probe >/dev/null <<'EOF'
#!/usr/bin/env sh
exec env PYTHONPATH="/usr/local/lib/jbl-hub${PYTHONPATH:+:$PYTHONPATH}" python3 -m jbl_hub.probe "$@"
EOF
sudo chmod 755 /usr/local/bin/jbl-hub-probe

echo "==> Installing udev rule for JBL Tour Pro 3 (0ecb:20fd)..."
sudo install -Dm 644 "$SCRIPT_DIR/99-jbl-tour-pro-3.rules" /etc/udev/rules.d/99-jbl-tour-pro-3.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw

echo "==> Installing desktop entry and icon..."
sudo install -Dm 644 "$SCRIPT_DIR/jbl-hub.desktop" /usr/local/share/applications/jbl-hub.desktop
sudo install -Dm 644 "$SCRIPT_DIR/assets/jbl-hub.svg" /usr/local/share/icons/hicolor/scalable/apps/jbl-hub.svg

if command -v update-desktop-database >/dev/null 2>&1; then
    sudo update-desktop-database /usr/local/share/applications >/dev/null 2>&1 || true
fi
if command -v gtk-update-icon-cache >/dev/null 2>&1; then
    sudo gtk-update-icon-cache -f /usr/local/share/icons/hicolor >/dev/null 2>&1 || true
fi

echo ""
echo "Installation complete!"
echo "  Run GUI:          jbl-hub"
echo "  Probe hardware:   jbl-hub-probe"
echo "  Uninstall later:  bash $SCRIPT_DIR/uninstall.sh"
