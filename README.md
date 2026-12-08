# OpenJBL

Native Linux USB-HID desktop controller for **compatible JBL headphones and earbuds** (including **JBL Tour Pro 3** connected via its USB-C Smart Charging Case audio transmitter and other Harman/JBL USB devices built on Airoha RACE over USB-HID) — no Bluetooth pairing required.

<p align="center">
  <img src="assets/openjbl-screenshot.png" alt="OpenJBL desktop interface" width="560">
</p>

## Compatibility

**OpenJBL** automatically detects any Harman/JBL USB-HID interface (`VID 0x0ECB`) whose HID report descriptor exposes the **Airoha RACE** control collection (`Usage Page 0xFF13`, Report IDs `0x06`/`0x07`), dynamically reads the product name, detects the Airoha chip family (`AB158x`, `AB1568`, `AB1562`, `AB155x`), and matches the corresponding ALSA USB audio card.

- **Verified hardware**: `JBL Tour Pro 3` (`0ecb:20fd`, `AB1571D_ULL2_DONGLE` → `AB1585_Earbuds` relay)
- **Other compatible JBL USB models**: Other Harman/JBL Airoha-based USB dongles/headsets exposing `0xFF13` RACE (`openjbl-probe --list` lets you inspect any attached `0ecb:*` devices)

## Features

- **Battery Monitoring (USB-HID)**: Independent live battery rings for **Left Earbud**, **Right Earbud**, and **Charging Case** (*Etui do ładowania* in Polish).
- **ANC Control**: Read and switch **ANC**, **Ambient Aware**, **TalkThru**, and **Off** directly from the GUI or system tray.
- **DE-Agnostic Battery Notifications**: Independent alerts for Left and Right earbuds at **100%, 75%, 50%, 25%, 20%, and 10%** with 3% hysteresis and `critical` urgency (`notify-send` → `gdbus` `org.freedesktop.Notifications` → tray fallback), working on KDE Plasma, GNOME, XFCE, Hyprland, Sway, i3, Cinnamon, MATE, and LXQt.
- **USB Audio Mixer (ALSA)**: Output volume/mute and microphone gain/mute for the JBL USB sound card.
- **System Tray & Autostart**:
  - **Close to tray** toggle (minimize to tray on window close or exit completely).
  - **Start on login** toggle (standard XDG `~/.config/autostart/openjbl.desktop` launching `openjbl --minimized`).
- **Live Language Switcher**: Instant **EN / PL** switching without restarting the app.
- **KDE Plasma 6 Widget (Plasmoid)**: Standalone `.plasmoid` panel/desktop widget (`OpenJBL-*-plasma6.plasmoid`) with customizable checkboxes for panel and popup display (L/R/Case battery, connection status, active ANC mode + interactive switcher, device name, USB audio levels, chip/firmware/HID path) and EN/PL support.
- **Suspend / Resume Recovery**: Automatic host wake-from-sleep detection (`CLOCK_BOOTTIME`), stale `/dev/hidraw*` re-enumeration detection, and automatic USB-HID + ALSA reconnection after suspend without manual restart.
- **Zero-Contention Telemetry & JSON CLI**: Live runtime status snapshot (`openjbl-status.json`), local Unix-socket IPC (`SHOW`, `REFRESH`, `SET_ANC`), and machine-readable `openjbl-probe --json` output for widgets and scripts.
- **Single Instance & Connection Help**: Only one GUI window runs per session (re-launching raises the active window), with a built-in **Help** troubleshooting dialog and one-click `udev` setup.
- **Diagnostics**: Built-in collapsible HID Console and standalone `openjbl-probe` CLI.

---

## Prebuilt Packages (GitHub Releases)

