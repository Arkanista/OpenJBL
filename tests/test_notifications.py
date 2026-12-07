"""Unit tests for DE-agnostic earbud battery notifications."""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from jbl_hub.notifications import (
    BatteryAlertTracker,
    BatteryNotifier,
    send_desktop_notification,
)
from jbl_hub.race_protocol import BatteryState


class BatteryAlertTrackerTests(unittest.TestCase):
    def test_independent_left_and_right_tracking(self) -> None:
        tracker = BatteryAlertTracker()
        # Initial reading: 80% / 80% -> no alert
        self.assertEqual(tracker.update(80, 80), [])

        # Left crosses 75%, Right stays at 80%
        alerts = tracker.update(75, 80)
        self.assertEqual(len(alerts), 1)
        self.assertEqual(alerts[0].side, "left")
        self.assertEqual(alerts[0].threshold, 75)
        self.assertEqual(alerts[0].urgency, "critical")
        self.assertIn("Left earbud", alerts[0].title)

        # Both cross 50% simultaneously -> two separate alerts
        alerts = tracker.update(49, 50)
        self.assertEqual(len(alerts), 2)
        self.assertEqual({a.side for a in alerts}, {"left", "right"})
        self.assertEqual([a.threshold for a in alerts], [50, 50])

    def test_full_discharge_sequence_hits_every_threshold(self) -> None:
        tracker = BatteryAlertTracker()
        fired: list[int] = []
        for level in (100, 99, 80, 75, 60, 50, 30, 25, 22, 20, 15, 10, 8):
            alerts = tracker.update(level, None)
            fired.extend(a.threshold for a in alerts)
        self.assertEqual(fired, [100, 75, 50, 25, 20, 10])

    def test_jump_across_thresholds_picks_most_urgent(self) -> None:
        tracker = BatteryAlertTracker()
        self.assertEqual(tracker.update(80, None), [])
        # Jump from 80 -> 74 fires 75
        a1 = tracker.update(74, None)
        self.assertEqual([a.threshold for a in a1], [75])
        # Jump from 74 -> 19 skips 50 & 25 and fires 20 (without re-firing 25 later)
        a2 = tracker.update(19, None)
        self.assertEqual([a.threshold for a in a2], [20])
        self.assertEqual(tracker.update(18, None), [])

    def test_hysteresis_prevents_jitter_and_rearms_on_recharge(self) -> None:
        tracker = BatteryAlertTracker()
        tracker.update(25, None)
        self.assertEqual([a.threshold for a in tracker.update(20, None)], [20])
        # +/- 2% jitter around 20% must NOT re-fire
        self.assertEqual(tracker.update(21, None), [])
        self.assertEqual(tracker.update(22, None), [])
        self.assertEqual(tracker.update(20, None), [])
        # Recharging >= 23% (20 + 3) re-arms 20%
        self.assertEqual(tracker.update(24, None), [])
        self.assertEqual([a.threshold for a in tracker.update(20, None)], [20])

        # 100% hysteresis: 100 -> 98 -> 100 silent; 100 -> 96 -> 100 re-arms
        tracker2 = BatteryAlertTracker()
        self.assertEqual([a.threshold for a in tracker2.update(100, None)], [100])
        self.assertEqual(tracker2.update(98, None), [])
        self.assertEqual(tracker2.update(100, None), [])
        self.assertEqual(tracker2.update(96, None), [])
        self.assertEqual([a.threshold for a in tracker2.update(100, None)], [100])

    def test_initial_reading_alerts(self) -> None:
        t1 = BatteryAlertTracker()
        a1 = t1.update(18, 9)
        self.assertEqual([(a.side, a.threshold) for a in a1], [("left", 20), ("right", 10)])

        t2 = BatteryAlertTracker()
        self.assertEqual(t2.update(63, 76), [])

        t3 = BatteryAlertTracker()
        a3 = t3.update(100, 75)
        self.assertEqual([(a.side, a.threshold) for a in a3], [("left", 100), ("right", 75)])


class NotificationDispatcherTests(unittest.TestCase):
    def test_notify_send_primary_backend(self) -> None:
        with patch("jbl_hub.notifications.shutil.which", side_effect=lambda cmd: f"/usr/bin/{cmd}"), \
             patch("jbl_hub.notifications.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            backend = send_desktop_notification("Tytuł", "Treść", urgency="critical", timeout_ms=9000)
            self.assertEqual(backend, "notify-send")
            args = mock_run.call_args[0][0]
            self.assertIn("--urgency=critical", args)
            self.assertIn("--expire-time=9000", args)
            self.assertIn("Tytuł", args)
            self.assertIn("Treść", args)

    def test_gdbus_fallback_when_notify_send_missing(self) -> None:
        with patch("jbl_hub.notifications.shutil.which", side_effect=lambda cmd: "/usr/bin/gdbus" if cmd == "gdbus" else None), \
             patch("jbl_hub.notifications.subprocess.run") as mock_run:
            mock_run.return_value = MagicMock(returncode=0)
            backend = send_desktop_notification("T", "B", urgency="critical", timeout_ms=7000)
            self.assertEqual(backend, "gdbus")
            args = mock_run.call_args[0][0]
            self.assertIn("org.freedesktop.Notifications.Notify", args)

    def test_tray_fallback_when_no_cli_available(self) -> None:
        tray_cb = MagicMock()
        with patch("jbl_hub.notifications.shutil.which", return_value=None):
            backend = send_desktop_notification("T", "B", timeout_ms=5000, tray_fallback=tray_cb)
            self.assertEqual(backend, "tray")
            tray_cb.assert_called_once_with("T", "B", 5000)

    def test_polish_alert_formatting(self) -> None:
        tracker = BatteryAlertTracker(language="pl")
        alerts = tracker.update(10, 100)
        self.assertEqual(len(alerts), 2)
        self.assertIn("Lewa słuchawka", alerts[0].title)
        self.assertIn("Prawa słuchawka", alerts[1].title)

    def test_notifier_respects_enabled_flag(self) -> None:
        with patch("jbl_hub.notifications.send_desktop_notification", return_value="notify-send") as mock_send:
            notifier = BatteryNotifier(enabled=False)
            res = notifier.process_battery(BatteryState(left=10, right=100))
            self.assertEqual(res, [])
            mock_send.assert_not_called()

            notifier.enabled = True
            res2 = notifier.process_battery(BatteryState(left=9, right=100))
            # Left crossed 10 -> 9 (no new threshold), wait: tracker already marked 10 on first call.
            self.assertEqual(res2, [])
            # Crossing to 10 on reset triggers both
            notifier.reset()
            res3 = notifier.process_battery(BatteryState(left=10, right=100))
            self.assertEqual(len(res3), 2)
            self.assertEqual(mock_send.call_count, 2)


if __name__ == "__main__":
    unittest.main()
