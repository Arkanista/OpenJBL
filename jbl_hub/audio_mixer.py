"""ALSA USB Audio card mixer helper for JBL Tour Pro 3 (card J3)."""

from __future__ import annotations

from dataclasses import dataclass
import re
import subprocess


@dataclass
class AudioState:
    """Playback and microphone state of the JBL USB audio card."""

    available: bool = False
    card_name: str | None = None
    output_volume: int = 100
    output_muted: bool = False
    mic_volume: int = 100
    mic_muted: bool = False


_PCT_RE = re.compile(r"\[(\d+)%\]")
_SWITCH_RE = re.compile(r"\[(on|off)\]")
_CARD_LINE_RE = re.compile(r"^\s*(\d+)\s+\[(\S+)\s*\]:.*JBL Tour Pro 3", re.IGNORECASE)


def find_jbl_alsa_card() -> str | None:
    """Return ALSA card ID/name for JBL Tour Pro 3, or None if unplugged."""
    try:
        with open("/proc/asound/cards", "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                m = _CARD_LINE_RE.match(line)
                if m:
                    return m.group(2)
    except OSError:
        pass
    return None


def _run_amixer(card: str, args: list[str]) -> str | None:
    try:
        proc = subprocess.run(
            ["amixer", "-c", card, *args],
            capture_output=True,
            text=True,
            timeout=2.0,
            check=False,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    return proc.stdout


def _parse_scontents(output: str, card: str) -> AudioState:
    state = AudioState(available=True, card_name=card)
    section: str | None = None

    for line in output.splitlines():
        if line.startswith("Simple mixer control "):
            if "'PCM'" in line:
                section = "pcm"
            elif "'Mic'" in line:
                section = "mic"
            else:
                section = None
            continue

        if section == "pcm" and "Playback " in line:
            pct = _PCT_RE.search(line)
            sw = _SWITCH_RE.search(line)
            if pct:
                state.output_volume = max(0, min(100, int(pct.group(1))))
            if sw:
                state.output_muted = sw.group(1) == "off"
        elif section == "mic" and "Capture " in line:
            pct = _PCT_RE.search(line)
            sw = _SWITCH_RE.search(line)
            if pct:
                state.mic_volume = max(0, min(100, int(pct.group(1))))
            if sw:
                state.mic_muted = sw.group(1) == "off"

    return state


def get_audio_state() -> AudioState:
    card = find_jbl_alsa_card()
    if not card:
        return AudioState(available=False)
    out = _run_amixer(card, ["scontents"])
    if not out:
        return AudioState(available=False, card_name=card)
    return _parse_scontents(out, card)


def set_output_volume(percent: int) -> bool:
    card = find_jbl_alsa_card()
    if not card:
        return False
    val = max(0, min(100, int(percent)))
    return _run_amixer(card, ["sset", "PCM", f"{val}%"]) is not None


def set_output_mute(muted: bool) -> bool:
    card = find_jbl_alsa_card()
    if not card:
        return False
    return _run_amixer(card, ["sset", "PCM", "mute" if muted else "unmute"]) is not None


def set_mic_volume(percent: int) -> bool:
    card = find_jbl_alsa_card()
    if not card:
        return False
    val = max(0, min(100, int(percent)))
    return _run_amixer(card, ["sset", "Mic", f"{val}%"]) is not None


def set_mic_mute(muted: bool) -> bool:
    card = find_jbl_alsa_card()
    if not card:
        return False
    return _run_amixer(card, ["sset", "Mic", "nocap" if muted else "cap"]) is not None
