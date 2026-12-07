"""Unit tests for i18n translation parity and XDG autostart management."""

from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from openjbl.autostart import (
    autostart_file,
    is_autostart_enabled,
    set_autostart_enabled,
)
from openjbl.i18n import TRANSLATIONS, tr
from openjbl.race_protocol import AncMode


class I18nTests(unittest.TestCase):
    def test_en_and_pl_translation_parity(self) -> None:
        en_keys = set(TRANSLATIONS["en"].keys())
        pl_keys = set(TRANSLATIONS["pl"].keys())
        self.assertEqual(en_keys, pl_keys)

    def test_anc_mode_and_case_translations(self) -> None:
        self.assertEqual(AncMode.OFF.label_for("en"), "Off")
        self.assertEqual(AncMode.OFF.label_for("pl"), "Wyłączone")
        self.assertEqual(tr("en", "chk_autostart"), "Start on login")
        self.assertEqual(tr("pl", "chk_autostart"), "Uruchamiaj po zalogowaniu")
        self.assertEqual(tr("pl", "batt_case"), "Etui do ładowania")


class AutostartTests(unittest.TestCase):
    def test_enable_and_disable_autostart_in_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            d = Path(tmpdir)
            self.assertFalse(is_autostart_enabled(d))

            enabled = set_autostart_enabled(True, d)
            self.assertTrue(enabled)
            self.assertTrue(is_autostart_enabled(d))

            desktop_path = autostart_file(d)
            self.assertEqual(desktop_path.name, "openjbl.desktop")
            content = desktop_path.read_text(encoding="utf-8")
            self.assertIn("[Desktop Entry]", content)
            self.assertIn("Name=OpenJBL", content)
            self.assertIn("--minimized", content)
            self.assertIn("X-GNOME-Autostart-enabled=true", content)

            disabled = set_autostart_enabled(False, d)
            self.assertFalse(disabled)
            self.assertFalse(desktop_path.exists())
            self.assertFalse(is_autostart_enabled(d))


if __name__ == "__main__":
    unittest.main()
