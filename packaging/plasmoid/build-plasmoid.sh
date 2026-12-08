#!/usr/bin/env bash
set -euo pipefail

OUT_DIR="${1:-dist/plasmoid}"
REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
PLASMOID_DIR="$REPO_ROOT/packaging/plasmoid/io.github.Arkanista.OpenJBL"

cd "$REPO_ROOT"

VERSION="$(python3 -c 'from openjbl.version import __version__; print(__version__)')"
ARCHIVE_NAME="OpenJBL-${VERSION}-plasma6.plasmoid"

mkdir -p "$OUT_DIR"
OUT_PATH="$(cd "$OUT_DIR" && pwd)/$ARCHIVE_NAME"

python3 - "$PLASMOID_DIR" "$REPO_ROOT/assets/openjbl.svg" "$VERSION" "$OUT_PATH" <<'PY'
import json
from pathlib import Path
import stat
import sys
import xml.etree.ElementTree as ET
import zipfile

plasmoid_dir = Path(sys.argv[1])
root_svg = Path(sys.argv[2])
expected_version = sys.argv[3]
out_path = Path(sys.argv[4])

meta_path = plasmoid_dir / "metadata.json"
meta = json.loads(meta_path.read_text(encoding="utf-8"))
actual_version = meta.get("KPlugin", {}).get("Version")
if actual_version != expected_version:
    raise SystemExit(
        f"metadata.json version mismatch: {actual_version!r} != {expected_version!r}"
    )

svg_path = plasmoid_dir / "contents" / "icons" / "openjbl.svg"
if svg_path.read_text(encoding="utf-8") != root_svg.read_text(encoding="utf-8"):
    raise SystemExit("contents/icons/openjbl.svg is out of sync with assets/openjbl.svg")

ET.parse(plasmoid_dir / "contents" / "config" / "main.xml")

required = {
    "metadata.json",
    "contents/config/config.qml",
    "contents/config/main.xml",
    "contents/code/openjbl_plasmoid_helper.py",
    "contents/icons/openjbl.svg",
    "contents/ui/i18n.js",
    "contents/ui/main.qml",
    "contents/ui/CompactRepresentation.qml",
    "contents/ui/FullRepresentation.qml",
    "contents/ui/configGeneral.qml",
}

files: list[Path] = []
for item in sorted(plasmoid_dir.rglob("*")):
    if not item.is_file():
        continue
    if "__pycache__" in item.parts or item.suffix == ".pyc":
        continue
    files.append(item)

rel_names = {p.relative_to(plasmoid_dir).as_posix() for p in files}
missing = sorted(required - rel_names)
if missing:
    raise SystemExit(f"Missing required plasmoid files: {missing}")

if out_path.exists():
    out_path.unlink()

with zipfile.ZipFile(out_path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
    for item in files:
        rel = item.relative_to(plasmoid_dir).as_posix()
        info = zipfile.ZipInfo(rel)
        info.date_time = (2026, 1, 1, 0, 0, 0)
        mode = 0o755 if rel.endswith(".py") else 0o644
        info.external_attr = (stat.S_IFREG | mode) << 16
        zf.writestr(info, item.read_bytes())

print(f"Built {out_path} ({len(files)} files)")
PY

python3 -m py_compile "$PLASMOID_DIR/contents/code/openjbl_plasmoid_helper.py"

if command -v qmllint >/dev/null 2>&1 && [ -d /usr/lib/qt6/qml/org/kde/plasma/plasmoid ]; then
    qmllint "$PLASMOID_DIR/contents/config/config.qml" "$PLASMOID_DIR"/contents/ui/*.qml
fi
