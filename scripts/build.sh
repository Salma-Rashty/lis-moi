#!/usr/bin/env bash
# Build Lis-moi.app and Lis-moi.dmg in one command:
#   sync deps -> download models -> (tests) -> build app -> ad-hoc sign -> dmg
#
#   ./scripts/build.sh            # full build
#   SKIP_TESTS=1 ./scripts/build.sh
set -euo pipefail

cd "$(dirname "$0")/.."
ROOT="$(pwd)"
APP="dist/Lis-moi.app"
DMG="dist/Lis-moi.dmg"

step() { printf '\n\033[1m==> %s\033[0m\n' "$*"; }

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "This build targets macOS on Apple Silicon (arm64)." >&2
  exit 1
fi
command -v uv >/dev/null || { echo "uv is required: https://docs.astral.sh/uv/" >&2; exit 1; }

step "Python 3.12 and dependencies (uv)"
uv python install 3.12
uv sync --frozen

step "Models"
uv run python scripts/download_models.py

if [[ ! -f src/lis_moi/resources/icon.icns ]]; then
  step "Icon"
  uv run python scripts/make_icon.py
fi

if [[ "${SKIP_TESTS:-0}" != "1" ]]; then
  step "Tests"
  uv run pytest -q
fi

step "PyInstaller"
rm -rf build "$APP"
uv run pyinstaller --noconfirm --clean --log-level WARN Lis-moi.spec

step "Ad-hoc code signature"
# Extended attributes (e.g. quarantine, Finder info) make codesign fail.
xattr -cr "$APP"
codesign --force --deep --sign - "$APP"
codesign --verify --deep --strict "$APP"
echo "signature OK"

step "Disk image"
STAGE="$(mktemp -d)"
trap 'rm -rf "$STAGE"' EXIT
cp -R "$APP" "$STAGE/"
ln -s /Applications "$STAGE/Applications"
rm -f "$DMG"
hdiutil create -quiet -volname "Lis-moi" -srcfolder "$STAGE" -fs HFS+ -format UDZO -ov "$DMG"

step "Done"
du -sh "$APP" "$DMG" | sed "s|$ROOT/||"
