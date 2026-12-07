"""DE-agnostic Freedesktop battery notifications for compatible JBL earbuds."""

from __future__ import annotations

from dataclasses import dataclass, field
import os
import shutil
import subprocess
import sys
from typing import Callable

from . import APP_ID, APP_NAME, FLATPAK_APP_ID
from .i18n import DEFAULT_LANGUAGE, tr
from .race_protocol import BatteryState

BATTERY_THRESHOLDS: tuple[int, ...] = (100, 75, 50, 25, 20, 10)
DOWNWARD_THRESHOLDS: tuple[int, ...] = (75, 50, 25, 20, 10)
HYSTERESIS_PCT = 3


def _is_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def _resolve_icon_path() -> str:
    if _is_flatpak():
        return FLATPAK_APP_ID

    candidates: list[str] = []
    appdir = os.environ.get("APPDIR")
    if appdir:
        candidates.append(
            os.path.join(appdir, "usr", "share", "icons", "hicolor", "scalable", "apps", "openjbl.svg")
        )
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(os.path.join(str(meipass), "assets", "openjbl.svg"))
    candidates.extend([
        "/usr/share/icons/hicolor/scalable/apps/openjbl.svg",
        "/usr/local/share/icons/hicolor/scalable/apps/openjbl.svg",
        os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "assets",
            "openjbl.svg",
        ),
    ])
    for candidate in candidates:
        if os.path.exists(candidate):
            return candidate
    return "audio-headphones"


@dataclass(frozen=True)
class BatteryAlert:
    """Single notification payload generated for an earbud threshold crossing."""

    side: str
    side_label: str
    threshold: int
    level: int
    title: str
    body: str
    timeout_ms: int
    urgency: str = "critical"


@dataclass
class _EarbudTrack:
    last_level: int | None = None
    notified: set[int] = field(default_factory=set)


def _format_alert(
    side: str,
    threshold: int,
    level: int,
    language: str = DEFAULT_LANGUAGE,
    device_name: str = APP_NAME,
) -> BatteryAlert:
    side_label = tr(language, "side_left" if side == "left" else "side_right")
    timeout_ms = 12000 if threshold <= 20 else 7000
    key_prefix = f"notif_{threshold}"
    title = tr(language, f"{key_prefix}_title", device=device_name, side=side_label, level=level)
    body = tr(language, f"{key_prefix}_body", device=device_name, side=side_label, level=level)

    return BatteryAlert(
        side=side,
        side_label=side_label,
        threshold=threshold,
        level=level,
        title=title,
        body=body,
        timeout_ms=timeout_ms,
        urgency="critical",
    )


class BatteryAlertTracker:
    """Tracks battery thresholds independently for Left and Right earbuds."""

    def __init__(self, language: str = DEFAULT_LANGUAGE, device_name: str = APP_NAME) -> None:
        self.language = language
        self.device_name = device_name
        self._tracks: dict[str, _EarbudTrack] = {
            "left": _EarbudTrack(),
            "right": _EarbudTrack(),
        }

    def reset(self) -> None:
        for track in self._tracks.values():
            track.last_level = None
            track.notified.clear()

    def update(self, left: int | None, right: int | None) -> list[BatteryAlert]:
        alerts: list[BatteryAlert] = []
        for side, level in (("left", left), ("right", right)):
            alert = self._update_side(side, level)
            if alert is not None:
                alerts.append(alert)
        return alerts

    def _update_side(self, side: str, level: int | None) -> BatteryAlert | None:
        if level is None or not (1 <= level <= 100):
            return None

        track = self._tracks[side]

        if level <= 96:
            track.notified.discard(100)
        for t in DOWNWARD_THRESHOLDS:
            if level >= t + HYSTERESIS_PCT:
                track.notified.discard(t)

        if track.last_level is None:
            for t in DOWNWARD_THRESHOLDS:
                if t > level:
                    track.notified.add(t)

            alert: BatteryAlert | None = None
            if level == 100:
                track.notified.add(100)
                alert = _format_alert(side, 100, level, self.language, self.device_name)
            elif level <= 10:
                track.notified.add(10)
                alert = _format_alert(side, 10, level, self.language, self.device_name)
            elif level <= 20:
                track.notified.add(20)
                alert = _format_alert(side, 20, level, self.language, self.device_name)
            elif level in (75, 50, 25):
                track.notified.add(level)
                alert = _format_alert(side, level, level, self.language, self.device_name)

            track.last_level = level
            return alert

        prev = track.last_level
        track.last_level = level

        if level == 100 and 100 not in track.notified:
            track.notified.add(100)
            return _format_alert(side, 100, level, self.language, self.device_name)

        crossed = [
            t
            for t in DOWNWARD_THRESHOLDS
            if level <= t < prev and t not in track.notified
        ]
        if crossed:
            track.notified.update(crossed)
            return _format_alert(side, min(crossed), level, self.language, self.device_name)

        return None


