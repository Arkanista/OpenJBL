"""Single-instance lock and local Unix socket activation for OpenJBL."""

from __future__ import annotations

import errno
import fcntl
import os
from pathlib import Path
import socket
import tempfile


def default_runtime_dir() -> Path:
    """Return a user-private runtime directory for lock/socket files."""
    xdg_runtime = os.environ.get("XDG_RUNTIME_DIR")
    if xdg_runtime:
        candidate = Path(xdg_runtime)
        if candidate.is_dir() and os.access(candidate, os.W_OK):
            return candidate
    fallback = Path(tempfile.gettempdir()) / f"openjbl-{os.getuid()}"
    fallback.mkdir(mode=0o700, parents=True, exist_ok=True)
    return fallback


def send_instance_command(
    command: str,
    *,
    runtime_dir: Path | str | None = None,
    app_id: str = "openjbl",
    sock_path: Path | str | None = None,
    timeout: float = 0.5,
) -> bool:
    """Send a single-line control command to a running OpenJBL Unix socket."""
    target = (
        Path(sock_path)
        if sock_path is not None
        else (Path(runtime_dir) if runtime_dir is not None else default_runtime_dir()) / f"{app_id}.sock"
    )
    if not target.exists():
        return False
    payload = (command.strip() + "\n").encode("utf-8")
    cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    try:
        cli.settimeout(timeout)
        cli.connect(str(target))
        cli.sendall(payload)
        return True
    except OSError:
        return False
    finally:
        cli.close()


class SingleInstanceGuard:
    """Enforces one GUI instance per user via flock + Unix domain socket activation."""

    def __init__(self, runtime_dir: Path | str | None = None, app_id: str = "openjbl") -> None:
        base = Path(runtime_dir) if runtime_dir is not None else default_runtime_dir()
        base.mkdir(mode=0o700, parents=True, exist_ok=True)
        self.runtime_dir = base
        self.lock_path = base / f"{app_id}.lock"
        self.sock_path = base / f"{app_id}.sock"
        self._lock_fd: int | None = None
        self._server_sock: socket.socket | None = None

    @property
    def server_fileno(self) -> int | None:
        if self._server_sock is None:
            return None
        return self._server_sock.fileno()

    def acquire(self, activate_existing: bool = True) -> bool:
        """Acquire primary instance lock, or notify running instance and return False."""
        fd = os.open(self.lock_path, os.O_CREAT | os.O_RDWR, 0o600)
        try:
            fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            os.close(fd)
            self._notify_running_instance(b"SHOW\n" if activate_existing else b"PING\n")
            return False
        except OSError:
            os.close(fd)
            raise

        self._lock_fd = fd
        self._bind_server_socket()
        return True

    def _bind_server_socket(self) -> None:
        if self.sock_path.exists() or self.sock_path.is_symlink():
            try:
                self.sock_path.unlink()
            except OSError:
                pass

        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            srv.bind(str(self.sock_path))
            os.chmod(self.sock_path, 0o600)
            srv.listen(5)
            srv.setblocking(False)
        except OSError:
            srv.close()
            return
        self._server_sock = srv

    def _notify_running_instance(self, payload: bytes) -> None:
        if not self.sock_path.exists():
            return
        cli = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            cli.settimeout(0.5)
            cli.connect(str(self.sock_path))
            cli.sendall(payload)
        except OSError:
            pass
        finally:
            cli.close()

    def poll_commands(self) -> list[str]:
        """Drain queued activation commands from secondary launch attempts."""
        if self._server_sock is None:
            return []
        cmds: list[str] = []
        while True:
            try:
                conn, _ = self._server_sock.accept()
            except BlockingIOError:
                break
            except OSError as exc:
                if exc.errno in (errno.EAGAIN, errno.EWOULDBLOCK):
                    break
                break
            try:
                conn.settimeout(0.1)
                raw = conn.recv(256)
                text = raw.decode("utf-8", errors="ignore").strip()
                if text:
                    cmds.extend(line.strip() for line in text.splitlines() if line.strip())
            except OSError:
                pass
            finally:
                conn.close()
        return cmds

    def release(self) -> None:
        """Close activation socket and release the single-instance file lock."""
        if self._server_sock is not None:
            try:
                self._server_sock.close()
            except OSError:
                pass
            self._server_sock = None
            try:
                if self.sock_path.exists():
                    self.sock_path.unlink()
            except OSError:
                pass

        if self._lock_fd is not None:
            try:
                fcntl.flock(self._lock_fd, fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                os.close(self._lock_fd)
            except OSError:
                pass
            self._lock_fd = None
