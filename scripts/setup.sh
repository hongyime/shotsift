#!/usr/bin/env bash
# ShotSift one-time setup (Debian/Linux): venv + deps + desktop launcher (SPEC T21).
set -euo pipefail
cd "$(dirname "$0")/.."

PY="${PYTHON:-python3}"
echo "==> creating venv (.venv)"
"$PY" -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
echo "==> installing dependencies"
.venv/bin/python -m pip install -q -r requirements.txt

APPS_DIR="${XDG_DATA_HOME:-$HOME/.local/share}/applications"
mkdir -p "$APPS_DIR"
cat > "$APPS_DIR/shotsift.desktop" <<EOF
[Desktop Entry]
Type=Application
Name=ShotSift
Comment=Local photo culling (reads the SD card in place)
Exec=$(pwd)/.venv/bin/python -m shotsift
Icon=photographs
Terminal=true
Categories=Graphics;Photography;
EOF
echo "==> installed launcher: $APPS_DIR/shotsift.desktop"
echo "Done. Start ShotSift from your app menu, or run: .venv/bin/python -m shotsift"
