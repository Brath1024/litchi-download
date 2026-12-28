#!/usr/bin/env bash
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$DESKTOP_DIR/.." && pwd)"
OUT_DIR="${LITCHI_INSTALLER_OUT:-$DESKTOP_DIR/dist-macos}"
STAGE_DIR="$OUT_DIR/.stage"
APP_DIR="$STAGE_DIR/Applications/litchi-download.app"
RESOURCES="$APP_DIR/Contents/Resources"

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  echo "macOS arm64 host required for this installer candidate" >&2
  exit 1
fi

version_from() {
  sed -n 's/^version = "\(.*\)"/\1/p' "$1" | head -1
}
CORE_VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$REPO_ROOT/core/pyproject.toml" | head -1)"
INIT_VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO_ROOT/core/src/litchi_download/__init__.py" | head -1)"
TAURI_VERSION="$(sed -n 's/^[[:space:]]*"version": "\(.*\)",/\1/p' "$REPO_ROOT/desktop/src-tauri/tauri.conf.json" | head -1)"
DESKTOP_VERSION="$(version_from "$REPO_ROOT/desktop/Cargo.toml")"
if [[ -z "$CORE_VERSION" || "$CORE_VERSION" != "$INIT_VERSION" || "$CORE_VERSION" != "$TAURI_VERSION" || "$CORE_VERSION" != "$DESKTOP_VERSION" ]]; then
  echo "version mismatch: core=$CORE_VERSION init=$INIT_VERSION tauri=$TAURI_VERSION desktop=$DESKTOP_VERSION" >&2
  exit 1
fi

UV_BIN="${UV_BIN:-$(command -v uv || true)}"
if [[ -z "$UV_BIN" || ! -x "$UV_BIN" ]]; then
  echo "uv is required (https://docs.astral.sh/uv/)" >&2
  exit 1
fi
PYTHON_BIN="${LITCHI_BUNDLED_PYTHON:-$("$UV_BIN" python find 3.12)}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  echo "Python 3.12 interpreter not found: $PYTHON_BIN" >&2
  exit 1
fi
PYTHON_BASE="$("$PYTHON_BIN" -c 'import sys; print(sys.base_prefix)')"
PYTHON_VERSION="$("$PYTHON_BIN" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')"
PYTHON_MM="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info[0]}{sys.version_info[1]}")')"
if [[ "$PYTHON_MM" != "312" ]]; then
  echo "bundled runtime currently requires Python 3.12 (found $PYTHON_VERSION)" >&2
  exit 1
fi
if ! file "$PYTHON_BIN" | grep -q 'arm64'; then
  echo "bundled runtime must be arm64: $PYTHON_BIN" >&2
  exit 1
fi

echo "== build UI and desktop release binaries (v$CORE_VERSION, Python $PYTHON_VERSION)"
rm -rf "$STAGE_DIR"
mkdir -p "$OUT_DIR" "$APP_DIR/Contents/MacOS" "$RESOURCES/licenses"
# shellcheck source=/dev/null
source "$DESKTOP_DIR/scripts/rust-env.sh"
"$DESKTOP_DIR/scripts/build-ui.sh"
(cd "$DESKTOP_DIR" && cargo build --locked --release -p litchi-desktop-shell --bin litchi-desktop --bin webview-headless)
cp "$DESKTOP_DIR/target/release/litchi-desktop" "$APP_DIR/Contents/MacOS/litchi-desktop"
chmod +x "$APP_DIR/Contents/MacOS/litchi-desktop"

echo "== stage bundled Python runtime and pinned core dependencies"
ditto "$PYTHON_BASE" "$RESOURCES/python"
mkdir -p "$RESOURCES/core/src" "$RESOURCES/contracts" "$RESOURCES/site-packages"
cp -R "$REPO_ROOT/core/src/litchi_download" "$RESOURCES/core/src/litchi_download"
cp -R "$REPO_ROOT/core/plugins" "$RESOURCES/core/plugins"
cp "$REPO_ROOT/contracts/openapi.json" "$RESOURCES/contracts/openapi.json"
UV_CACHE_DIR="${UV_CACHE_DIR:-$DESKTOP_DIR/.cache/uv}" "$UV_BIN" pip install \
  --python "$PYTHON_BIN" --target "$RESOURCES/site-packages" --no-deps 'yt-dlp==2026.12.12'
rm -rf "$RESOURCES/site-packages/bin" "$RESOURCES/site-packages/share" "$RESOURCES/site-packages/.lock"
find "$RESOURCES/site-packages" -name '__pycache__' -type d -prune -exec rm -rf {} +

# Drop unused runtime parts (Tk, pip/venv, headers, docs) to keep the installer small.
PYDIR="$RESOURCES/python"
rm -rf "$PYDIR/lib/libpython${PYTHON_MM}.dylib" "$PYDIR/include" "$PYDIR/share" \
  "$PYDIR/lib/pkgconfig" "$PYDIR/lib/tcl9" "$PYDIR/lib/tk9.0" "$PYDIR/lib/tcl9.0" \
  "$PYDIR/lib/itcl4.3.8" "$PYDIR/lib/thread3.0.6" \
  "$PYDIR/lib/python3.12/site-packages" "$PYDIR/lib/python3.12/ensurepip" \
  "$PYDIR/lib/python3.12/idlelib" "$PYDIR/lib/python3.12/tkinter" \
  "$PYDIR/lib/python3.12/turtledemo" "$PYDIR/lib/python3.12/lib2to3" \
  "$PYDIR/lib/python3.12/venv" "$PYDIR/lib/python3.12/config-3.12-darwin"
