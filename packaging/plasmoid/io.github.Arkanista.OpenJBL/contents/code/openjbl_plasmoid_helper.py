#!/usr/bin/env python3
"""Zero-dependency helper bridging KDE Plasma 6 Plasmoid with OpenJBL or openjbl-probe."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path
import shutil
import socket
import subprocess
import sys
import tempfile
import time

APP_ID = "openjbl"
FLATPAK_APP_ID = "io.github.Arkanista.OpenJBL"
STATUS_FILENAME = "openjbl-status.json"
STATUS_SCHEMA_VERSION = 1
MAX_SNAPSHOT_AGE_SEC = 35.0

PROBE_ANC_MAP = {
    "off": "off",
    "anc": "anc",
    "ambient_aware": "ambient",
    "ambient": "ambient",
    "talk_thru": "talkthru",
    "talkthru": "talkthru",
}

IPC_ANC_MAP = {
    "off": "off",
    "anc": "anc",
    "ambient": "ambient_aware",
    "ambient_aware": "ambient_aware",
    "talkthru": "talk_thru",
    "talk_thru": "talk_thru",
}


def _candidate_runtime_dirs() -> list[Path]:
    dirs: list[Path] = []
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime:
        dirs.append(Path(xdg_runtime))
        dirs.append(Path(xdg_runtime) / "app" / FLATPAK_APP_ID)
    dirs.append(Path(tempfile.gettempdir()) / f"openjbl-{os.getuid()}")

    deduped: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        s = str(d)
        if s not in seen:
            seen.add(s)
            deduped.append(d)
    return deduped


def _pid_is_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    except OSError:
        return False
    return True


def _empty_status(source: str = "none") -> dict[str, object]:
    return {
        "schema": STATUS_SCHEMA_VERSION,
        "version": "",
        "source": source,
        "app_running": False,
        "demo": False,
        "pid": 0,
        "ts": time.time(),
        "status_code": "disconnected",
        "connected": False,
        "earbuds_connected": False,
        "permission_denied": False,
        "device_name": None,
        "usb_pid": None,
        "hidraw_path": None,
        "framing_mode": None,
        "chip_name": None,
        "chip_family": None,
        "firmware": None,
        "anc_mode": "unknown",
        "raw_error": None,
        "battery": {
            "left": None,
            "right": None,
            "case": None,
            "agent_is_right": None,
            "updated_at": 0.0,
        },
        "audio": {
            "available": False,
            "card_name": None,
            "output_volume": 0,
            "output_muted": False,
            "mic_volume": 0,
            "mic_muted": False,
        },
    }


def read_live_snapshot(max_age_sec: float = MAX_SNAPSHOT_AGE_SEC) -> dict[str, object] | None:
    now = time.time()
    newest: dict[str, object] | None = None
    newest_ts = float("-inf")

    for base in _candidate_runtime_dirs():
        path = base / STATUS_FILENAME
        try:
            parsed = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(parsed, dict) or parsed.get("schema") != STATUS_SCHEMA_VERSION:
            continue
        ts = parsed.get("ts")
        if not isinstance(ts, (int, float)) or isinstance(ts, bool):
            continue
        if (now - float(ts)) > max_age_sec:
            continue
        if parsed.get("app_running"):
            pid = parsed.get("pid")
            if isinstance(pid, bool) or not isinstance(pid, int) or not _pid_is_alive(pid):
                continue
        if float(ts) > newest_ts:
            newest = parsed
            newest_ts = float(ts)

    return newest


def send_ipc(command: str) -> bool:
    payload = (command.strip() + "\n").encode("utf-8")
    for base in _candidate_runtime_dirs():
        sock_path = base / f"{APP_ID}.sock"
        if not sock_path.exists():
            continue
        cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            cli.settimeout(0.5)
            cli.connect(str(sock_path))
            cli.sendall(payload)
            return True
        except OSError:
            continue
        finally:
            cli.close()
    return False


def _has_flatpak_openjbl() -> bool:
    flatpak = shutil.which("flatpak")
    if not flatpak:
        return False
    try:
        res = subprocess.run(
            [flatpak, "info", FLATPAK_APP_ID],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            timeout=2.0,
            check=False,
        )
        return res.returncode == 0
    except (OSError, subprocess.SubprocessError):
        return False


def _probe_command(*extra_args: str) -> list[str] | None:
    probe_bin = shutil.which("openjbl-probe")
    if probe_bin:
        return [probe_bin, *extra_args]
    if _has_flatpak_openjbl():
        flatpak = shutil.which("flatpak")
        if flatpak:
            return [flatpak, "run", "--command=openjbl-probe", FLATPAK_APP_ID, *extra_args]
    return None


def run_probe_json() -> dict[str, object] | None:
    cmd = _probe_command("--json")
    if not cmd:
        return None
    try:
        res = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=6.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0 or not res.stdout.strip():
        return None
    try:
        parsed = json.loads(res.stdout)
    except ValueError:
        return None
    return parsed if isinstance(parsed, dict) else None


def get_status(allow_probe: bool = True) -> dict[str, object]:
    snap = read_live_snapshot()
    if snap is not None:
        return snap
    if allow_probe:
        probed = run_probe_json()
        if probed is not None:
            return probed
    return _empty_status(source="none")


def set_anc(mode: str, allow_probe: bool = True) -> dict[str, object]:
    norm = mode.strip().lower()
    ipc_mode = IPC_ANC_MAP.get(norm)
    probe_mode = PROBE_ANC_MAP.get(norm)
    if not ipc_mode or not probe_mode:
        return {"ok": False, "error": f"Unknown ANC mode: {mode}"}

    if send_ipc(f"SET_ANC:{ipc_mode}"):
        return {"ok": True, "via": "ipc", "mode": ipc_mode}

    if allow_probe:
        cmd = _probe_command("--set-anc", probe_mode)
        if cmd:
            try:
                res = subprocess.run(
                    cmd,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=6.0,
                    check=False,
                )
                return {"ok": res.returncode == 0, "via": "probe", "mode": ipc_mode}
            except (OSError, subprocess.SubprocessError) as exc:
                return {"ok": False, "error": str(exc)}

    return {"ok": False, "error": "OpenJBL not running and direct probe unavailable"}


def open_app() -> dict[str, object]:
    if send_ipc("SHOW"):
        return {"ok": True, "via": "ipc"}

    launchers: list[list[str]] = []
    openjbl_bin = shutil.which("openjbl")
    if openjbl_bin:
        launchers.append([openjbl_bin])
    if _has_flatpak_openjbl():
        flatpak = shutil.which("flatpak")
        if flatpak:
            launchers.append([flatpak, "run", FLATPAK_APP_ID])
    gtk_launch = shutil.which("gtk-launch")
    if gtk_launch:
        launchers.append([gtk_launch, APP_ID])

    for cmd in launchers:
        try:
            subprocess.Popen(
                cmd,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            return {"ok": True, "via": cmd[0]}
        except OSError:
            continue

    return {"ok": False, "error": "OpenJBL launcher not found"}


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="OpenJBL KDE Plasma 6 plasmoid telemetry helper")
    parser.add_argument("--status", action="store_true", help="Print status JSON snapshot")
    parser.add_argument("--refresh", action="store_true", help="Trigger refresh via IPC and print status JSON")
    parser.add_argument("--set-anc", type=str, help="Switch ANC mode (anc, ambient_aware, talk_thru, off)")
    parser.add_argument("--open-app", action="store_true", help="Raise or launch the OpenJBL desktop window")
    parser.add_argument("--allow-probe", action="store_true", help="Allow direct openjbl-probe fallback")
    args = parser.parse_args(argv)

    if args.open_app:
        print(json.dumps(open_app(), ensure_ascii=False))
        return 0
    if args.set_anc:
        print(json.dumps(set_anc(args.set_anc, allow_probe=args.allow_probe), ensure_ascii=False))
        return 0
    if args.refresh:
        if send_ipc("REFRESH"):
            time.sleep(0.25)
        print(json.dumps(get_status(allow_probe=args.allow_probe), ensure_ascii=False))
        return 0

    print(json.dumps(get_status(allow_probe=args.allow_probe), ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