Prebuilt packages for every tagged release are built automatically via GitHub Actions and attached to [**GitHub Releases**](https://github.com/Arkanista/OpenJBL/releases):

- **Arch Linux (Pacman)**: `openjbl-*.pkg.tar.zst` (`sudo pacman -U openjbl-*.pkg.tar.zst`)
- **Fedora (latest)**: `openjbl-*.noarch.rpm` (`sudo dnf install ./openjbl-*.noarch.rpm`)
- **Ubuntu 24.04 LTS, Ubuntu 26.04 LTS, Ubuntu 26.10**: `openjbl_*-1.ubuntu*_all.deb` (`sudo apt install ./openjbl_*.deb`)
- **Linux Mint 22.3**: `openjbl_*-1.mint22.3_all.deb` (`sudo apt install ./openjbl_*.deb`)
- **Debian 12 (Bookworm) & Debian 13 (Trixie)**: `openjbl_*-1.debian*_all.deb` (`sudo apt install ./openjbl_*.deb`)
- **Flatpak (x86_64)**: `OpenJBL-*-x86_64.flatpak`
  ```bash
  flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  flatpak install --user OpenJBL-*-x86_64.flatpak
  ```
- **AppImage (x86_64)**: `OpenJBL-*-x86_64.AppImage` (`chmod +x OpenJBL-*.AppImage && ./OpenJBL-*.AppImage`)
- **KDE Plasma 6 Widget (Plasmoid)**: `OpenJBL-*-plasma6.plasmoid` (`kpackagetool6 -t Plasma/Applet -i OpenJBL-*-plasma6.plasmoid`)

> **USB-HID Permissions (`udev` rule):**
> - **Arch (`.pkg.tar.zst`), Fedora (`.rpm`) & `.deb` packages**: install and reload `99-openjbl.rules` **automatically** during package installation — no manual `udev` step required.
> - **Flatpak & AppImage**: cannot write to `/etc/udev/rules.d/` because they run sandboxed or unprivileged, so install `99-openjbl.rules` once manually (using the in-app **Copy udev command** button or the commands in the guide below).

> **Using an Immutable Linux distribution** (Fedora Silverblue, Kinoite, Bazzite, SteamOS, NixOS, openSUSE Aeon/Kalpa, Vanilla OS)?
> See the dedicated [**Immutable Linux Installation Guide**](docs/IMMUTABLE_LINUX.md) for Flatpak/AppImage setup and persistent `udev` rules.

---

## One-Step Installation (From Source)

### Arch Linux (Pacman Package)

Build and install the native pacman package in one command:

```bash
makepkg -si
```

This installs `openjbl`, `openjbl-probe`, the system `udev` rule (`/usr/lib/udev/rules.d/99-openjbl.rules`), application icon, and desktop entry, and automatically reloads `udev`.

### Other Linux Distributions (Universal Installer)

First ensure dependencies are installed, then run the one-step installer:

```bash
bash install.sh
```

To uninstall later:

```bash
bash uninstall.sh
```

---

## Easy Manual ("Step-by-Step") Installation

If you prefer not to use `makepkg` or `install.sh` (for example, on Debian, Ubuntu, Fedora, or openSUSE):

### 1. Install Dependencies

- **Debian / Ubuntu / Linux Mint**:
  ```bash
  sudo apt update && sudo apt install python3 python3-pyqt6 python3-pyqt6.qtsvg alsa-utils libnotify-bin
  ```
- **Fedora**:
  ```bash
  sudo dnf install python3 python3-pyqt6 qt6-qtsvg alsa-utils libnotify
  ```
- **openSUSE**:
  ```bash
  sudo zypper install python3-PyQt6 alsa-utils libnotify-tools
  ```
- **Arch Linux**:
  ```bash
  sudo pacman -S python python-pyqt6 qt6-svg alsa-utils libnotify
  ```

### 2. Grant USB-HID Access (`udev` Rule)

*(Note: Native `.pkg.tar.zst`, `.rpm`, and `.deb` packages as well as `install.sh` perform this step automatically during installation.)*

By default, Linux restricts `/dev/hidraw*` devices to `root`. Copy the included `udev` rule so your local user can communicate with compatible JBL USB devices (`VID 0ecb`):

```bash
sudo cp 99-openjbl.rules /etc/udev/rules.d/99-openjbl.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw
```

*(If needed on your distro, unplug and replug the USB-C cable once so `TAG+="uaccess"` applies.)*

### 3. Verify Hardware Connection

```bash
python3 -m openjbl.probe --list
python3 -m openjbl.probe
```

You should see your detected JBL device, chip/firmware versions, battery percentages, and active ANC mode.

### 4. Run Directly from Source

```bash
python3 openjbl.py
```

Optional: add a desktop menu entry for running from this directory:

```bash
mkdir -p ~/.local/share/applications
sed "s|Exec=openjbl|Exec=python3 \"$(pwd)/openjbl.py\"|; s|Icon=openjbl|Icon=$(pwd)/assets/openjbl.svg|" openjbl.desktop > ~/.local/share/applications/openjbl.desktop
```

---

## Usage

- Launch GUI: `openjbl` (or `python3 openjbl.py`)
- Show version: `openjbl --version` / `openjbl-probe --version`
- Start minimized in tray: `openjbl --minimized`
- Preview UI without hardware: `openjbl --demo`
- CLI device discovery / probe / passive HID monitor / ANC switch:
  ```bash
  openjbl-probe --list
  openjbl-probe
  openjbl-probe --json
  openjbl-probe --listen 15
  openjbl-probe --set-anc anc
  ```

## KDE Plasma 6 Widget (Plasmoid)

OpenJBL provides a standalone KDE Plasma 6 widget (`OpenJBL-*-plasma6.plasmoid`) that can be installed separately on your panel or desktop:

- **Customizable Display**: Right-click the widget → **Configure OpenJBL…** to toggle individual items via checkboxes for both the **panel** (JBL icon, Left/Right/Case battery, connection status badge, active ANC mode, device name, USB audio volume) and the **popup** (battery cards, interactive ANC switcher, ALSA audio levels, chip/firmware/HID path info, last updated time), plus polling interval and widget language (`Auto / EN / PL`).
- **Zero HID Contention**: When the OpenJBL desktop app (native or Flatpak) is running, the widget reads its live telemetry snapshot and sends ANC/refresh commands over OpenJBL's local Unix socket. When the desktop window is closed and standalone probing is enabled in settings, it falls back cleanly to `openjbl-probe --json`.

Install or update from a downloaded release:

```bash
# Install
kpackagetool6 -t Plasma/Applet -i OpenJBL-*-plasma6.plasmoid

# Upgrade an existing installation
kpackagetool6 -t Plasma/Applet -u OpenJBL-*-plasma6.plasmoid

# Uninstall
kpackagetool6 -t Plasma/Applet -r io.github.Arkanista.OpenJBL
```

*(Note: After upgrading an already-placed widget with `-u`, re-add it to the panel or reload `plasmashell` so Plasma picks up the updated QML.)*

Or build the `.plasmoid` package locally from source:

```bash
bash packaging/plasmoid/build-plasmoid.sh
```

---

## Versioning

OpenJBL uses [Semantic Versioning](https://semver.org/) (`MAJOR.MINOR.PATCH`), with `openjbl/version.py` (`VERSION_INFO`) as the single source of truth:

- The GUI footer, system tray menu, HID startup log, and CLI (`openjbl --version`, `openjbl-probe --version`) display `vX.Y.Z` on exact tagged releases and `vX.Y.Z+g<sha>` when running from an untagged or modified git checkout.
- To bump the version across `openjbl/version.py`, `PKGBUILD`, `packaging/flatpak/io.github.Arkanista.OpenJBL.metainfo.xml`, and `packaging/plasmoid/io.github.Arkanista.OpenJBL/metadata.json` (and optionally commit + create an annotated `vX.Y.Z` tag):
  ```bash
  python3 scripts/bump_version.py patch --dry-run
  python3 scripts/bump_version.py minor --commit-tag
  ```
  You can also pass `major` or an explicit `X.Y.Z` version.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