def _urgency_to_byte(urgency: str) -> int:
    return {"low": 0, "normal": 1, "critical": 2}.get(urgency.lower(), 2)


def send_desktop_notification(
    title: str,
    body: str,
    urgency: str = "critical",
    timeout_ms: int = 7000,
    icon_path: str | None = None,
    tray_fallback: Callable[[str, str, int], None] | None = None,
) -> str:
    """Send a desktop notification across any Linux DE via Freedesktop backends."""
    icon = icon_path if icon_path is not None else _resolve_icon_path()
    desktop_entry = FLATPAK_APP_ID if _is_flatpak() else APP_ID

    notify_send_bin = shutil.which("notify-send")
    if notify_send_bin:
        try:
            proc = subprocess.run(
                [
                    notify_send_bin,
                    f"--app-name={APP_NAME}",
                    f"--icon={icon}",
                    f"--urgency={urgency}",
                    f"--expire-time={timeout_ms}",
                    "--category=device",
                    f"--hint=string:desktop-entry:{desktop_entry}",
                    "--",
                    title,
                    body,
                ],
                capture_output=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode == 0:
                return "notify-send"
        except (OSError, subprocess.SubprocessError):
            pass

    gdbus_bin = shutil.which("gdbus")
    if gdbus_bin:
        urg_byte = _urgency_to_byte(urgency)
        hints = f"{{'urgency': <byte {urg_byte}>, 'category': <'device'>, 'desktop-entry': <'{desktop_entry}'>}}"
        try:
            proc = subprocess.run(
                [
                    gdbus_bin,
                    "call",
                    "--session",
                    "--dest",
                    "org.freedesktop.Notifications",
                    "--object-path",
                    "/org/freedesktop/Notifications",
                    "--method",
                    "org.freedesktop.Notifications.Notify",
                    APP_NAME,
                    "0",
                    icon,
                    title,
                    body,
                    "[]",
                    hints,
                    str(int(timeout_ms)),
                ],
                capture_output=True,
                timeout=2.0,
                check=False,
            )
            if proc.returncode == 0:
                return "gdbus"
        except (OSError, subprocess.SubprocessError):
            pass

    if tray_fallback is not None:
        try:
            tray_fallback(title, body, timeout_ms)
            return "tray"
        except Exception:
            pass

    return "none"


class BatteryNotifier:
    """Coordinates BatteryAlertTracker and desktop notification dispatch."""

    def __init__(
        self,
        enabled: bool = True,
        language: str = DEFAULT_LANGUAGE,
        device_name: str = APP_NAME,
        log_cb: Callable[[str], None] | None = None,
        tray_fallback: Callable[[str, str, int], None] | None = None,
    ) -> None:
        self.enabled = enabled
        self._tracker = BatteryAlertTracker(language=language, device_name=device_name)
        self._log_cb = log_cb
        self._tray_fallback = tray_fallback

    @property
    def language(self) -> str:
        return self._tracker.language

    @language.setter
    def language(self, value: str) -> None:
        self._tracker.language = value

    @property
    def device_name(self) -> str:
        return self._tracker.device_name

    @device_name.setter
    def device_name(self, value: str) -> None:
        self._tracker.device_name = value or APP_NAME

    def _log(self, msg: str) -> None:
        if self._log_cb is not None:
            self._log_cb(msg)

    def reset(self) -> None:
        self._tracker.reset()

    def process_battery(
        self,
        battery: BatteryState,
        device_name: str | None = None,
    ) -> list[BatteryAlert]:
        if device_name:
            self._tracker.device_name = device_name
        alerts = self._tracker.update(battery.left, battery.right)
        if not self.enabled:
            return []
        for alert in alerts:
            backend = send_desktop_notification(
                title=alert.title,
                body=alert.body,
                urgency=alert.urgency,
                timeout_ms=alert.timeout_ms,
                tray_fallback=self._tray_fallback,
            )
            self._log(f"Notification [{backend}]: {alert.title} — {alert.body}")
        return alerts

    def send_test(self) -> str:
        title = tr(self.language, "notif_test_title")
        body = tr(self.language, "notif_test_body")
        backend = send_desktop_notification(
            title=title,
            body=body,
            urgency="critical",
            timeout_ms=6000,
            tray_fallback=self._tray_fallback,
        )
        self._log(f"Test notification [{backend}]")
        return backend
