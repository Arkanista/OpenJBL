# OpenJBL on Immutable Linux Distributions

On immutable (atomic / image-based) Linux distributions, the root filesystem (`/usr`) is read-only, so standard host packages and `install.sh` (which writes to `/usr/local`) are discouraged or unavailable.

Running **OpenJBL** on an immutable distro takes two simple steps:

1. **Install the app** as a **Flatpak** (`.flatpak` bundle) or **AppImage** (`.AppImage`) from [GitHub Releases](https://github.com/Arkanista/OpenJBL/releases).
2. **Add the `udev` rule persistently** so your local user can access `/dev/hidraw*` for compatible Harman/JBL USB devices (`VID 0ecb`). *(Flatpak and AppImage bundles cannot install system-wide `udev` rules automatically.)*

> **Note about ALSA volume sliders in Flatpak:** Because Flatpak sandboxes host ALSA card enumeration (`/proc/asound/cards`), battery monitoring, ANC switching, notifications, system tray, and autostart work inside Flatpak, while the optional USB ALSA mixer sliders require running natively (AppImage) or in a host-synced container (Distrobox).

> **KDE Plasma 6 Widget (on Kinoite, Bazzite, SteamOS Desktop Mode, Kalpa, NixOS):** `kpackagetool6 -t Plasma/Applet -i OpenJBL-<version>-plasma6.plasmoid` installs into `~/.local/share/plasma/plasmoids/` (user-writable on immutable distros) and automatically reads live telemetry snapshots from Flatpak or AppImage OpenJBL.

---

## Step 1: Persistent `udev` Rule (One-Time Setup)

Download `99-openjbl.rules` from [GitHub Releases](https://github.com/Arkanista/OpenJBL/releases) (or click **Help → Copy udev command** inside OpenJBL), or create it directly:

```bash
cat <<'EOF' | sudo tee /etc/udev/rules.d/99-openjbl.rules >/dev/null
# Allow active local user and input group to access compatible Harman/JBL USB HID devices (VID 0ecb)
SUBSYSTEM=="hidraw", KERNEL=="hidraw*", ATTRS{idVendor}=="0ecb", GROUP:="input", MODE:="0660", TAG+="uaccess"
EOF

sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=hidraw
```

Unplug and replug the JBL USB-C cable (or USB dongle) once if the device was already attached.

*(See distribution-specific notes below for **NixOS** and **SteamOS**.)*

---

## Distribution-Specific Instructions

### Fedora Silverblue / Kinoite / Sericea / Sway Atomic / Bazzite / Universal Blue

`/etc` is writable and survives OS image updates (`rpm-ostree` / `bootc`):

1. Install the `udev` rule into `/etc/udev/rules.d/99-openjbl.rules` (commands above).
2. Install OpenJBL via Flatpak **or** AppImage:
   - **Flatpak (Recommended):**
     ```bash
     flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
     flatpak install --user OpenJBL-<version>-x86_64.flatpak
     flatpak run io.github.Arkanista.OpenJBL
     ```
   - **AppImage (includes host ALSA volume/mic sliders):**
     ```bash
     mkdir -p ~/.local/bin
     mv OpenJBL-<version>-x86_64.AppImage ~/.local/bin/openjbl.AppImage
     chmod +x ~/.local/bin/openjbl.AppImage
     ~/.local/bin/openjbl.AppImage
     ```
     *(If using **Gear Lever** on Silverblue/Bazzite, drop the `.AppImage` file into Gear Lever to add an app menu shortcut automatically.)*

---

### SteamOS (Steam Deck — Desktop Mode)

SteamOS wipes changes under `/usr` on OS updates, but `/etc/udev/rules.d` and user Flatpaks/home directory persist:

1. Switch to **Desktop Mode** and open **Konsole**.
2. Install the persistent `udev` rule in `/etc/udev/rules.d/99-openjbl.rules` (using `sudo` with your deck password; if no password is set yet, run `passwd` first):
   ```bash
   cat <<'EOF' | sudo tee /etc/udev/rules.d/99-openjbl.rules >/dev/null
   SUBSYSTEM=="hidraw", KERNEL=="hidraw*", ATTRS{idVendor}=="0ecb", GROUP:="input", MODE:="0660", TAG+="uaccess"
   EOF
   sudo udevadm control --reload-rules && sudo udevadm trigger --subsystem-match=hidraw
   ```
3. Install the **Flatpak** (`--user`) or run the **AppImage**:
   ```bash
   flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
   flatpak install --user OpenJBL-<version>-x86_64.flatpak
   ```
   *(If your SteamOS root filesystem still requires unlocking, do **not** run `steamos-readonly disable` unless needed — `/etc/udev/rules.d/` and `--user` Flatpaks work without disabling read-only mode on current SteamOS.)*

---

### NixOS

Manage the `udev` rule declaratively in `/etc/nixos/configuration.nix` (or your flake module):

```nix
{ pkgs, ... }:
{
  # 1. Persistent HID access for compatible Harman/JBL USB devices (VID 0ecb)
  services.udev.extraRules = ''
    SUBSYSTEM=="hidraw", KERNEL=="hidraw*", ATTRS{idVendor}=="0ecb", GROUP:="input", MODE:="0660", TAG+="uaccess"
  '';

  # 2. Optional: enable Flatpak or AppImage support
  services.flatpak.enable = true;
  programs.appimage = {
    enable = true;
    binfmt = true;
  };
}
```

Apply with:

```bash
sudo nixos-rebuild switch
```

Then choose how to run OpenJBL:
- **Flatpak:**
  ```bash
  flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
  flatpak install --user OpenJBL-<version>-x86_64.flatpak
  flatpak run io.github.Arkanista.OpenJBL
  ```
- **AppImage:**
  ```bash
  chmod +x OpenJBL-<version>-x86_64.AppImage
  ./OpenJBL-<version>-x86_64.AppImage   # or: appimage-run OpenJBL-<version>-x86_64.AppImage
  ```
- **Directly from source via `nix-shell`:**
  ```bash
  nix-shell -p python3 python3Packages.pyqt6 qt6.qtsvg alsa-utils libnotify --run "python3 openjbl.py"
  ```

---

### openSUSE MicroOS / Aeon / Kalpa

`/etc` is overlaid persistently across transactional snapshots (`transactional-update` is **not** needed for `/etc/udev/rules.d/`):

1. Write `/etc/udev/rules.d/99-openjbl.rules` and reload `udev` as shown in Step 1.
2. Install the Flatpak or AppImage:
   ```bash
   flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
   flatpak install --user OpenJBL-<version>-x86_64.flatpak
   ```

---

### Vanilla OS

1. Install the `udev` rule into `/etc/udev/rules.d/99-openjbl.rules` (or run `abroot shell` if your setup manages `/etc` through ABRoot).
2. Install the Flatpak bundle or run the AppImage:
   ```bash
   flatpak remote-add --if-not-exists --user flathub https://dl.flathub.org/repo/flathub.flatpakrepo
   flatpak install --user OpenJBL-<version>-x86_64.flatpak
   ```

---

## Flatpak Sandbox Permissions Used by OpenJBL

The Flatpak manifest (`io.github.Arkanista.OpenJBL`) requests only the permissions needed for hardware control and desktop integration:

| Permission | Purpose |
| :--- | :--- |
| `--device=all` | Required by Flatpak to allow reading/writing `/dev/hidraw*` for Airoha RACE USB-HID communication (Flatpak has no finer-grained hidraw portal). |
| `--socket=wayland` / `--socket=fallback-x11` | Native Qt6 GUI on Wayland and X11. |
| `--talk-name=org.freedesktop.Notifications` | Battery threshold alerts (`100/75/50/25/20/10%`). |
| `--talk-name=org.kde.StatusNotifierWatcher` | System tray icon and quick ANC switcher. |
| `--filesystem=xdg-config/autostart:create` | Toggle *Start on login* (writes `~/.config/autostart/openjbl.desktop` launching `flatpak run io.github.Arkanista.OpenJBL --minimized`). |

---

## Optional: Running Inside Distrobox (Full Native Integration + ALSA Mixer)

If you prefer the native `.deb` or Arch package inside a mutable container (so ALSA volume controls also work cleanly) after adding the host `udev` rule above:

```bash
distrobox create -n openjbl-box -i ubuntu:24.04
distrobox enter openjbl-box
sudo apt update && sudo apt install ./openjbl_<version>-1.ubuntu24.04_all.deb
distrobox-export --app openjbl
```
