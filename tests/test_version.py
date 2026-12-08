"""Unit tests for OpenJBL Semantic Versioning and release helpers."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import unittest
import xml.etree.ElementTree as ET
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT))

import openjbl
from openjbl.version import VERSION_INFO, __version__, bump_semver, get_display_version, parse_version


class VersionTests(unittest.TestCase):
    def test_version_exports_match(self) -> None:
        self.assertEqual(openjbl.__version__, __version__)
        self.assertEqual(
            __version__,
            f"{VERSION_INFO[0]}.{VERSION_INFO[1]}.{VERSION_INFO[2]}",
        )
        self.assertTrue(get_display_version(include_git=False).startswith(f"v{__version__}"))

    def test_parse_and_bump_semver(self) -> None:
        self.assertEqual(parse_version("0.2.0"), (0, 2, 0))
        self.assertEqual(bump_semver("0.2.0", "patch"), "0.2.1")
        self.assertEqual(bump_semver("0.2.5", "minor"), "0.3.0")
        self.assertEqual(bump_semver("1.4.9", "major"), "2.0.0")
        self.assertEqual(bump_semver("0.2.0", "1.0.0"), "1.0.0")

        for bad in ("v0.2.0", "01.2.3", "1.2", "1.2.3-beta", "not-a-version"):
            with self.assertRaises(ValueError):
                parse_version(bad)

    def test_pkgbuild_pkgver_and_url_in_sync(self) -> None:
        pkgbuild = (REPO_ROOT / "PKGBUILD").read_text(encoding="utf-8")
        match = re.search(r"^pkgver=([^\s]+)$", pkgbuild, re.MULTILINE)
        self.assertIsNotNone(match, "pkgver missing from PKGBUILD")
        assert match is not None
        self.assertEqual(match.group(1), openjbl.__version__)

        url_match = re.search(r'^url="([^"]+)"$', pkgbuild, re.MULTILINE)
        self.assertIsNotNone(url_match, "url missing from PKGBUILD")
        assert url_match is not None
        self.assertEqual(url_match.group(1), openjbl.REPO_URL)

        metainfo_path = REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.metainfo.xml"
        root = ET.parse(metainfo_path).getroot()
        rel = root.find("./releases/release")
        self.assertIsNotNone(rel, "<release> missing from Flatpak metainfo.xml")
        assert rel is not None
        self.assertEqual(rel.attrib.get("version"), openjbl.__version__)

        plasmoid_meta_path = (
            REPO_ROOT / "packaging" / "plasmoid" / "io.github.Arkanista.OpenJBL" / "metadata.json"
        )
        plasmoid_meta = json.loads(plasmoid_meta_path.read_text(encoding="utf-8"))
        self.assertEqual(plasmoid_meta.get("KPlugin", {}).get("Version"), openjbl.__version__)

    def test_agents_md_documents_version_bump(self) -> None:
        agents_path = REPO_ROOT / "AGENTS.md"
        self.assertTrue(agents_path.is_file(), "AGENTS.md must exist at repo root")
        content = agents_path.read_text(encoding="utf-8")
        self.assertIn("scripts/bump_version.py", content)

    def test_cli_version_flags(self) -> None:
        gui_res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "openjbl.py"), "--version"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(gui_res.returncode, 0, gui_res.stderr)
        self.assertIn(f"v{__version__}", gui_res.stdout.strip())

        probe_res = subprocess.run(
            [sys.executable, "-m", "openjbl.probe", "--version"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(probe_res.returncode, 0, probe_res.stderr)
        self.assertIn(f"v{__version__}", probe_res.stdout.strip())

    def test_bump_script_dry_run(self) -> None:
        expected_next = bump_semver(__version__, "patch")
        res = subprocess.run(
            [sys.executable, str(REPO_ROOT / "scripts" / "bump_version.py"), "patch", "--dry-run"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(res.returncode, 0, res.stderr)
        self.assertIn(f"{__version__} -> {expected_next}", res.stdout)


if __name__ == "__main__":
    unittest.main()