rm -f "$PYDIR/bin/"2to3* "$PYDIR/bin/"idle* "$PYDIR/bin/"pip* \
  "$PYDIR/bin/"pydoc* "$PYDIR/bin/python3.12-config" \
  "$PYDIR/lib/python3.12/lib-dynload/_tkinter.cpython-312-darwin.so"

echo "== stage licenses and NOTICE"
cp "$REPO_ROOT/LICENSE" "$RESOURCES/licenses/litchi-download-LICENSE.txt"
cp "$REPO_ROOT/NOTICE" "$RESOURCES/licenses/litchi-download-NOTICE.txt"
cp "$PYDIR/lib/python3.12/LICENSE.txt" "$RESOURCES/licenses/CPython-${PYTHON_VERSION}-LICENSE.txt"
YT_DLP_LICENSE="$(find "$RESOURCES/site-packages" -path '*/yt_dlp-*.dist-info/licenses/LICENSE' -print -quit)"
if [[ -z "$YT_DLP_LICENSE" || ! -f "$YT_DLP_LICENSE" ]]; then
  echo "yt-dlp LICENSE not found in installed metadata" >&2
  exit 1
fi
cp "$YT_DLP_LICENSE" "$RESOURCES/licenses/yt-dlp-2026.12.12-UNLICENSE.txt"
cp "$DESKTOP_DIR/Cargo.lock" "$RESOURCES/licenses/Rust-Cargo.lock.txt"
RUST_LICENSE_DIR="$RESOURCES/licenses/rust-dependencies"
mkdir -p "$RUST_LICENSE_DIR"
(cd "$DESKTOP_DIR" && cargo tree --locked --offline -p litchi-desktop-shell \
  --target aarch64-apple-darwin --prefix none --format '{p}|{l}' \
  | sed 's/ (\*)$//' | sort -u) > "$RESOURCES/licenses/Rust-dependencies.txt"
while IFS='|' read -r package_version license; do
  name="${package_version%% *}"
  rest="${package_version#* }"
  version="${rest%% *}"
  version="${version#v}"
  case "$name" in
    litchi-desktop-shell|litchi-desktop-host|litchi-desktop-model) continue ;;
  esac
  crate_dir="$(find "$CARGO_HOME/registry/src" -maxdepth 2 -type d -name "${name}-${version}" -print -quit)"
  if [[ -n "$crate_dir" ]]; then
    dest="$RUST_LICENSE_DIR/${name}-${version}"
    if find "$crate_dir" -maxdepth 1 -type f \( -iname 'LICENSE*' -o -iname 'COPYING*' -o -iname 'NOTICE*' -o -iname 'UNLICENSE*' \) -print -quit | grep -q .; then
      mkdir -p "$dest"
      find "$crate_dir" -maxdepth 1 -type f \( -iname 'LICENSE*' -o -iname 'COPYING*' -o -iname 'NOTICE*' -o -iname 'UNLICENSE*' \) -exec cp {} "$dest/" \;
    fi
  fi
done < "$RESOURCES/licenses/Rust-dependencies.txt"

cat > "$APP_DIR/Contents/Info.plist" <<PLIST
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>CFBundleDevelopmentRegion</key>
  <string>zh_CN</string>
  <key>CFBundleExecutable</key>
  <string>litchi-desktop</string>
  <key>CFBundleIdentifier</key>
  <string>com.brath.litchidownload</string>
  <key>CFBundleName</key>
  <string>litchi-download</string>
  <key>CFBundleDisplayName</key>
  <string>litchi-download</string>
  <key>CFBundlePackageType</key>
  <string>APPL</string>
  <key>CFBundleShortVersionString</key>
  <string>${CORE_VERSION}</string>
  <key>CFBundleVersion</key>
  <string>${CORE_VERSION}</string>
  <key>LSMinimumSystemVersion</key>
  <string>11.0</string>
  <key>NSHighResolutionCapable</key>
  <true/>
  <key>NSPrincipalClass</key>
  <string>NSApplication</string>
</dict>
</plist>
PLIST
plutil -lint "$APP_DIR/Contents/Info.plist" >/dev/null
xattr -cr "$STAGE_DIR" 2>/dev/null || true
find "$STAGE_DIR" -name '.DS_Store' -delete
find "$STAGE_DIR" -name '._*' -delete

PKG_NAME="litchi-download-${CORE_VERSION}-macos-arm64-unsigned-candidate.pkg"
PKG_PATH="$OUT_DIR/$PKG_NAME"
rm -f "$PKG_PATH" "$OUT_DIR/SHA256SUMS.txt"
echo "== build unsigned component package"
pkgbuild \
  --root "$STAGE_DIR" \
  --identifier "com.brath.litchidownload.pkg" \
  --version "$CORE_VERSION" \
  --install-location "/" \
  --ownership recommended \
  "$PKG_PATH"
(cd "$OUT_DIR" && shasum -a 256 "$PKG_NAME" > SHA256SUMS.txt)
echo "== artifact"
ls -lh "$PKG_PATH"
cat "$OUT_DIR/SHA256SUMS.txt"
echo "== signature status (expected: unsigned / ad-hoc only, not for distribution)"
pkgutil --check-signature "$PKG_PATH" 2>&1 || true
