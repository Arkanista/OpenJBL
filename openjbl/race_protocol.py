"""Airoha RACE protocol codec and compatible JBL USB device state model."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
import struct
import time
from typing import Iterable

RACE_START = 0x05
TYPE_COMMAND = 0x5A
TYPE_RESPONSE = 0x5B
TYPE_COMMAND_NO_RESP = 0x5C
TYPE_INDICATION = 0x5D

VALID_RACE_TYPES = frozenset({
    TYPE_COMMAND,
    TYPE_RESPONSE,
    TYPE_COMMAND_NO_RESP,
    TYPE_INDICATION,
})

# RACE command IDs
CMD_ENABLE_PUSH = 0x0006
CMD_CASE_BATTERY = 0x000B
CMD_MMI_SET = 0x0900
CMD_MMI_GET = 0x0901
CMD_NV_READ = 0x0A00
CMD_AGENT_ROLE = 0x0CD4
CMD_EARBUD_BATTERY = 0x0CD6
CMD_ANC_SET = 0x0E06
CMD_FIRMWARE_VER = 0x1C07

# MMI module IDs
MOD_NOISE_CONTROL = 0x0005
MOD_AGENT_BATTERY = 0x0065
MOD_PARTNER_BATTERY = 0x0066
MOD_CASE_BATTERY = 0x0067

# NV keys
NV_CHIP_NAME = 0x1002
NV_MODEL_NAME = 0x1003

# ANC filter numbers
FILTER_OFF = 0
FILTER_ANC = 1
FILTER_ANC_ALT = 2
FILTER_AMBIENT_AWARE_155X = 5
FILTER_TALK_THRU_155X = 6
FILTER_AMBIENT_AWARE = 9
FILTER_TALK_THRU = 10


class RaceChipFamily(Enum):
    """Airoha SoC family controlling ANC filter IDs and command payloads."""

    AB158X = "AB158X"
    AB1568 = "AB1568"
    AB1562 = "AB1562"
    AB155X = "AB155X"

    @classmethod
    def from_name(cls, name: str | None) -> "RaceChipFamily":
        if not name:
            return cls.AB158X
        upper = name.upper()
        if "AB1562" in upper or "AB1563" in upper:
            return cls.AB1562
        if "AB1565_DUAL_CHIP" in upper or "AB1568_DUAL_CHIP" in upper:
            return cls.AB1568
        if upper.startswith("AB158") or upper.startswith("AB157") or upper.startswith("MT283"):
            return cls.AB158X
        if "AB1565" in upper or "AB1568" in upper or upper.startswith("MT"):
            return cls.AB1568
        return cls.AB155X


class AncMode(Enum):
    """Noise control modes supported by compatible JBL USB devices (Airoha RACE)."""

    UNKNOWN = "unknown"
    OFF = "off"
    ANC = "anc"
    AMBIENT_AWARE = "ambient_aware"
    TALK_THRU = "talk_thru"

    @property
    def label(self) -> str:
        return self.label_for("en")

    @property
    def subtitle(self) -> str:
        return self.subtitle_for("en")

    def label_for(self, lang: str) -> str:
        from .i18n import tr

        key = {
            AncMode.UNKNOWN: "anc_unknown",
            AncMode.OFF: "anc_off",
            AncMode.ANC: "anc_anc",
            AncMode.AMBIENT_AWARE: "anc_ambient",
            AncMode.TALK_THRU: "anc_talkthru",
        }[self]
        return tr(lang, key)

    def subtitle_for(self, lang: str) -> str:
        from .i18n import tr

        key = {
            AncMode.UNKNOWN: "anc_unknown_sub",
            AncMode.OFF: "anc_off_sub",
            AncMode.ANC: "anc_anc_sub",
            AncMode.AMBIENT_AWARE: "anc_ambient_sub",
            AncMode.TALK_THRU: "anc_talkthru_sub",
        }[self]
        return tr(lang, key)


@dataclass
class BatteryState:
    """Battery percentages (1..100) for earbuds and Smart Charging Case."""

    left: int | None = None
    right: int | None = None
    case: int | None = None
    agent_is_right: bool | None = None
    updated_at: float = 0.0


@dataclass
class DeviceState:
    """Live state of the connected compatible JBL USB device."""

    connected: bool = False
    earbuds_connected: bool = False
    permission_denied: bool = False
    hidraw_path: str | None = None
    device_name: str | None = None
    usb_pid: int | None = None
    framing_mode: str | None = None
    chip_name: str | None = None
    chip_family: RaceChipFamily = RaceChipFamily.AB158X
    firmware: str | None = None
    battery: BatteryState = field(default_factory=BatteryState)
    anc_mode: AncMode = AncMode.UNKNOWN
    anc_gain: int | None = None
    raw_error: str | None = None


@dataclass(frozen=True)
class RaceFrame:
    """Single Airoha RACE frame: 05 <type> <len_le16> <id_le16> <payload>."""

    frame_type: int
    cmd_id: int
    payload: bytes = b""

    def encode(self) -> bytes:
        length = len(self.payload) + 2
        if length > 0xFFFF:
            raise ValueError(f"RACE payload too large: {len(self.payload)} bytes")
        header = struct.pack(
            "<BBHH",
            RACE_START,
            self.frame_type & 0xFF,
            length,
            self.cmd_id & 0xFFFF,
        )
        return header + self.payload

    @property
    def is_reply(self) -> bool:
        return self.frame_type in (TYPE_RESPONSE, TYPE_INDICATION)

    def __str__(self) -> str:
        return (
            f"RaceFrame(type=0x{self.frame_type:02X}, "
            f"id=0x{self.cmd_id:04X}, payload={self.payload.hex(' ')})"
        )


class RaceStreamParser:
    """Incremental parser that extracts RaceFrame objects from raw byte chunks."""

    MAX_LENGTH = 1100
    HEADER_SIZE = 6

    def __init__(self) -> None:
        self._buf = bytearray()

    def clear(self) -> None:
        self._buf.clear()

    def feed(self, data: bytes) -> list[RaceFrame]:
        self._buf.extend(data)
        frames: list[RaceFrame] = []

        while self._buf:
            start = self._find_start()
            if start is None:
                # Preserve a single trailing 0x05 in case the frame type arrives next.
                if self._buf[-1] == RACE_START:
                    self._buf = bytearray([RACE_START])
                else:
                    self._buf.clear()
                break

            if start > 0:
                del self._buf[:start]

            if len(self._buf) < self.HEADER_SIZE:
                break

            length = self._buf[2] | (self._buf[3] << 8)
            if length < 2 or length > self.MAX_LENGTH:
                del self._buf[0]
                continue

            total_len = 4 + length
            if len(self._buf) < total_len:
                break

            frame_type = self._buf[1]
            cmd_id = self._buf[4] | (self._buf[5] << 8)
            payload = bytes(self._buf[self.HEADER_SIZE:total_len])
            frames.append(RaceFrame(frame_type=frame_type, cmd_id=cmd_id, payload=payload))
            del self._buf[:total_len]

        return frames

    def _find_start(self) -> int | None:
        for idx, b in enumerate(self._buf):
            if b != RACE_START:
                continue
            if idx + 1 >= len(self._buf):
                return idx
            if self._buf[idx + 1] in VALID_RACE_TYPES:
                return idx
        return None


def cmd_enable_push() -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_ENABLE_PUSH, b"\x01")


def cmd_get_agent_role() -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_AGENT_ROLE, b"")


def cmd_get_firmware() -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_FIRMWARE_VER, b"\x00")


def cmd_get_chip_name(length: int = 48) -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_NV_READ, struct.pack("<HH", NV_CHIP_NAME, length))


def cmd_get_battery(partner: bool = False) -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_EARBUD_BATTERY, b"\x01" if partner else b"\x00")


def cmd_get_case_battery() -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_CASE_BATTERY, b"")


def cmd_get_anc() -> RaceFrame:
    return RaceFrame(TYPE_COMMAND, CMD_MMI_GET, struct.pack("<H", MOD_NOISE_CONTROL))


def cmd_set_anc(
    mode: AncMode,
    chip_family: RaceChipFamily = RaceChipFamily.AB158X,
) -> RaceFrame:
    if chip_family == RaceChipFamily.AB155X:
        payloads = {
            AncMode.OFF: b"\x00\x0B",
            AncMode.ANC: b"\x00\x0A\x01",
            AncMode.AMBIENT_AWARE: b"\x00\x0A\x05",
            AncMode.TALK_THRU: b"\x00\x0A\x06",
        }
    elif chip_family == RaceChipFamily.AB1562:
        payloads = {
            AncMode.OFF: b"\x00\x0B\x01",
            AncMode.ANC: b"\x00\x0A\x01\x00\x01",
            AncMode.AMBIENT_AWARE: b"\x00\x0A\x09\x04\x01",
            AncMode.TALK_THRU: b"\x00\x0A\x0A\x04\x01",
        }
    else:
        payloads = {
            AncMode.OFF: b"\x00\x0B",
            AncMode.ANC: b"\x00\x0A\x01\x00",
            AncMode.AMBIENT_AWARE: b"\x00\x0A\x09\x04",
            AncMode.TALK_THRU: b"\x00\x0A\x0A\x04",
        }

    if mode not in payloads:
        raise ValueError(f"Unsupported target ANC mode: {mode}")
    return RaceFrame(TYPE_COMMAND, CMD_ANC_SET, payloads[mode])


def _valid_battery(level: int) -> int | None:
    if 1 <= level <= 100:
        return level
    return None


def _assign_role_battery(battery: BatteryState, is_partner: bool, level: int | None) -> None:
    if level is None:
        return
    # If agent side is not known yet, default agent = left, partner = right.
    agent_right = bool(battery.agent_is_right)
    is_right = (not agent_right) if is_partner else agent_right
    if is_right:
        battery.right = level
    else:
        battery.left = level
    battery.updated_at = time.time()


def _decode_anc_filter(
    filter_id: int,
    chip_family: RaceChipFamily = RaceChipFamily.AB158X,
) -> AncMode:
    if filter_id == FILTER_OFF:
        return AncMode.OFF
    if filter_id in (FILTER_ANC, FILTER_ANC_ALT):
        return AncMode.ANC
    if chip_family == RaceChipFamily.AB155X:
        if filter_id == FILTER_AMBIENT_AWARE_155X:
            return AncMode.AMBIENT_AWARE
        if filter_id == FILTER_TALK_THRU_155X:
            return AncMode.TALK_THRU
    if filter_id == FILTER_AMBIENT_AWARE:
        return AncMode.AMBIENT_AWARE
    if filter_id == FILTER_TALK_THRU:
        return AncMode.TALK_THRU
    return AncMode.UNKNOWN


def _decode_ascii_clean(raw: bytes) -> str | None:
    trimmed = raw.split(b"\x00", 1)[0]
    text = trimmed.decode("ascii", errors="ignore").strip()
    return text or None


def apply_frame(state: DeviceState, frame: RaceFrame) -> list[str]:
    """Apply a received RACE frame to DeviceState; return summary of updates."""
    changes: list[str] = []
    p = frame.payload

    if frame.cmd_id == CMD_AGENT_ROLE:
        if len(p) >= 2 and p[0] == 0:
            state.battery.agent_is_right = p[1] == 1
            changes.append(f"agent={'R' if state.battery.agent_is_right else 'L'}")

    elif frame.cmd_id == CMD_EARBUD_BATTERY:
        # [status, role, level] (typically sent as indication or response)
        if len(p) >= 3 and p[0] == 0:
            role = p[1]
            level = _valid_battery(p[2])
            _assign_role_battery(state.battery, is_partner=(role == 1), level=level)
            side = "partner" if role == 1 else "agent"
            changes.append(f"battery({side})={level if level is not None else 'N/A'}")

    elif frame.cmd_id == CMD_CASE_BATTERY:
        # [status, level]
        if len(p) >= 2 and p[0] == 0:
            level = _valid_battery(p[1])
            if level is not None:
                state.battery.case = level
                state.battery.updated_at = time.time()
            changes.append(f"case={level if level is not None else 'N/A'}")

    elif frame.cmd_id == CMD_FIRMWARE_VER:
        # [status, role, len, ascii...]
        if len(p) >= 4 and p[0] == 0:
            ver_len = p[2]
            ver_bytes = p[3:3 + ver_len] if ver_len > 0 else p[3:]
            ver = _decode_ascii_clean(ver_bytes)
            if ver:
                state.firmware = ver
                changes.append(f"firmware={ver}")

    elif frame.cmd_id == CMD_NV_READ:
        # [len_lo, len_hi, data...]
        if len(p) >= 3:
            data_len = p[0] | (p[1] << 8)
            raw_val = p[2:2 + data_len] if data_len > 0 else p[2:]
            name = _decode_ascii_clean(raw_val)
            if name and any(prefix in name.upper() for prefix in ("AB15", "MT28", "JBL")):
                state.chip_name = name
                state.chip_family = RaceChipFamily.from_name(name)
                changes.append(f"chip={name}")

    elif frame.cmd_id == CMD_MMI_GET:
        # [mod_lo, mod_hi, status, ...]
        if len(p) >= 4:
            mod_id = p[0] | (p[1] << 8)
            status = p[2]
            if mod_id == MOD_NOISE_CONTROL and status == 0:
                mode = _decode_anc_filter(p[3], state.chip_family)
                if mode != AncMode.UNKNOWN:
                    state.anc_mode = mode
                if len(p) >= 6:
                    state.anc_gain = struct.unpack_from("<h", p, 4)[0]
                changes.append(f"anc={state.anc_mode.value}")
            elif mod_id == MOD_AGENT_BATTERY and status == 0:
                level = _valid_battery(p[3])
                _assign_role_battery(state.battery, is_partner=False, level=level)
                changes.append(f"mmi_agent={level}")
            elif mod_id == MOD_PARTNER_BATTERY and status == 0:
                level = _valid_battery(p[3])
                _assign_role_battery(state.battery, is_partner=True, level=level)
                changes.append(f"mmi_partner={level}")
            elif mod_id == MOD_CASE_BATTERY and status == 0:
                level = _valid_battery(p[3])
                if level is not None:
                    state.battery.case = level
                    state.battery.updated_at = time.time()
                changes.append(f"mmi_case={level}")

    elif frame.cmd_id == CMD_ANC_SET:
        if len(p) >= 1:
            changes.append(f"anc_ack=0x{p[0]:02X}")

    elif frame.cmd_id == CMD_ENABLE_PUSH:
        if len(p) >= 1:
            changes.append(f"push_ack=0x{p[0]:02X}")

    return changes


def apply_frames(state: DeviceState, frames: Iterable[RaceFrame]) -> list[str]:
    summary: list[str] = []
    for frame in frames:
        summary.extend(apply_frame(state, frame))
    return summary
