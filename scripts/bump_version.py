#!/usr/bin/env python3
"""Zero-dependency SemVer bump helper for OpenJBL."""

from __future__ import annotations

import argparse
import datetime
import re
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT))

from openjbl.version import __version__, bump_semver, parse_version

VERSION_FILE = REPO_ROOT / "openjbl" / "version.py"
PKGBUILD_FILE = REPO_ROOT / "PKGBUILD"
METAINFO_FILE = REPO_ROOT / "packaging" / "flatpak" / "io.github.Arkanista.OpenJBL.metainfo.xml"
PLASMOID_META_FILE = (
    REPO_ROOT / "packaging" / "plasmoid" / "io.github.Arkanista.OpenJBL" / "metadata.json"
)

_VERSION_INFO_RE = re.compile(
    r"^(VERSION_INFO:\s*tuple\[int,\s*int,\s*int\]\s*=\s*)\(\s*\d+\s*,\s*\d+\s*,\s*\d+\s*\)",
    re.MULTILINE,
)
_PKGVER_RE = re.compile(r"^(pkgver=).*$", re.MULTILINE)
_PKGREL_RE = re.compile(r"^(pkgrel=).*$", re.MULTILINE)
_METAINFO_REL_RE = re.compile(r'(<release\s+version=")[^"]+("\s+date=")[^"]+(")')
_PLASMOID_VER_RE = re.compile(r'("Version"\s*:\s*")[^"]+(")')


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Bump OpenJBL version in version.py, PKGBUILD, Flatpak metainfo, and Plasmoid metadata."
    )
    parser.add_argument(
        "target",
        help="Bump kind ('patch', 'minor', 'major') or explicit semantic version (X.Y.Z)",
    )
    parser.add_argument("--dry-run", action="store_true", help="Show planned changes without writing files")
    parser.add_argument(
        "--commit-tag",
        action="store_true",
        help="Stage updated files, commit, and create an annotated vX.Y.Z git tag",
    )
    args = parser.parse_args(argv)

    try:
        new_version = bump_semver(__version__, args.target)
        major, minor, patch = parse_version(new_version)
    except ValueError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    tag = f"v{new_version}"
    today = datetime.date.today().isoformat()
    if args.commit_tag:
        existing = subprocess.run(
            ["git", "rev-parse", "-q", "--verify", f"refs/tags/{tag}"],
            cwd=REPO_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        if existing.returncode == 0:
            print(f"Error: Git tag {tag} already exists.", file=sys.stderr)
            return 1

    print(f"Version bump: {__version__} -> {new_version}")
    if args.dry_run:
        print("[dry-run] Would update:")
        print(f"  - {VERSION_FILE.relative_to(REPO_ROOT)}: VERSION_INFO = ({major}, {minor}, {patch})")
        print(f"  - {PKGBUILD_FILE.relative_to(REPO_ROOT)}: pkgver={new_version}, pkgrel=1")
        print(f"  - {METAINFO_FILE.relative_to(REPO_ROOT)}: version={new_version}, date={today}")
        print(f"  - {PLASMOID_META_FILE.relative_to(REPO_ROOT)}: Version={new_version}")
        return 0

    ver_text = VERSION_FILE.read_text(encoding="utf-8")
    new_ver_text, ver_subs = _VERSION_INFO_RE.subn(rf"\g<1>({major}, {minor}, {patch})", ver_text, count=1)
    if ver_subs != 1:
        print(f"Error: Failed to locate VERSION_INFO in {VERSION_FILE}", file=sys.stderr)
        return 1

    pkg_text = PKGBUILD_FILE.read_text(encoding="utf-8")
    new_pkg_text, pkg_subs = _PKGVER_RE.subn(rf"\g<1>{new_version}", pkg_text, count=1)
    new_pkg_text, rel_subs = _PKGREL_RE.subn(r"\g<1>1", new_pkg_text, count=1)
    if pkg_subs != 1 or rel_subs != 1:
        print(f"Error: Failed to locate pkgver/pkgrel in {PKGBUILD_FILE}", file=sys.stderr)
        return 1

    meta_text = METAINFO_FILE.read_text(encoding="utf-8")
    new_meta_text, meta_subs = _METAINFO_REL_RE.subn(rf"\g<1>{new_version}\g<2>{today}\g<3>", meta_text, count=1)
    if meta_subs != 1:
        print(f"Error: Failed to locate <release ...> in {METAINFO_FILE}", file=sys.stderr)
        return 1

    plasmoid_text = PLASMOID_META_FILE.read_text(encoding="utf-8")
    new_plasmoid_text, plasmoid_subs = _PLASMOID_VER_RE.subn(rf"\g<1>{new_version}\g<2>", plasmoid_text, count=1)
    if plasmoid_subs != 1:
        print(f"Error: Failed to locate \"Version\" in {PLASMOID_META_FILE}", file=sys.stderr)
        return 1

    VERSION_FILE.write_text(new_ver_text, encoding="utf-8")
    PKGBUILD_FILE.write_text(new_pkg_text, encoding="utf-8")
    METAINFO_FILE.write_text(new_meta_text, encoding="utf-8")
    PLASMOID_META_FILE.write_text(new_plasmoid_text, encoding="utf-8")

    print("Updated files:")
    print(f"  - {VERSION_FILE.relative_to(REPO_ROOT)}")
    print(f"  - {PKGBUILD_FILE.relative_to(REPO_ROOT)}")
    print(f"  - {METAINFO_FILE.relative_to(REPO_ROOT)}")
    print(f"  - {PLASMOID_META_FILE.relative_to(REPO_ROOT)}")

    if args.commit_tag:
        ver_rel = str(VERSION_FILE.relative_to(REPO_ROOT))
        pkg_rel = str(PKGBUILD_FILE.relative_to(REPO_ROOT))
        meta_rel = str(METAINFO_FILE.relative_to(REPO_ROOT))
        plasmoid_rel = str(PLASMOID_META_FILE.relative_to(REPO_ROOT))
        subprocess.run(
            ["git", "add", ver_rel, pkg_rel, meta_rel, plasmoid_rel],
            cwd=REPO_ROOT,
            check=True,
        )
        subprocess.run(
            [
                "git",
                "commit",
                "-m",
                f"Bump version to {tag}",
                "--",
                ver_rel,
                pkg_rel,
                meta_rel,
                plasmoid_rel,
            ],
            cwd=REPO_ROOT,
            check=True,
        )
        subprocess.run(
            ["git", "tag", "-a", tag, "-m", f"OpenJBL {tag}"],
            cwd=REPO_ROOT,
            check=True,
        )
        print(f"Committed and tagged {tag}.")
    else:
        print("\nNext steps to commit and tag:")
        print(
            "  git add openjbl/version.py PKGBUILD "
            "packaging/flatpak/io.github.Arkanista.OpenJBL.metainfo.xml "
            "packaging/plasmoid/io.github.Arkanista.OpenJBL/metadata.json"
        )
        print(f'  git commit -m "Bump version to {tag}"')
        print(f'  git tag -a {tag} -m "OpenJBL {tag}"')

    return 0


if __name__ == "__main__":
    sys.exit(main())
