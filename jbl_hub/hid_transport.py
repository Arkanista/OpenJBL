"""USB HID (/dev/hidraw*) transport using HIDIOCGINPUT for JBL Tour Pro 3."""

from __future__ import annotations

from enum import Enum
import errno
import fcntl
import glob
import os
import time
from typing import Callable

from . import PID, VID
from .race_protocol import (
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

TARGET_LOCAL = 0x00   # AB1571D_ULL2_DONGLE inside the Smart Charging Case
TARGET_REMOTE = 0x80  # AB1585_Earbuds relayed over wireless link


def _iowr(typ: str, nr: int, size: int) -> int:
    return (3 << 30) | (size << 16) | (ord(typ) << 8) | nr


HIDIOCGINPUT_62 = _iowr("H", 0x0A, REPORT_SIZE_SHORT)


class HidError(Exception):
    """Base exception for USB HID communication errors."""


class HidPermissionError(HidError):
    """Raised when /dev/hidraw* cannot be opened due to missing udev permissions."""

    def __init__(self, path: str) -> None:
        self.path = path
        super().__init__(f"Permission denied for {path} (udev rule required)")


class HidNotFoundError(HidError):
    """Raised when the JBL Tour Pro 3 USB HID interface is not attached."""


class HidFraming(Enum):
    """Airoha RACE over USB HID encapsulations on Report ID 0x06 / 0x07."""

    AIROHA_REMOTE_06 = "airoha_remote_06"  # [0x06, len(race), 0x80, ...race]
    AIROHA_LOCAL_06 = "airoha_local_06"    # [0x06, len(race), 0x00, ...race]


def find_jbl_hidraw(vid: int = VID, pid: int = PID) -> str | None:
    """Locate the /dev/hidrawN node matching JBL Tour Pro 3 (0ecb:20fd)."""
    target_suffix = f"0003:{vid:08X}:{pid:08X}".upper()
    for sys_path in sorted(glob.glob("/sys/class/hidraw/hidraw*")):
        uevent_path = os.path.join(sys_path, "device", "uevent")
        try:
            with open(uevent_path, "r", encoding="utf-8", errors="ignore") as f:
                content = f.read()
        except OSError:
            continue
        for line in content.splitlines():
            if line.startswith("HID_ID=") and line.split("=", 1)[1].strip().upper() == target_suffix:
                node = os.path.basename(sys_path)
                return f"/dev/{node}"
    return None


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
    """Low-level /dev/hidraw wrapper using HIDIOCGINPUT(0x07) for JBL Tour Pro 3."""

    def __init__(self, path: str | None = None, log_cb: LogCallback | None = None) -> None:
        self._fixed_path = path
        self.path: str | None = path
        self._fd: int | None = None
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

    def open(self) -> str:
        if self._fd is not None and self.path and os.path.exists(self.path):
            return self.path

        if self._fd is not None:
            self.close()

        path = self._fixed_path if (self._fixed_path and os.path.exists(self._fixed_path)) else find_jbl_hidraw()
        if not path:
            raise HidNotFoundError("JBL Tour Pro 3 charging case (0ecb:20fd) not found")
        self.path = path

        try:
            self._fd = os.open(path, os.O_RDWR)
        except OSError as exc:
            if exc.errno in (errno.EACCES, errno.EPERM):
                raise HidPermissionError(path) from exc
            if exc.errno == errno.ENOENT:
                raise HidNotFoundError(f"Device {path} was disconnected") from exc
            raise HidError(f"Failed to open {path}: {exc}") from exc

        for p in self._parsers.values():
            p.clear()
        self._log(f"Opened {path}")
        return path

    def close(self) -> None:
        if self._fd is not None:
            try:
                os.close(self._fd)
            except OSError:
                pass
            self._fd = None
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
            fcntl.ioctl(self._fd, _iowr("H", 0x0A, size), buf)
        except OSError as exc:
            if exc.errno in (errno.ENODEV, errno.EIO, errno.ENXIO, errno.EBADF):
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
            if exc.errno in (errno.ENODEV, errno.EIO, errno.ENXIO):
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
            # Pull all immediately available chunks in the device FIFO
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
                # Short 40ms grace window for any trailing chunk, then return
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
        """Probe remote earbuds (0x80) first, falling back to local case dongle (0x00)."""
        if self._fd is None:
            self.open()

        self.drain()

        for cmd in (cmd_get_agent_role(), cmd_get_anc(), cmd_get_firmware()):
            frames = self.exchange(cmd, HidFraming.AIROHA_REMOTE_06, timeout_ms=350)
            if any(f.is_reply for f in frames):
                self.framing = HidFraming.AIROHA_REMOTE_06
                self._log(f"Detected HID framing: {self.framing.value}")
                return self.framing

        # Earbuds may be asleep/out of range; check if local case dongle responds on 0x00
        for cmd in (cmd_get_chip_name(32), cmd_get_firmware()):
            frames = self.exchange(cmd, HidFraming.AIROHA_LOCAL_06, timeout_ms=300)
            if any(f.is_reply for f in frames):
                self.framing = HidFraming.AIROHA_LOCAL_06
                self._log(f"Detected local case only (earbuds asleep/disconnected): {self.framing.value}")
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

    def connect(self) -> DeviceState:
        self.state.raw_error = None
        self.state.permission_denied = False
        try:
            path = self.transport.open()
            self.state.hidraw_path = path
            self.state.connected = True

            drained = self.transport.drain()
            self._apply_drained(drained)

            framing = self.transport.detect_framing()
            if framing is None:
                self.state.framing_mode = None
                self.state.raw_error = (
                    "Connected to USB-HID, but charging case did not reply to RACE probe."
                )
                return self.state

            self.state.framing_mode = framing.value
            if framing == HidFraming.AIROHA_LOCAL_06:
                self.state.raw_error = "Case connected, earbuds are asleep or out of range."
                return self.state

            self._initial_sync()
        except HidPermissionError as exc:
            self.state.connected = False
            self.state.permission_denied = True
            self.state.hidraw_path = exc.path
            self.state.raw_error = str(exc)
        except HidNotFoundError as exc:
            self.state.connected = False
            self.state.hidraw_path = find_jbl_hidraw()
            self.state.framing_mode = None
            self.transport.framing = None
            self.state.raw_error = str(exc)
        except HidError as exc:
            self.state.raw_error = str(exc)

        return self.state

    def close(self) -> None:
        self.transport.close()
        self.state.connected = False

    def _run_commands(self, cmds: list[RaceFrame], timeout_ms: int = 420) -> None:
        framing = self.transport.framing
        if framing is None:
            return
        for cmd in cmds:
            frames = self.transport.exchange(cmd, framing, timeout_ms=timeout_ms)
            if frames:
                updates = apply_frames(self.state, frames)
                if updates:
                    self._log(f"State updated: {', '.join(updates)}")

    def _initial_sync(self) -> None:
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
        if not self.transport.is_open or self.transport.framing != HidFraming.AIROHA_REMOTE_06:
            return self.connect()
        try:
            self._apply_drained(self.transport.drain())
            self._run_commands([
                cmd_get_agent_role(),
                cmd_get_battery(partner=False),
                cmd_get_battery(partner=True),
                cmd_get_case_battery(),
                cmd_get_anc(),
            ])
            self.state.raw_error = None
        except HidError as exc:
            self.state.raw_error = str(exc)
            if isinstance(exc, HidNotFoundError):
                self.state.connected = False
                self.transport.framing = None
                self.state.framing_mode = None
        return self.state

    def poll_unsolicited(self, timeout_ms: int = 80) -> bool:
        """Read pending unsolicited push notifications without sending queries."""
        if not self.transport.is_open:
            return False
        changed = False
        try:
            frames = self.transport.read_frames(timeout_ms=timeout_ms, target_filter=TARGET_REMOTE)
            if frames and apply_frames(self.state, frames):
                changed = True
        except HidNotFoundError as exc:
            self.state.connected = False
            self.state.raw_error = str(exc)
            self.transport.framing = None
            self.state.framing_mode = None
            changed = True
        except HidError:
            pass
        return changed

    def set_anc(self, mode: AncMode) -> DeviceState:
        if not self.transport.is_open or self.transport.framing != HidFraming.AIROHA_REMOTE_06:
            self.connect()
        if self.transport.framing != HidFraming.AIROHA_REMOTE_06:
            return self.state
        try:
            self.transport.exchange(cmd_set_anc(mode), self.transport.framing, timeout_ms=320)
            time.sleep(0.12)
            frames = self.transport.exchange(cmd_get_anc(), self.transport.framing, timeout_ms=420)
            if frames:
                apply_frames(self.state, frames)
            if self.state.anc_mode == AncMode.UNKNOWN:
                self.state.anc_mode = mode
            self.state.raw_error = None
        except HidError as exc:
            self.state.raw_error = str(exc)
        return self.state
