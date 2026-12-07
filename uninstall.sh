#!/usr/bin/env bash
set -euo pipefail

echo "==> Removing JBL Tour Hub from /usr/local..."
sudo rm -f /usr/local/bin/jbl-hub /usr/local/bin/jbl-hub-probe
sudo rm -rf /usr/local/lib/jbl-hub
sudo rm -f /usr/local/share/applications/jbl-hub.desktop
sudo rm -f /usr/local/share/icons/hicolor/scalable/apps/jbl-hub.svg
sudo rm -f /etc/udev/rules.d/99-jbl-tour-pro-3.rules

rm -f "${XDG_CONFIG_HOME:-$HOME/.config}/autostart/jbl-hub.desktop"
rm -f "$HOME/.local/share/applications/jbl-hub.desktop"

sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw

echo "Uninstalled JBL Tour Hub."
