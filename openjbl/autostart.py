"""XDG Autostart management (works across KDE, GNOME, XFCE, Hyprland, Sway, etc.)."""

from __future__ import annotations

import os
from pathlib import Path
import shlex
import shutil

from . import FLATPAK_APP_ID

AUTOSTART_FILENAME = "openjbl.desktop"


def autostart_file(autostart_dir: Path | None = None) -> Path:
    if autostart_dir is not None:
        return Path(autostart_dir) / AUTOSTART_FILENAME
    xdg_config = os.environ.get("XDG_CONFIG_HOME")
    base = Path(xdg_config) if xdg_config else Path.home() / ".config"
    return base / "autostart" / AUTOSTART_FILENAME


def is_flatpak() -> bool:
    return Path("/.flatpak-info").is_file()


def resolve_exec_command() -> str:
    if is_flatpak():
        return f"flatpak run {FLATPAK_APP_ID} --minimized"
    appimage_path = os.environ.get("APPIMAGE")
    if appimage_path:
        return f"{shlex.quote(appimage_path)} --minimized"
    installed_bin = shutil.which("openjbl")
    if installed_bin:
        return "openjbl --minimized"
    repo_entry = Path(__file__).resolve().parent.parent / "openjbl.py"
    return f"python3 {repo_entry} --minimized"


def resolve_icon_value() -> str:
    if is_flatpak():
        return FLATPAK_APP_ID
    appdir = os.environ.get("APPDIR")
    if appdir:
        appdir_icon = Path(appdir) / "usr" / "share" / "icons" / "hicolor" / "scalable" / "apps" / "openjbl.svg"
        if appdir_icon.exists():
            return str(appdir_icon)
    for system_icon in (
        "/usr/share/icons/hicolor/scalable/apps/openjbl.svg",
        "/usr/local/share/icons/hicolor/scalable/apps/openjbl.svg",
    ):
        if os.path.exists(system_icon):
            return "openjbl"
    local_icon = Path(__file__).resolve().parent.parent / "assets" / "openjbl.svg"
    if local_icon.exists():
        return str(local_icon)
    return "audio-headphones"


def build_autostart_entry(exec_cmd: str | None = None, icon: str | None = None) -> str:
    cmd = exec_cmd or resolve_exec_command()
    ico = icon or resolve_icon_value()
    return (
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=OpenJBL\n"
        "GenericName=JBL Headphones Controller\n"
        "Comment=USB-HID battery monitor and ANC controller for compatible JBL devices\n"
        f"Exec={cmd}\n"
        f"Icon={ico}\n"
        "Terminal=false\n"
        "Categories=AudioVideo;Audio;Settings;\n"
        "X-GNOME-Autostart-enabled=true\n"
    )


def is_autostart_enabled(autostart_dir: Path | None = None) -> bool:
    path = autostart_file(autostart_dir)
    if not path.exists():
        return False
    try:
        content = path.read_text(encoding="utf-8", errors="ignore")
    except OSError:
        return False
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.lower() == "hidden=true":
            return False
        if stripped.lower() == "x-gnome-autostart-enabled=false":
            return False
    return True


def set_autostart_enabled(enabled: bool, autostart_dir: Path | None = None) -> bool:
    path = autostart_file(autostart_dir)
    if enabled:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(build_autostart_entry(), encoding="utf-8")
        return True
    if path.exists():
        path.unlink()
    return False
