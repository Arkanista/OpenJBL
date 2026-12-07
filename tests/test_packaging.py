"""Tests for Flatpak/AppImage runtime detection and packaging definitions."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

from openjbl import FLATPAK_APP_ID
from openjbl.autostart import resolve_exec_command, resolve_icon_value
from openjbl.notifications import _resolve_icon_path


class PackagingTests(unittest.TestCase):
    def test_flatpak_autostart_and_icon_detection(self) -> None:
        with patch("openjbl.autostart.is_flatpak", return_value=True):
            self.assertEqual(resolve_exec_command(), f"flatpak run {FLATPAK_APP_ID} --minimized")
            self.assertEqual(resolve_icon_value(), FLATPAK_APP_ID)

        with patch("openjbl.notifications._is_flatpak", return_value=True):
            self.assertEqual(_resolve_icon_path(), FLATPAK_APP_ID)

    def test_appimage_autostart_command(self) -> None:
        with patch("openjbl.autostart.is_flatpak", return_value=False), patch.dict(
            os.environ, {"APPIMAGE": "/home/user/Applications/OpenJBL-0.4.0-x86_64.AppImage"}
        ):
            self.assertEqual(
                resolve_exec_command(),
                "/home/user/Applications/OpenJBL-0.4.0-x86_64.AppImage --minimized",
            )

    def test_packaging_files_and_syntax(self) -> None:
        required_files = (
            REPO_ROOT / "packaging" / "deb" / "build-deb.sh",
            REPO_ROOT / "packaging" / "rpm" / "build-rpm.sh",
            REPO_ROOT / "packaging" / "appimage" / "build-appimage.sh",
            REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.yml",
            REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.desktop",
            REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.metainfo.xml",
            REPO_ROOT / ".github" / "workflows" / "packages.yml",
            REPO_ROOT / "docs" / "IMMUTABLE_LINUX.md",
        )
        for path in required_files:
            self.assertTrue(path.is_file(), f"Missing packaging file: {path}")

        for script in (
            REPO_ROOT / "packaging" / "deb" / "build-deb.sh",
            REPO_ROOT / "packaging" / "rpm" / "build-rpm.sh",
            REPO_ROOT / "packaging" / "appimage" / "build-appimage.sh",
        ):
            proc = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True, check=False)
            self.assertEqual(proc.returncode, 0, proc.stderr)

        metainfo = REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.metainfo.xml"
        tree = ET.parse(metainfo)
        root = tree.getroot()
        self.assertEqual(root.findtext("id"), FLATPAK_APP_ID)

        workflow = (REPO_ROOT / ".github" / "workflows" / "packages.yml").read_text(encoding="utf-8")
        for target in (
            "archlinux:base-devel",
            "qt6-svg",
            "fedora:latest",
            "build-rpm.sh",
            "ubuntu:24.04",
            "ubuntu:26.04",
            "ubuntu:26.10",
            "linuxmintd/mint22.3-amd64",
            "debian:12",
            "debian:13",
            "libpython3.11",
            "libglib2.0-0",
            "flatpak-builder@v6",
            "build-appimage.sh",
        ):
            self.assertIn(target, workflow)

        appimage_script = (REPO_ROOT / "packaging" / "appimage" / "build-appimage.sh").read_text(encoding="utf-8")
        self.assertIn("--hidden-import pkgutil", appimage_script)
        self.assertIn("OPENJBL_SELF_TEST=1", appimage_script)

    def test_build_udev_command_sandbox_vs_repo(self) -> None:
        from openjbl.hid_transport import build_udev_command

        with patch("openjbl.hid_transport.os.path.exists", side_effect=lambda p: True), patch.dict(
            os.environ, {"APPIMAGE": "/tmp/OpenJBL.AppImage"}
        ):
            cmd_appimage = build_udev_command()
            self.assertIn("sudo tee /etc/udev/rules.d/99-openjbl.rules", cmd_appimage)
            self.assertIn("udevadm control --reload-rules", cmd_appimage)

        with patch.dict(os.environ, {}, clear=False):
            os.environ.pop("APPIMAGE", None)
            with patch(
                "openjbl.hid_transport.os.path.exists",
                side_effect=lambda p: False if p == "/.flatpak-info" else True,
            ):
                cmd_repo = build_udev_command()
                self.assertIn("sudo cp ", cmd_repo)
                self.assertIn("99-openjbl.rules", cmd_repo)


if __name__ == "__main__":
    unittest.main()
