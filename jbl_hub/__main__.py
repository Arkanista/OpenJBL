"""Package entry point for `python3 -m jbl_hub` and `jbl-hub`."""

from __future__ import annotations

import argparse
import signal
import sys

from PyQt6.QtWidgets import QApplication, QSystemTrayIcon

from .ui.main_window import MainWindow


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="JBL Tour Hub — USB-HID controller for JBL Tour Pro 3")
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
    app.setApplicationName("JBL Tour Hub")
    app.setDesktopFileName("jbl-hub")
    app.setQuitOnLastWindowClosed(False)

    window = MainWindow(demo=args.demo)
    if not (args.minimized and QSystemTrayIcon.isSystemTrayAvailable()):
        window.show()

    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
