"""Single source of truth for OpenJBL Semantic Versioning."""

from __future__ import annotations

import functools
import re
import subprocess
from pathlib import Path

VERSION_INFO: tuple[int, int, int] = (0, 5, 0)
__version__: str = ".".join(str(x) for x in VERSION_INFO)

SEMVER_RE = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)$")


def parse_version(version: str) -> tuple[int, int, int]:
    """Parse a strict MAJOR.MINOR.PATCH SemVer string into an integer tuple."""
    match = SEMVER_RE.fullmatch(version.strip())
    if not match:
        raise ValueError(f"Invalid semantic version: {version!r}")
    return int(match.group(1)), int(match.group(2)), int(match.group(3))


def bump_semver(current: str, target: str) -> str:
    """Return the bumped semantic version for 'patch', 'minor', 'major', or an explicit X.Y.Z."""
    major, minor, patch = parse_version(current)
    kind = target.strip().lower()
    if kind == "patch":
        return f"{major}.{minor}.{patch + 1}"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    if kind == "major":
        return f"{major + 1}.0.0"
    parsed = parse_version(target)
    return f"{parsed[0]}.{parsed[1]}.{parsed[2]}"


@functools.lru_cache(maxsize=1)
def get_git_revision(repo_root: Path | None = None) -> str | None:
    """Return 'g<shortsha>' when running from an untagged or dirty git checkout."""
    root = repo_root if repo_root is not None else Path(__file__).resolve().parent.parent
    if not (root / ".git").exists():
        return None

    try:
        desc = subprocess.run(
            ["git", "describe", "--tags", "--exact-match"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
        if desc.returncode == 0 and desc.stdout.strip() == f"v{__version__}":
            status = subprocess.run(
                ["git", "status", "--porcelain", "--untracked-files=no"],
                cwd=root,
                capture_output=True,
                text=True,
                timeout=0.5,
                check=False,
            )
            if status.returncode == 0 and not status.stdout.strip():
                return None

        rev = subprocess.run(
            ["git", "rev-parse", "--short", "HEAD"],
            cwd=root,
            capture_output=True,
            text=True,
            timeout=0.5,
            check=False,
        )
        if rev.returncode == 0:
            sha = rev.stdout.strip()
            if sha:
                return f"g{sha}"
    except (OSError, subprocess.SubprocessError):
        return None

    return None


def get_display_version(include_git: bool = True) -> str:
    """Return user-facing version string such as 'v0.2.0' or 'v0.2.0+g1fc3918'."""
    if not include_git:
        return f"v{__version__}"
    rev = get_git_revision()
    if rev is None:
        return f"v{__version__}"
    return f"v{__version__}+{rev}"
