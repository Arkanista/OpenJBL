"""USB HID (/dev/hidraw*) discovery and HIDIOCGINPUT transport for compatible JBL devices."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import errno
import fcntl
import glob
import os
import re
import shlex
import time
from typing import Callable

from . import KNOWN_USB_MODELS, UDEV_RULE_NAME, VID
from .race_protocol import (
    CMD_ANC_SET,
    CMD_CASE_BATTERY,
    CMD_EARBUD_BATTERY,
    CMD_FIRMWARE_VER,
    TYPE_INDICATION,
    TYPE_RESPONSE,
    AncMode,
    DeviceState,
    RaceFrame,
    RaceStreamParser,
    apply_frames,
    cmd_enable_push,
    cmd_get_agent_role,
    cmd_get_anc,
    cmd_get_battery,
    cmd_get_case_battery,
    cmd_get_chip_name,
    cmd_get_firmware,
    cmd_set_anc,
)

REPORT_OUT_SHORT = 0x06
REPORT_IN_SHORT = 0x07

REPORT_SIZE_SHORT = 62  # 1-byte Report ID (0x06/0x07) + 61 bytes payload

TARGET_LOCAL = 0x00   # Local USB dongle / wired headset Airoha chip
TARGET_REMOTE = 0x80  # Relayed earbuds over wireless link

_HID_ID_RE = re.compile(r"^0003:([0-9A-Fa-f]{8}):([0-9A-Fa-f]{8})$")
_VENDOR_PREFIX_RE = re.compile(
    r"^(?:Harman\s+International(?:\s+Industries)?(?:,?\s*Inc\.?)?|HARMAN)\s+",
    re.IGNORECASE,
)

_DISCONNECT_ERRNOS = frozenset({
    errno.ENODEV,
    errno.EIO,
    errno.ENXIO,
    errno.EBADF,
    errno.EPIPE,
    errno.ESHUTDOWN,
    errno.ETIMEDOUT,
    errno.EPROTO,
    errno.ECONNRESET,
    errno.ENOENT,
})


def _read_boottime() -> float:
    clock_id = getattr(time, "CLOCK_BOOTTIME", None)
    if clock_id is not None:
        return time.clock_gettime(clock_id)
    return time.time()


class SuspendDetector:
    """Detects host suspend/resume cycles by comparing CLOCK_BOOTTIME against monotonic time."""

    def __init__(
        self,
        threshold_sec: float = 2.0,
        mono_fn: Callable[[], float] | None = None,
        boot_fn: Callable[[], float] | None = None,
    ) -> None:
        self._threshold_sec = float(threshold_sec)
        self._mono_fn = mono_fn or time.monotonic
        self._boot_fn = boot_fn or _read_boottime
        self._last_mono = self._mono_fn()
        self._last_boot = self._boot_fn()

    def check_resumed(self) -> float | None:
        """Return estimated sleep duration in seconds when a suspend/resume jump occurred."""
        mono = self._mono_fn()
        boot = self._boot_fn()
        gap = (boot - self._last_boot) - (mono - self._last_mono)
        self._last_mono = mono
        self._last_boot = boot
        if gap >= self._threshold_sec:
            return gap
        return None


@dataclass(frozen=True)
class UsbHidDevice:
    """Discovered Harman/JBL USB-HID interface."""

    path: str
    vid: int
    pid: int
    name: str
    has_airoha_race: bool


def _iowr(typ: str, nr: int, size: int) -> int:
    return (3 << 30) | (size << 16) | (ord(typ) << 8) | nr


HIDIOCGINPUT_62 = _iowr("H", 0x0A, REPORT_SIZE_SHORT)


class HidError(Exception):
    """Base exception for USB HID communication errors."""


class HidPermissionError(HidError):
    """Raised when /dev/hidraw* cannot be opened due to missing udev permissions."""

    def __init__(self, path: str, device: UsbHidDevice | None = None) -> None:
        self.path = path
        self.device = device
        super().__init__(f"Permission denied for {path} (udev rule required)")


class HidNotFoundError(HidError):
    """Raised when no compatible JBL USB HID device is attached."""


class HidFraming(Enum):
    """Airoha RACE over USB HID encapsulations on Report ID 0x06 / 0x07."""

    AIROHA_REMOTE_06 = "airoha_remote_06"  # [0x06, len(race), 0x80, ...race]
    AIROHA_LOCAL_06 = "airoha_local_06"    # [0x06, len(race), 0x00, ...race]


def has_airoha_race_descriptor(desc: bytes) -> bool:
    """Return True if HID report descriptor exposes Airoha RACE (0xFF13 + 0x06/0x07)."""
    return b"\x06\x13\xff" in desc and b"\x85\x06" in desc and b"\x85\x07" in desc


def clean_device_name(raw_name: str | None, pid: int, vid: int = VID) -> str:
    cleaned = _VENDOR_PREFIX_RE.sub("", (raw_name or "").strip()).strip()
    if cleaned:
        return cleaned
    if pid in KNOWN_USB_MODELS:
        return KNOWN_USB_MODELS[pid]
    return f"JBL USB ({vid:04x}:{pid:04x})"


def discover_jbl_hid_devices(
    vid: int = VID,
    pid: int | None = None,
    sysfs_root: str = "/sys/class/hidraw",
    include_incompatible: bool = False,
) -> list[UsbHidDevice]:
    """Scan sysfs hidraw nodes for compatible Harman/JBL Airoha RACE USB devices."""
    devices: list[UsbHidDevice] = []
    for sys_path in sorted(glob.glob(os.path.join(sysfs_root, "hidraw*"))):
        uevent_path = os.path.join(sys_path, "device", "uevent")
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except OSError:
            continue

        dev_vid: int | None = None
        dev_pid: int | None = None
        raw_name = ""
        for line in content.splitlines():
            if line.startswith("HID_ID="):
                m = _HID_ID_RE.match(line.split("=", 1)[1].strip())
                if m:
                    dev_vid = int(m.group(1), 16)
                    dev_pid = int(m.group(2), 16)
            elif line.startswith("HID_NAME="):
                raw_name = line.split("=", 1)[1].strip()

        if dev_vid != vid or dev_pid is None:
            continue
        if pid is not None and dev_pid != pid:
            continue

        desc_path = os.path.join(sys_path, "device", "report_descriptor")
        has_race = dev_pid in KNOWN_USB_MODELS
        try:
            with open(desc_path, "rb") as f:
                desc = f.read()
            has_race = has_airoha_race_descriptor(desc)
        except OSError:
            pass

        if not has_race and not include_incompatible:
            continue

        node = os.path.basename(sys_path)
        devices.append(
            UsbHidDevice(
                path=f"/dev/{node}",
                vid=dev_vid,
                pid=dev_pid,
                name=clean_device_name(raw_name, dev_pid, dev_vid),
                has_airoha_race=has_race,
            )
        )

    devices.sort(key=lambda d: (not d.has_airoha_race, d.path))
    return devices


def find_jbl_device(vid: int = VID, pid: int | None = None) -> UsbHidDevice | None:
    devices = discover_jbl_hid_devices(vid=vid, pid=pid)
    return devices[0] if devices else None


def find_jbl_hidraw(vid: int = VID, pid: int | None = None) -> str | None:
    """Locate the first /dev/hidrawN node for a compatible JBL USB device."""
    dev = find_jbl_device(vid=vid, pid=pid)
    return dev.path if dev else None


_UDEV_RULE_LINE = (
    'SUBSYSTEM=="hidraw", KERNEL=="hidraw*", '
    'ATTRS{idVendor}=="0ecb", GROUP:="input", MODE:="0660", TAG+="uaccess"'
)


def build_udev_command() -> str:
    """Return the shortest host command to install and reload 99-openjbl.rules."""
    in_sandbox = os.path.exists("/.flatpak-info") or bool(os.environ.get("APPIMAGE"))
    if not in_sandbox:
        root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        repo_rule = os.path.join(root_dir, UDEV_RULE_NAME)
        host_rule = f"/usr/lib/udev/rules.d/{UDEV_RULE_NAME}"
        rule_src = repo_rule if os.path.exists(repo_rule) else host_rule
        if os.path.exists(rule_src):
            return (
                f"sudo cp {shlex.quote(rule_src)} /etc/udev/rules.d/{UDEV_RULE_NAME} && "
                "sudo udevadm control --reload-rules && "
                "sudo udevadm trigger --subsystem-match=hidraw"
            )

    return (
        f"printf '%s\\n' {shlex.quote(_UDEV_RULE_LINE)} | "
        f"sudo tee /etc/udev/rules.d/{UDEV_RULE_NAME} >/dev/null && "
        "sudo udevadm control --reload-rules && "
        "sudo udevadm trigger --subsystem-match=hidraw"
    )


def encode_hid_report(frame: RaceFrame, framing: HidFraming) -> bytes:
    """Encode a RaceFrame into a 62-byte padded USB HID output report."""
    race = frame.encode()
    if framing == HidFraming.AIROHA_REMOTE_06:
        target = TARGET_REMOTE
    elif framing == HidFraming.AIROHA_LOCAL_06:
        target = TARGET_LOCAL
    else:
        raise ValueError(f"Unsupported framing: {framing}")

    max_race = REPORT_SIZE_SHORT - 3
    if len(race) > max_race:
        raise ValueError(
            f"Encoded RACE frame ({len(race)} B) exceeds HID report 0x{REPORT_OUT_SHORT:02X} limit ({max_race} B)"
        )

    packet = bytes([REPORT_OUT_SHORT, len(race), target]) + race
    return packet.ljust(REPORT_SIZE_SHORT, b"\x00")


def decode_hid_report(raw: bytes) -> tuple[int, int, bytes]:
    """Extract (report_id, target, payload_bytes) from an incoming 0x07 HID report."""
    if not raw:
        return 0, 0, b""
    report_id = raw[0]
    if report_id != REPORT_IN_SHORT or len(raw) < 3:
        return report_id, 0, b""
    ln = raw[1]
    target = raw[2]
    if ln == 0 or ln > len(raw) - 3:
        return report_id, target, b""
    return report_id, target, raw[3:3 + ln]


def decode_hid_race_frames(raw: bytes) -> tuple[int, int, list[RaceFrame]]:
    """Convenience single-report decoder returning (report_id, target, frames)."""
    report_id, target, chunk = decode_hid_report(raw)
    if not chunk:
        return report_id, target, []
    return report_id, target, RaceStreamParser().feed(chunk)


LogCallback = Callable[[str], None]


class JblHidTransport:
    """Low-level /dev/hidraw wrapper using HIDIOCGINPUT(0x07) for compatible JBL USB devices."""

    def __init__(
        self,
        path: str | None = None,
        pid: int | None = None,
        log_cb: LogCallback | None = None,
    ) -> None:
        self._fixed_path = path
        self._target_pid = pid
        self.path: str | None = path
        self.device: UsbHidDevice | None = None
        self._fd: int | None = None
        self._fd_stat: tuple[int, int, int] | None = None
        self._log_cb = log_cb
        self.framing: HidFraming | None = None
        self._parsers: dict[int, RaceStreamParser] = {
            TARGET_LOCAL: RaceStreamParser(),
            TARGET_REMOTE: RaceStreamParser(),
        }

    @property
    def is_open(self) -> bool:
        return self._fd is not None

    def _log(self, msg: str) -> None:
        if self._log_cb is not None:
            self._log_cb(msg)

    def _parser_for(self, target: int) -> RaceStreamParser:
        parser = self._parsers.get(target)
        if parser is None:
            parser = RaceStreamParser()
            self._parsers[target] = parser
        return parser

    def is_fd_stale(self) -> bool:
        """Return True if the open fd no longer matches the current /dev/hidrawN inode/rdev."""
        if self._fd is None or not self.path:
            return False
        if self._fd_stat is None:
            return not os.path.exists(self.path)
        try:
            st = os.stat(self.path)
        except OSError:
            return True
        return (st.st_dev, st.st_ino, st.st_rdev) != self._fd_stat

    def open(self) -> str:
        if self._fd is not None and self.path and not self.is_fd_stale():
            return self.path

        if self._fd is not None:
            self.close()

        dev: UsbHidDevice | None = None
        if self._fixed_path and os.path.exists(self._fixed_path):
            for candidate in discover_jbl_hid_devices(pid=self._target_pid, include_incompatible=True):
                if candidate.path == self._fixed_path:
                    dev = candidate
                    break
            path = self._fixed_path
        else:
            dev = find_jbl_device(pid=self._target_pid)
            path = dev.path if dev else None

        if not path:
            raise HidNotFoundError("No compatible JBL USB device (VID 0ecb) found")
        self.path = path
        self.device = dev

        try:
            self._fd = os.open(path, os.O_RDWR)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                raise HidPermissionError(path, device=dev) from exc
            if exc.errno == errno.ENOENT:
                raise HidNotFoundError(f"Device {path} was disconnected") from exc
            raise HidError(f"Failed to open {path}: {exc}") from exc

        try:
            st = os.fstat(self._fd)
            self._fd_stat = (st.st_dev, st.st_ino, st.st_rdev)
        except OSError:
            self._fd_stat = None

        for p in self._parsers.values():
            p.clear()
        label = dev.name if dev else path
        self._log(f"Opened {path} ({label})")
        return path

    def close(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
            self._fd_stat = None
            self._log("Closed HID connection")

    def get_input_chunk(
        self,
        report_id: int = REPORT_IN_SHORT,
        size: int = REPORT_SIZE_SHORT,
    ) -> tuple[int, bytes]:
        """Pull one queued HID input report via HIDIOCGINPUT."""
        if self._fd is None:
            self.open()
        assert self._fd is not None

        buf = bytearray(size)
        buf[0] = report_id
        try:
            fcntl.ioctl(self._fd, HIDIOCGINPUT_62 if size == REPORT_SIZE_SHORT else _iowr("H", 0x0A, size), buf)
        except OSError as exc:
            if exc.errno in _DISCONNECT_ERRNOS:
                self.close()
                raise HidNotFoundError(f"Lost USB connection to {self.path}") from exc
            raise HidError(f"HIDIOCGINPUT ioctl failed: {exc}") from exc

        _, target, payload = decode_hid_report(bytes(buf))
        return target, payload

    def drain(self, max_chunks: int = 40) -> list[tuple[int, RaceFrame]]:
        """Drain queued HID chunks, preserving any parsed RACE frames."""
        if self._fd is None:
            return []
        collected: list[tuple[int, RaceFrame]] = []
        for _ in range(max_chunks):
            target, chunk = self.get_input_chunk()
            if not chunk:
                break
            frames = self._parser_for(target).feed(chunk)
            for f in frames:
                collected.append((target, f))
        return collected

    def send_race(self, frame: RaceFrame, framing: HidFraming) -> bytes:
        if self._fd is None:
            self.open()
        assert self._fd is not None

        report = encode_hid_report(frame, framing)
        try:
            os.write(self._fd, report)
        except OSError as exc:
            if exc.errno in _DISCONNECT_ERRNOS:
                self.close()
                raise HidNotFoundError(f"Lost USB connection to {self.path}") from exc
            raise HidError(f"HID write failed ({framing.value}): {exc}") from exc

        preview = report[:min(len(report), 24)].hex(" ")
        self._log(f"TX [{framing.value}] {frame} | {preview}")
        return report

    def read_frames(
        self,
        timeout_ms: int = 400,
        expect_cmd_id: int | None = None,
        expect_indication: bool = False,
        target_filter: int | None = TARGET_REMOTE,
    ) -> list[RaceFrame]:
        """Poll HIDIOCGINPUT until timeout or expected RACE reply arrives."""
        if self._fd is None:
            return []

        deadline = time.monotonic() + (timeout_ms / 1000.0)
        collected: list[RaceFrame] = []
        satisfied = False

        while True:
            got_chunk = False
            for _ in range(12):
                target, chunk = self.get_input_chunk()
                if not chunk:
                    break
                got_chunk = True
                frames = self._parser_for(target).feed(chunk)
                for f in frames:
                    self._log(f"RX [tgt=0x{target:02X}] {f}")
                    if target_filter is None or target == target_filter or f.cmd_id == CMD_CASE_BATTERY:
                        collected.append(f)
                        if expect_cmd_id is not None and f.cmd_id == expect_cmd_id:
                            if expect_indication:
                                if f.frame_type == TYPE_INDICATION:
                                    satisfied = True
                                elif f.frame_type == TYPE_RESPONSE and f.payload and f.payload[0] != 0:
                                    satisfied = True
                            elif f.is_reply:
                                satisfied = True

            now = time.monotonic()
            if satisfied:
                deadline = min(deadline, now + 0.04)
                satisfied = False
            if now >= deadline:
                break
            if not got_chunk:
                time.sleep(min(0.015, max(0.002, deadline - now)))

        return collected

    def exchange(
        self,
        frame: RaceFrame,
        framing: HidFraming = HidFraming.AIROHA_REMOTE_06,
        timeout_ms: int = 450,
    ) -> list[RaceFrame]:
        target_filter = TARGET_REMOTE if framing == HidFraming.AIROHA_REMOTE_06 else TARGET_LOCAL
        expect_indication = frame.cmd_id in (CMD_FIRMWARE_VER, CMD_EARBUD_BATTERY, CMD_CASE_BATTERY)
        self.send_race(frame, framing)
        return self.read_frames(
            timeout_ms=timeout_ms,
            expect_cmd_id=frame.cmd_id,
            expect_indication=expect_indication,
            target_filter=target_filter,
        )

    def detect_framing(self) -> HidFraming | None:
        """Probe remote earbuds/headset (0x80) first, falling back to local USB chip (0x00)."""
        if self._fd is None:
            self.open()

        self.drain()

        for cmd in (cmd_get_agent_role(), cmd_get_anc(), cmd_get_firmware()):
            frames = self.exchange(cmd, HidFraming.AIROHA_REMOTE_06, timeout_ms=350)
            if any(f.is_reply for f in frames):
                self.framing = HidFraming.AIROHA_REMOTE_06
                self._log(f"Detected HID framing: {self.framing.value}")
                return self.framing

        for cmd in (cmd_get_chip_name(32), cmd_get_firmware()):
            frames = self.exchange(cmd, HidFraming.AIROHA_LOCAL_06, timeout_ms=300)
            if any(f.is_reply for f in frames):
                self.framing = HidFraming.AIROHA_LOCAL_06
                self._log(f"Detected local HID framing: {self.framing.value}")
                return self.framing

        return None


class JblDeviceController:
    """High-level controller maintaining DeviceState over JblHidTransport."""

    def __init__(self, log_cb: LogCallback | None = None) -> None:
        self._log_cb = log_cb
        self.transport = JblHidTransport(log_cb=self._log)
        self.state = DeviceState()

    def _log(self, msg: str) -> None:
        if self._log_cb is not None:
            self._log_cb(msg)

    def _apply_drained(self, drained: list[tuple[int, RaceFrame]]) -> None:
        frames = [
            f
            for tgt, f in drained
            if tgt == TARGET_REMOTE or f.cmd_id == CMD_CASE_BATTERY
        ]
        if frames:
            updates = apply_frames(self.state, frames)
            if updates:
                self._log(f"Queued HID updates: {', '.join(updates)}")

    def _clear_earbud_metrics(self, clear_case: bool = False) -> None:
        self.state.battery.left = None
        self.state.battery.right = None
        self.state.battery.agent_is_right = None
        if clear_case:
            self.state.battery.case = None
            self.state.battery.updated_at = 0.0
        self.state.anc_mode = AncMode.UNKNOWN
        self.state.anc_gain = None

    def _mark_disconnected(
        self,
        error: str | None = None,
        *,
        close_transport: bool = True,
    ) -> None:
        if close_transport:
            self.transport.close()
        self.state.connected = False
        self.state.earbuds_connected = False
        self.transport.framing = None
        self.state.framing_mode = None
        self._clear_earbud_metrics(clear_case=True)
        if error is not None:
            self.state.raw_error = error

    def connect(self) -> DeviceState:
        self.state.raw_error = None
        self.state.permission_denied = False
        try:
            path = self.transport.open()
            self.state.hidraw_path = path
            self.state.connected = True
            if self.transport.device is not None:
                self.state.device_name = self.transport.device.name
                self.state.usb_pid = self.transport.device.pid

            drained = self.transport.drain()
            self._apply_drained(drained)

            framing = self.transport.detect_framing()
            if framing is None:
                self.transport.close()
                self.state.framing_mode = None
                self.state.earbuds_connected = False
                self._clear_earbud_metrics()
                self.state.raw_error = (
                    "Connected to USB-HID, but device did not reply to RACE probe."
                )
                return self.state

            self.state.framing_mode = framing.value
            self._initial_sync()
        except HidPermissionError as exc:
            self.state.connected = False
            self.state.earbuds_connected = False
            self.state.permission_denied = True
            self.state.hidraw_path = exc.path
            self._clear_earbud_metrics(clear_case=True)
            if exc.device is not None:
                self.state.device_name = exc.device.name
                self.state.usb_pid = exc.device.pid
            self.state.raw_error = str(exc)
        except HidNotFoundError as exc:
            self.state.connected = False
            self.state.earbuds_connected = False
            dev = find_jbl_device()
            self.state.hidraw_path = dev.path if dev else None
            self.state.device_name = dev.name if dev else None
            self.state.usb_pid = dev.pid if dev else None
            self.state.framing_mode = None
            self.transport.framing = None
            self._clear_earbud_metrics(clear_case=True)
            self.state.raw_error = str(exc)
        except HidError as exc:
            self.transport.close()
            self.transport.framing = None
            self.state.framing_mode = None
            self.state.raw_error = str(exc)

        return self.state

    def close(self) -> None:
        self.transport.close()
        self.state.connected = False
        self.state.earbuds_connected = False

    def _run_commands(self, cmds: list[RaceFrame], timeout_ms: int = 420) -> int:
        framing = self.transport.framing
        if framing is None:
            return 0
        replies = 0
        for cmd in cmds:
            frames = self.transport.exchange(cmd, framing, timeout_ms=timeout_ms)
            if frames:
                replies += len(frames)
                updates = apply_frames(self.state, frames)
                if updates:
                    self._log(f"State updated: {', '.join(updates)}")
        return replies

    def _initial_sync(self) -> None:
        if self.transport.framing == HidFraming.AIROHA_LOCAL_06:
            self._run_commands([
                cmd_get_chip_name(),
                cmd_get_firmware(),
            ])
            is_dongle = bool(self.state.chip_name and "DONGLE" in self.state.chip_name.upper())
            if is_dongle:
                self.state.earbuds_connected = False
                self._clear_earbud_metrics()
                self.state.raw_error = None
                self._log("Dongle connected, earbuds docked/asleep — skipping 0x0CD6")
                return

            # Direct wired Airoha USB headset (not a dongle)
            self.state.earbuds_connected = True
            self._run_commands([
                cmd_get_battery(partner=False),
                cmd_get_anc(),
            ])
            return

        self.state.earbuds_connected = True
        self._run_commands([
            cmd_enable_push(),
            cmd_get_chip_name(),
            cmd_get_firmware(),
            cmd_get_agent_role(),
            cmd_get_battery(partner=False),
            cmd_get_battery(partner=True),
            cmd_get_case_battery(),
            cmd_get_anc(),
        ])

    def refresh(self) -> DeviceState:
        if (
            not self.transport.is_open
            or self.transport.framing is None
            or not self.state.earbuds_connected
        ):
            return self.connect()
        if self.transport.is_fd_stale():
            self.transport.close()
            return self.connect()
        try:
            self._apply_drained(self.transport.drain())
            if self.transport.framing == HidFraming.AIROHA_LOCAL_06:
                replies = self._run_commands([
                    cmd_get_battery(partner=False),
                    cmd_get_anc(),
                ])
                if replies == 0:
                    local_replies = self.transport.exchange(
                        cmd_get_chip_name(),
                        HidFraming.AIROHA_LOCAL_06,
                        timeout_ms=280,
                    )
                    if not local_replies:
                        self._mark_disconnected("HID device did not respond — reconnecting...")
                        return self.state
            else:
                replies = self._run_commands([
                    cmd_get_agent_role(),
                    cmd_get_battery(partner=False),
                    cmd_get_battery(partner=True),
                    cmd_get_case_battery(),
                    cmd_get_anc(),
                ])
                if replies == 0:
                    # Earbuds likely returned to the closed case; verify if local dongle still responds.
                    local_replies = self.transport.exchange(
                        cmd_get_chip_name(),
                        HidFraming.AIROHA_LOCAL_06,
                        timeout_ms=280,
                    )
                    if local_replies:
                        self.state.firmware = None
                        apply_frames(self.state, local_replies)
                        fw_replies = self.transport.exchange(
                            cmd_get_firmware(),
                            HidFraming.AIROHA_LOCAL_06,
                            timeout_ms=280,
                        )
                        if fw_replies:
                            apply_frames(self.state, fw_replies)
                        self.transport.framing = HidFraming.AIROHA_LOCAL_06
                        self.state.framing_mode = HidFraming.AIROHA_LOCAL_06.value
                        self.state.earbuds_connected = False
                        self._clear_earbud_metrics()
                    else:
                        self._mark_disconnected("HID device did not respond — reconnecting...")
                        return self.state
            self.state.raw_error = None
        except HidError as exc:
            self._mark_disconnected(str(exc))
        return self.state

    def poll_unsolicited(self, timeout_ms: int = 80) -> bool:
        """Read pending unsolicited push notifications without sending queries."""
        if not self.transport.is_open or not self.state.earbuds_connected:
            return False
        if self.transport.is_fd_stale():
            self._mark_disconnected("USB-HID device re-enumerated")
            return True
        changed = False
        target_filter = (
            TARGET_LOCAL if self.transport.framing == HidFraming.AIROHA_LOCAL_06 else TARGET_REMOTE
        )
        try:
            frames = self.transport.read_frames(timeout_ms=timeout_ms, target_filter=target_filter)
            if frames and apply_frames(self.state, frames):
                changed = True
        except HidNotFoundError as exc:
            self._mark_disconnected(str(exc))
            changed = True
        except HidError:
            pass
        return changed

    def set_anc(self, mode: AncMode) -> DeviceState:
        if not self.transport.is_open or self.transport.framing is None or not self.state.earbuds_connected:
            self.connect()
        if self.transport.framing is None or not self.state.earbuds_connected:
            return self.state
        try:
            cmd = cmd_set_anc(mode, self.state.chip_family)
            ack_frames = self.transport.exchange(cmd, self.transport.framing, timeout_ms=350)
            if ack_frames:
                apply_frames(self.state, ack_frames)

            ack_ok = any(
                f.cmd_id == CMD_ANC_SET and f.payload and f.payload[0] == 0
                for f in ack_frames
            )
            if ack_ok:
                self.state.anc_mode = mode

            # AB1585 DSP takes ~300-600ms to commit the new ANC filter; avoid reading stale mode.
            time.sleep(0.35)
            self._apply_drained(self.transport.drain())
            if self.state.anc_mode != mode or not ack_ok:
                frames = self.transport.exchange(cmd_get_anc(), self.transport.framing, timeout_ms=420)
                if frames:
                    apply_frames(self.state, frames)
                if ack_ok and self.state.anc_mode != mode:
                    time.sleep(0.35)
                    frames = self.transport.exchange(cmd_get_anc(), self.transport.framing, timeout_ms=420)
                    if frames:
                        apply_frames(self.state, frames)
                    if self.state.anc_mode != mode:
                        self.state.anc_mode = mode

            self.state.raw_error = None
        except HidError as exc:
            self.state.raw_error = str(exc)
        return self.state
