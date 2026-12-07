"""Package entry point for `python3 -m openjbl` and `openjbl`."""

from __future__ import annotations

import argparse
import signal
import sys

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from . import APP_ID, APP_NAME, __version__, get_display_version
from .ui.main_window import MainWindow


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

    signal.signal(signal.SIGINT, signal.SIG_DFL)

    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow(demo=args.demo)
    if not (args.minimized and QSystemTrayIcon.isSystemTrayAvailable()):
        window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
