# JBL Tour Hub

Native Linux USB-HID desktop controller for **JBL Tour Pro 3** (`0ecb:20fd`) connected via the **Smart Charging Case** USB-C audio transmitter — no Bluetooth pairing required.

## Features

- **Battery Monitoring (USB-HID)**: Independent live battery rings for **Left Earbud**, **Right Earbud**, and **Smart Charging Case** (`AB1571D_ULL2_DONGLE` → `AB1585_Earbuds` Airoha RACE relay).
- **ANC Control**: Read and switch **ANC**, **Ambient Aware**, **TalkThru**, and **Off** directly from the GUI or system tray.
- **DE-Agnostic Battery Notifications**: Independent alerts for Left and Right earbuds at **100%, 75%, 50%, 25%, 20%, and 10%** with 3% hysteresis and `critical` urgency (`notify-send` → `gdbus` `org.freedesktop.Notifications` → tray fallback), ensuring popups appear on KDE Plasma, GNOME, XFCE, Hyprland, Sway, i3, Cinnamon, MATE, and LXQt.
- **USB Audio Mixer (ALSA)**: Output volume/mute and microphone gain/mute for the case USB sound card (`J3`).
- **System Tray & Autostart**:
  - **Close to tray** toggle (minimize to tray on window close or exit completely).
  - **Start on login** toggle (standard XDG `~/.config/autostart/jbl-hub.desktop` launching `jbl-hub --minimized`).
- **Live Language Switcher**: Instant **EN / PL** switching without restarting the app.
- **Diagnostics**: Built-in collapsible HID Console and standalone `jbl-hub-probe` CLI.

---

## One-Step Installation

### Arch Linux (Pacman Package)

Build and install the native pacman package in one command:

```bash
makepkg -si
```

This installs `jbl-hub`, `jbl-hub-probe`, the system `udev` rule (`/usr/lib/udev/rules.d/99-jbl-tour-pro-3.rules`), application icon, and desktop entry, and automatically reloads `udev`.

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
  sudo apt update && sudo apt install python3 python3-pyqt6 alsa-utils libnotify-bin
  ```
- **Fedora**:
  ```bash
  sudo dnf install python3 python3-pyqt6 alsa-utils libnotify
  ```
- **openSUSE**:
  ```bash
  sudo zypper install python3-qt6 alsa-utils libnotify-tools
  ```
- **Arch Linux**:
  ```bash
  sudo pacman -S python python-pyqt6 alsa-utils libnotify
  ```

### 2. Grant USB-HID Access (`udev` Rule)

By default, Linux restricts `/dev/hidraw*` devices to `root`. Copy the included `udev` rule so your local user can read battery and ANC state:

```bash
sudo cp 99-jbl-tour-pro-3.rules /etc/udev/rules.d/99-jbl-tour-pro-3.rules
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw
```

*(If your distribution uses a different group, make sure your user is logged in locally so `TAG+="uaccess"` applies, or unplug/replug the USB-C cable once.)*

### 3. Verify Hardware Connection

```bash
python3 -m jbl_hub.probe
```

You should see your Smart Charging Case (`AB1571D_ULL2_DONGLE`), earbuds (`AB1585_Earbuds`), battery percentages, and active ANC mode.

### 4. Run Directly from Source

```bash
python3 jbl-hub.py
```

Optional: add a desktop menu entry for running from this directory:

```bash
mkdir -p ~/.local/share/applications
sed "s|Exec=jbl-hub|Exec=python3 $(pwd)/jbl-hub.py|; s|Icon=jbl-hub|Icon=$(pwd)/assets/jbl-hub.svg|" jbl-hub.desktop > ~/.local/share/applications/jbl-hub.desktop
```

---

## Usage

- Launch GUI: `jbl-hub` (or `python3 jbl-hub.py`)
- Start minimized in tray: `jbl-hub --minimized`
- Preview UI without hardware: `jbl-hub --demo`
- CLI probe / passive HID monitor / ANC switch:
  ```bash
  jbl-hub-probe
  jbl-hub-probe --listen 15
  jbl-hub-probe --set-anc anc
  ```

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```
