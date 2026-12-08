"""Package entry point for `python3 -m openjbl` and `openjbl`."""

from __future__ import annotations

import argparse
import os
import signal
import sys
from pathlib import Path

from . import APP_ID, APP_NAME, FLATPAK_APP_ID, __version__, get_display_version
from .single_instance import SingleInstanceGuard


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

    self_test = os.environ.get("OPENJBL_SELF_TEST") == "1"
    guard: SingleInstanceGuard | None = None
    if not self_test:
        guard = SingleInstanceGuard(app_id=APP_ID)
        if not guard.acquire(activate_existing=not args.minimized):
            print(f"{APP_NAME} is already running.", file=sys.stderr)
            return 0

    try:
        from PyQt6.QtCore import QSocketNotifier
        from PyQt6.QtWidgets import QApplication, QSystemTrayIcon
        from . import race_protocol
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
        if self_test:
            from .ui.help_dialog import ConnectionHelpDialog

            dlg = ConnectionHelpDialog(state=window._active_state(), lang=window._lang, parent=window)
            dlg.close()
            app.processEvents()
            window._force_quit = True
            window.close()
            return 0

        if guard is not None and guard.server_fileno is not None:
            notifier = QSocketNotifier(guard.server_fileno, QSocketNotifier.Type.Read, window)
            anc_cmd_map = {
                "off": race_protocol.AncMode.OFF,
                "anc": race_protocol.AncMode.ANC,
                "ambient": race_protocol.AncMode.AMBIENT_AWARE,
                "ambient_aware": race_protocol.AncMode.AMBIENT_AWARE,
                "talkthru": race_protocol.AncMode.TALK_THRU,
                "talk_thru": race_protocol.AncMode.TALK_THRU,
            }

            def _on_instance_msg(_fd: int) -> None:
                for cmd in guard.poll_commands():
                    token = cmd.strip()
                    upper = token.upper()
                    if upper == "SHOW":
                        window._restore_from_tray()
                    elif upper == "REFRESH":
                        window._on_refresh_clicked()
                    elif upper.startswith("SET_ANC:"):
                        mode_key = token.split(":", 1)[1].strip().lower()
                        anc_mode = anc_cmd_map.get(mode_key)
                        if anc_mode is not None:
                            window._on_anc_selected(anc_mode)

            notifier.activated.connect(_on_instance_msg)
            window._instance_notifier = notifier  # type: ignore[attr-defined]

        if not (args.minimized and QSystemTrayIcon.isSystemTrayAvailable()):
            window.show()

        return app.exec()
    finally:
        if guard is not None:
            guard.release()


if __name__ == "__main__":
    sys.exit(main())
