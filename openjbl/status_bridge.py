"""Zero-contention status bridge (JSON snapshots + candidate paths) for external widgets."""

from __future__ import annotations

import json
import os
from pathlib import Path
import tempfile
import time

from . import APP_ID, FLATPAK_APP_ID, __version__
from .audio_mixer import AudioState
from .race_protocol import DeviceState
from .single_instance import default_runtime_dir

STATUS_SCHEMA_VERSION = 1
STATUS_FILENAME = "openjbl-status.json"
DEFAULT_MAX_AGE_SEC = 35.0


def _candidate_runtime_dirs(runtime_dir: Path | str | None = None) -> list[Path]:
    """Return deduplicated runtime directories checked for status/socket IPC."""
    if runtime_dir is not None:
        return [Path(runtime_dir)]

    candidates: list[Path] = [default_runtime_dir()]
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime:
        candidates.append(Path(xdg_runtime) / "app" / FLATPAK_APP_ID)
    candidates.append(Path(tempfile.gettempdir()) / f"openjbl-{os.getuid()}")

    deduped: list[Path] = []
    seen: set[str] = set()
    for path in candidates:
        key = str(path)
        if key not in seen:
            seen.add(key)
            deduped.append(path)
    return deduped


def default_status_path(runtime_dir: Path | str | None = None) -> Path:
    """Return the primary path where OpenJBL writes its live status snapshot."""
    base = Path(runtime_dir) if runtime_dir is not None else default_runtime_dir()
    return base / STATUS_FILENAME


def candidate_status_paths(runtime_dir: Path | str | None = None) -> list[Path]:
    """Return ordered status snapshot file paths (native, Flatpak, fallback)."""
    return [d / STATUS_FILENAME for d in _candidate_runtime_dirs(runtime_dir)]


def candidate_socket_paths(
    app_id: str = APP_ID,
    runtime_dir: Path | str | None = None,
) -> list[Path]:
    """Return ordered Unix domain socket paths (native, Flatpak, fallback)."""
    return [d / f"{app_id}.sock" for d in _candidate_runtime_dirs(runtime_dir)]


def _derive_status_code(state: DeviceState, *, demo: bool = False) -> str:
    if demo:
        return "demo"
    if state.permission_denied:
        return "permission_denied"
    if state.connected and state.earbuds_connected and state.framing_mode:
        return "connected"
    if state.connected and state.framing_mode:
        return "in_case"
    if state.connected:
        return "hid_open"
    return "disconnected"


def build_status_payload(
    state: DeviceState,
    audio: AudioState | None = None,
    *,
    demo: bool = False,
    source: str = "app",
    app_running: bool = True,
    now: float | None = None,
    pid: int | None = None,
) -> dict[str, object]:
    """Serialize DeviceState and AudioState into the OpenJBL status schema."""
    return {
        "schema": STATUS_SCHEMA_VERSION,
        "version": __version__,
        "source": source,
        "app_running": bool(app_running),
        "demo": bool(demo),
        "pid": int(os.getpid() if pid is None else pid),
        "ts": float(time.time() if now is None else now),
        "status_code": _derive_status_code(state, demo=demo),
        "connected": bool(state.connected),
        "earbuds_connected": bool(state.earbuds_connected),
        "permission_denied": bool(state.permission_denied),
        "device_name": state.device_name,
        "usb_pid": f"{state.usb_pid:04x}" if state.usb_pid is not None else None,
        "hidraw_path": state.hidraw_path,
        "framing_mode": state.framing_mode,
        "chip_name": state.chip_name,
        "chip_family": state.chip_family.value if state.chip_family is not None else None,
        "firmware": state.firmware,
        "anc_mode": state.anc_mode.value if state.anc_mode is not None else "unknown",
        "raw_error": state.raw_error,
        "battery": {
            "left": state.battery.left,
            "right": state.battery.right,
            "case": state.battery.case,
            "agent_is_right": state.battery.agent_is_right,
            "updated_at": float(state.battery.updated_at or 0.0),
        },
        "audio": {
            "available": bool(audio.available) if audio else False,
            "card_name": audio.card_name if audio else None,
            "output_volume": int(audio.output_volume) if audio else 0,
            "output_muted": bool(audio.output_muted) if audio else False,
            "mic_volume": int(audio.mic_volume) if audio else 0,
            "mic_muted": bool(audio.mic_muted) if audio else False,
        },
    }


def write_status_snapshot(
    state: DeviceState,
    audio: AudioState | None = None,
    *,
    demo: bool = False,
    runtime_dir: Path | str | None = None,
) -> Path:
    """Atomically write the live status JSON snapshot with 0600 permissions."""
    target = default_status_path(runtime_dir)
    target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    payload = build_status_payload(state, audio, demo=demo, source="app", app_running=True)
    tmp_path = target.parent / f".{STATUS_FILENAME}.{os.getpid()}.tmp"
    data = json.dumps(payload, ensure_ascii=False)
    tmp_path.write_text(data, encoding="utf-8")
    os.chmod(tmp_path, 0o600)
    os.replace(tmp_path, target)
    return target


def clear_status_snapshot(runtime_dir: Path | str | None = None) -> None:
    """Remove the live status snapshot on clean application exit."""
    target = default_status_path(runtime_dir)
    try:
        if target.exists() or target.is_symlink():
            target.unlink()
    except OSError:
        pass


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


def read_fresh_status(
    max_age_sec: float = DEFAULT_MAX_AGE_SEC,
    runtime_dir: Path | str | None = None,
    paths: list[Path] | None = None,
    now: float | None = None,
) -> dict[str, object] | None:
    """Return the newest valid and live status snapshot, or None."""
    search_paths = paths if paths is not None else candidate_status_paths(runtime_dir)
    current_now = time.time() if now is None else float(now)
    newest: dict[str, object] | None = None
    newest_ts = float("-inf")

    for path in search_paths:
        try:
            raw = path.read_text(encoding="utf-8")
            parsed = json.loads(raw)
        except (OSError, ValueError):
            continue

        if not isinstance(parsed, dict):
            continue
        if parsed.get("schema") != STATUS_SCHEMA_VERSION:
            continue

        ts = parsed.get("ts")
        if not isinstance(ts, (int, float)) or isinstance(ts, bool):
            continue
        if (current_now - float(ts)) > max_age_sec:
            continue

        if parsed.get("app_running"):
            pid = parsed.get("pid")
            if isinstance(pid, bool) or not isinstance(pid, int) or not _pid_is_alive(pid):
                continue

        if float(ts) > newest_ts:
            newest = parsed
            newest_ts = float(ts)

    return newest
