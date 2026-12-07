#!/usr/bin/env bash
set -euo pipefail

REPO_ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
OUT_DIR="${1:-$REPO_ROOT/dist/appimage}"
mkdir -p "$OUT_DIR"
OUT_DIR="$(cd "$OUT_DIR" && pwd)"

VERSION="$(python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); from openjbl.version import __version__; print(__version__)' "$REPO_ROOT")"
ARCH="${ARCH:-x86_64}"
OUT_APPIMAGE="$OUT_DIR/OpenJBL-${VERSION}-${ARCH}.AppImage"

WORK_DIR="$(mktemp -d)"
trap 'rm -rf "$WORK_DIR"' EXIT

echo "==> Creating build virtualenv and installing PyQt6 + PyInstaller..."
python3 -m venv "$WORK_DIR/venv"
"$WORK_DIR/venv/bin/python" -m pip install --upgrade pip wheel
"$WORK_DIR/venv/bin/pip" install PyQt6 pyinstaller
"$WORK_DIR/venv/bin/python" -c "import pkgutil, PyQt6.QtCore, PyQt6.QtGui, PyQt6.QtWidgets, PyQt6.QtSvg; print('PyQt6 OK:', PyQt6.QtCore.PYQT_VERSION_STR)"

echo "==> Bundling OpenJBL with PyInstaller..."
"$WORK_DIR/venv/bin/pyinstaller" \
    --onedir \
    --noconfirm \
    --clean \
    --name openjbl \
    --distpath "$WORK_DIR/pyi-dist" \
    --workpath "$WORK_DIR/pyi-work" \
    --specpath "$WORK_DIR" \
    --add-data "$REPO_ROOT/assets/openjbl.svg:assets" \
    --add-data "$REPO_ROOT/99-openjbl.rules:." \
    --hidden-import pkgutil \
    --hidden-import PyQt6.sip \
    --hidden-import PyQt6.QtSvg \
    --collect-submodules openjbl \
    "$REPO_ROOT/openjbl.py"

if ! find "$WORK_DIR/pyi-dist/openjbl" -path "*/platforms/libq*.so" | grep -q .; then
    echo "Error: Qt6 platform plugins were not bundled by PyInstaller." >&2
    exit 1
fi

echo "==> Assembling AppDir..."
APPDIR="$WORK_DIR/AppDir"
mkdir -p \
    "$APPDIR/usr/lib/openjbl" \
    "$APPDIR/usr/share/applications" \
    "$APPDIR/usr/share/icons/hicolor/scalable/apps"

cp -a "$WORK_DIR/pyi-dist/openjbl/." "$APPDIR/usr/lib/openjbl/"
install -m 644 "$REPO_ROOT/openjbl.desktop" "$APPDIR/openjbl.desktop"
install -m 644 "$REPO_ROOT/openjbl.desktop" "$APPDIR/usr/share/applications/openjbl.desktop"
install -m 644 "$REPO_ROOT/assets/openjbl.svg" "$APPDIR/openjbl.svg"
install -m 644 "$REPO_ROOT/assets/openjbl.svg" "$APPDIR/.DirIcon"
install -m 644 "$REPO_ROOT/assets/openjbl.svg" "$APPDIR/usr/share/icons/hicolor/scalable/apps/openjbl.svg"
install -m 644 "$REPO_ROOT/99-openjbl.rules" "$APPDIR/99-openjbl.rules"

cat <<'EOF' > "$APPDIR/AppRun"
#!/usr/bin/env sh
SELF_DIR="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)"
export APPDIR="$SELF_DIR"
exec "$SELF_DIR/usr/lib/openjbl/openjbl" "$@"
EOF
chmod 755 "$APPDIR/AppRun"

echo "==> Downloading appimagetool (${ARCH})..."
TOOL_BIN="$WORK_DIR/appimagetool-${ARCH}.AppImage"
wget -q -O "$TOOL_BIN" "https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-${ARCH}.AppImage"
chmod +x "$TOOL_BIN"

(
    cd "$WORK_DIR"
    "$TOOL_BIN" --appimage-extract >/dev/null
    ARCH="$ARCH" "$WORK_DIR/squashfs-root/AppRun" "$APPDIR" "$OUT_APPIMAGE"
)

chmod +x "$OUT_APPIMAGE"
echo "==> Smoke-testing $OUT_APPIMAGE (--version and offscreen GUI)..."
"$OUT_APPIMAGE" --appimage-extract-and-run --version
OPENJBL_SELF_TEST=1 QT_QPA_PLATFORM=offscreen "$OUT_APPIMAGE" --appimage-extract-and-run --demo
echo "Built $OUT_APPIMAGE"
