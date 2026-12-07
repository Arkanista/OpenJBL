"""Package entry point for `python3 -m openjbl` and `openjbl`."""

from __future__ import annotations

import argparse
import os
import signal
import sys
from pathlib import Path

from . import APP_ID, APP_NAME, FLATPAK_APP_ID, __version__, get_display_version


def _has_installed_desktop_file(app_id: str) -> bool:
    desktop_name = f"{app_id}.desktop"
    data_dirs: list[Path] = []
    xdg_home = os.environ.get("XDG_DATA_HOME")
    data_dirs.append(Path(xdg_home) if xdg_home else Path.home() / ".local" / "share")
    xdg_dirs = os.environ.get("XDG_DATA_DIRS", "/usr/local/share:/usr/share")
    data_dirs.extend(Path(p) for p in xdg_dirs.split(":") if p)
    return any((base / "applications" / desktop_name).is_file() for base in data_dirs)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=f"{APP_NAME} — USB-HID controller for compatible JBL devices")
    parser.add_argument(
        "-V",
        "--version",
        action="version",
        version=f"{APP_NAME} {get_display_version()}",
    )
    parser.add_argument("--demo", action="store_true", help="Run in preview mode (Demo)")
    parser.add_argument(
        "--minimized",
        "--start-minimized",
        action="store_true",
        dest="minimized",
        help="Start hidden in the system tray (when tray is available)",
    )
    args = parser.parse_args(argv)

    from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
    from .ui.main_window import MainWindow

    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    if Path("/.flatpak-info").is_file():
        app.setDesktopFileName(FLATPAK_APP_ID)
    elif _has_installed_desktop_file(APP_ID):
        app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow(demo=args.demo)
    if os.environ.get("OPENJBL_SELF_TEST") == "1":
        from .ui.help_dialog import ConnectionHelpDialog

        dlg = ConnectionHelpDialog(state=window._active_state(), lang=window._lang, parent=window)
        dlg.close()
        app.processEvents()
        window._force_quit = True
        window.close()
        return 0

    if not (args.minimized and QSystemTrayIcon.isSystemTrayAvailable()):
        window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
