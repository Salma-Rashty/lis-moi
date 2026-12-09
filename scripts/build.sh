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
# The app targets macOS 26.0 (Tahoe) and later, even when built on a newer macOS.
# Everything compiled here uses that target:
#  - llama-cpp-python, from source: Metal on, generic Apple-Silicon CPU code (M1 and later,
#    not just the build machine);
#  - apple-fm-sdk: its Swift package declares .macOS(.v26); APIs from later SDKs are behind
#    #available checks and weak-linked.
MACOS_TARGET=26.0
export MACOSX_DEPLOYMENT_TARGET=$MACOS_TARGET
export CMAKE_ARGS="-DGGML_METAL=on -DGGML_METAL_EMBED_LIBRARY=on -DGGML_NATIVE=off \
  -DGGML_CPU_ARM_ARCH=armv8.2-a+dotprod+fp16 -DCMAKE_OSX_ARCHITECTURES=arm64 \
  -DCMAKE_OSX_DEPLOYMENT_TARGET=$MACOS_TARGET -DLLAMA_BUILD_TESTS=off -DLLAMA_BUILD_EXAMPLES=off"
uv sync --frozen
# uv reuses a cached build of llama-cpp-python even if the flags changed: rebuild it when its
# libraries were compiled for another macOS version.
LLAMA_LIB="$(uv run python -c 'import llama_cpp, pathlib; print(pathlib.Path(llama_cpp.__file__).parent / "lib")')"
if ! uv run python scripts/check_macos_target.py "$LLAMA_LIB" --exact "$MACOS_TARGET" -q 2>/dev/null; then
  echo "rebuilding llama-cpp-python for macOS $MACOS_TARGET"
  uv sync --frozen --reinstall-package llama-cpp-python --no-cache
  uv run python scripts/check_macos_target.py "$LLAMA_LIB" --exact "$MACOS_TARGET"
fi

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

step "Minimum macOS version of every binary (must be <= $MACOS_TARGET)"
uv run python scripts/check_macos_target.py "$APP" --max "$MACOS_TARGET"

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
# LZMA compression (ULMO, macOS 10.15+) keeps the image under GitHub's 2 GB release limit.
hdiutil create -quiet -volname "Lis-moi" -srcfolder "$STAGE" -fs HFS+ -format ULMO -ov "$DMG"
size=$(stat -f %z "$DMG")
if (( size >= 2000000000 )); then
  echo "WARNING: $DMG is $((size / 1000000)) MB, over the 2 GB GitHub release limit" >&2
fi

step "Done"
du -sh "$APP" "$DMG" | sed "s|$ROOT/||"
