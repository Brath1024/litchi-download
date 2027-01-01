#!/usr/bin/env bash
# Builds the macOS arm64 installer. Fail-closed: the default path requires
# Developer ID Application + Developer ID Installer identities and Apple
# notarization configuration; otherwise it exits before emitting any package.
# --stage-only stages/checks the .app for credential-free compatibility tests
# and never creates a .pkg or claims a signature.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
REPO_ROOT="$(cd "$DESKTOP_DIR/.." && pwd)"
OUT_DIR="${LITCHI_INSTALLER_OUT:-$DESKTOP_DIR/dist-macos}"
STAGE_DIR="$OUT_DIR/.stage"
APP_DIR="$STAGE_DIR/Applications/litchi-download.app"
RESOURCES="$APP_DIR/Contents/Resources"

STAGE_ONLY=0
UNSIGNED_PRERELEASE=0
case "${1:-}" in
  --stage-only)
    STAGE_ONLY=1
    shift
    ;;
  --unsigned-prerelease)
    UNSIGNED_PRERELEASE=1
    shift
    ;;
esac
if [[ $# -ne 0 ]]; then
  echo "usage: build-macos-installer.sh [--stage-only|--unsigned-prerelease]" >&2
  exit 2
fi

fail() {
  echo "error: $*" >&2
  exit 1
}

if [[ "$(uname -s)" != "Darwin" || "$(uname -m)" != "arm64" ]]; then
  fail "macOS arm64 host required for this installer"
fi

version_from() {
  sed -n 's/^version = "\(.*\)"/\1/p' "$1" | head -1
}
CORE_VERSION="$(sed -n 's/^version = "\(.*\)"/\1/p' "$REPO_ROOT/core/pyproject.toml" | head -1)"
INIT_VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$REPO_ROOT/core/src/litchi_download/__init__.py" | head -1)"
TAURI_VERSION="$(sed -n 's/^[[:space:]]*"version": "\(.*\)",/\1/p' "$REPO_ROOT/desktop/src-tauri/tauri.conf.json" | head -1)"
DESKTOP_VERSION="$(version_from "$REPO_ROOT/desktop/Cargo.toml")"
if [[ -z "$CORE_VERSION" || "$CORE_VERSION" != "$INIT_VERSION" || "$CORE_VERSION" != "$TAURI_VERSION" || "$CORE_VERSION" != "$DESKTOP_VERSION" ]]; then
  fail "version mismatch: core=$CORE_VERSION init=$INIT_VERSION tauri=$TAURI_VERSION desktop=$DESKTOP_VERSION"
fi

APP_IDENTITY="${LITCHI_DEVELOPER_ID_APPLICATION:-}"
INSTALLER_IDENTITY="${LITCHI_DEVELOPER_ID_INSTALLER:-}"
NOTARY_MODE=""

require_release_prerequisites() {
  [[ -n "$APP_IDENTITY" ]] || fail "LITCHI_DEVELOPER_ID_APPLICATION is not configured; refusing to emit an unsigned installer package"
  [[ -n "$INSTALLER_IDENTITY" ]] || fail "LITCHI_DEVELOPER_ID_INSTALLER is not configured; refusing to emit an unsigned installer package"
  [[ "$APP_IDENTITY" == "Developer ID Application: "* ]] || fail "LITCHI_DEVELOPER_ID_APPLICATION must be a Developer ID Application identity"
  [[ "$INSTALLER_IDENTITY" == "Developer ID Installer: "* ]] || fail "LITCHI_DEVELOPER_ID_INSTALLER must be a Developer ID Installer identity"

  if [[ -n "${LITCHI_NOTARY_KEYCHAIN_PROFILE:-}" ]]; then
    NOTARY_MODE="profile"
  else
    if [[ -z "${LITCHI_NOTARY_KEY_ID:-}" || -z "${LITCHI_NOTARY_ISSUER_ID:-}" || -z "${LITCHI_NOTARY_KEY_PATH:-}" ]]; then
      fail "Apple notarization is not configured (set LITCHI_NOTARY_KEYCHAIN_PROFILE, or LITCHI_NOTARY_KEY_ID + LITCHI_NOTARY_ISSUER_ID + LITCHI_NOTARY_KEY_PATH); refusing to emit an un-notarized installer package"
    fi
    [[ -f "$LITCHI_NOTARY_KEY_PATH" && -r "$LITCHI_NOTARY_KEY_PATH" ]] || fail "LITCHI_NOTARY_KEY_PATH does not point to a readable file"
    NOTARY_MODE="key"
  fi

  local tool
  for tool in codesign productsign pkgutil spctl plutil lipo otool shasum security ditto xcrun; do
    command -v "$tool" >/dev/null 2>&1 || fail "required macOS tool not found: $tool"
  done
  xcrun --find notarytool >/dev/null 2>&1 || fail "xcrun notarytool not found"
  xcrun --find stapler >/dev/null 2>&1 || fail "xcrun stapler not found"

  if ! security find-identity -v 2>/dev/null | grep -Fq "\"$APP_IDENTITY\""; then
    fail "Developer ID Application identity named by LITCHI_DEVELOPER_ID_APPLICATION is not available in the keychain"
  fi
  if ! security find-identity -v 2>/dev/null | grep -Fq "\"$INSTALLER_IDENTITY\""; then
    fail "Developer ID Installer identity named by LITCHI_DEVELOPER_ID_INSTALLER is not available in the keychain"
  fi
  echo "== release signing/notarization prerequisites present (values not printed)"
}

if [[ "$STAGE_ONLY" != "1" && "$UNSIGNED_PRERELEASE" != "1" ]]; then
  require_release_prerequisites
fi
if [[ "$UNSIGNED_PRERELEASE" == "1" ]]; then
  echo "== unsigned technical preview mode: package will be UNSIGNED/UNNOTARIZED; macOS may block it; no Gatekeeper bypass is provided"
fi

UV_BIN="${UV_BIN:-$(command -v uv || true)}"
if [[ -z "$UV_BIN" || ! -x "$UV_BIN" ]]; then
  fail "uv is required (https://docs.astral.sh/uv/)"
fi
PYTHON_BIN="${LITCHI_BUNDLED_PYTHON:-$("$UV_BIN" python find 3.12)}"
if [[ ! -x "$PYTHON_BIN" ]]; then
  fail "Python 3.12 interpreter not found: $PYTHON_BIN"
fi
PYTHON_BASE="$("$PYTHON_BIN" -c 'import sys; print(sys.base_prefix)')"
PYTHON_VERSION="$("$PYTHON_BIN" -c 'import sys; print(".".join(map(str, sys.version_info[:3])))')"
PYTHON_XY="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info[0]}.{sys.version_info[1]}")')"
PYTHON_MM="$("$PYTHON_BIN" -c 'import sys; print(f"{sys.version_info[0]}{sys.version_info[1]}")')"
if [[ "$PYTHON_XY" != "3.12" ]]; then
  fail "bundled runtime currently requires Python 3.12 (found $PYTHON_VERSION)"
fi
if ! file "$PYTHON_BIN" | grep -q 'arm64'; then
  fail "bundled runtime must be arm64: $PYTHON_BIN"
fi

echo "== build UI and desktop release binaries (v$CORE_VERSION, Python $PYTHON_VERSION)"
rm -rf "$STAGE_DIR"
mkdir -p "$OUT_DIR" "$APP_DIR/Contents/MacOS" "$RESOURCES/licenses"
[[ -s "$DESKTOP_DIR/src-tauri/icons/icon.icns" ]] || fail "missing app icon: desktop/src-tauri/icons/icon.icns"
cp "$DESKTOP_DIR/src-tauri/icons/icon.icns" "$RESOURCES/icon.icns"
# shellcheck source=/dev/null
source "$DESKTOP_DIR/scripts/rust-env.sh"
"$DESKTOP_DIR/scripts/build-ui.sh"
(cd "$DESKTOP_DIR" && cargo build --locked --release -p litchi-desktop-shell --bin litchi-desktop --bin webview-headless)
cp "$DESKTOP_DIR/target/release/litchi-desktop" "$APP_DIR/Contents/MacOS/litchi-desktop"
chmod +x "$APP_DIR/Contents/MacOS/litchi-desktop"
install -m 755 "$DESKTOP_DIR/scripts/litchi-mcp" "$APP_DIR/Contents/MacOS/litchi-mcp"
mkdir -p "$RESOURCES/skills/litchi-download"
cp "$REPO_ROOT/skills/litchi-download/SKILL.md" "$RESOURCES/skills/litchi-download/"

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

# Drop unused runtime parts (Tk/Tcl, libpython, pip/venv, headers, docs) to keep the installer small.
PYDIR="$RESOURCES/python"
rm -rf "$PYDIR/lib/libpython${PYTHON_XY}.dylib" "$PYDIR/include" "$PYDIR/share" \
  "$PYDIR/lib/pkgconfig" "$PYDIR/lib/libtcl9.0.dylib" "$PYDIR/lib/libtcl9tk9.0.dylib" \
  "$PYDIR/lib/tcl9" "$PYDIR/lib/tcl9.0" "$PYDIR/lib/tk9.0" \
  "$PYDIR/lib/itcl4.3.8" "$PYDIR/lib/thread3.0.6" \
  "$PYDIR/lib/python${PYTHON_XY}/site-packages" "$PYDIR/lib/python${PYTHON_XY}/ensurepip" \
  "$PYDIR/lib/python${PYTHON_XY}/idlelib" "$PYDIR/lib/python${PYTHON_XY}/tkinter" \
  "$PYDIR/lib/python${PYTHON_XY}/turtledemo" "$PYDIR/lib/python${PYTHON_XY}/lib2to3" \
  "$PYDIR/lib/python${PYTHON_XY}/venv" "$PYDIR/lib/python${PYTHON_XY}/config-${PYTHON_XY}-darwin"
find "$PYDIR/bin" -maxdepth 1 -type f ! -name "python${PYTHON_XY}" -delete
find "$PYDIR/bin" -maxdepth 1 -type l ! -name python ! -name python3 -delete
rm -f "$PYDIR/lib/python${PYTHON_XY}/lib-dynload/"*tkinter*.so

echo "== stage licenses and NOTICE"
cp "$REPO_ROOT/LICENSE" "$RESOURCES/licenses/litchi-download-LICENSE.txt"
cp "$REPO_ROOT/NOTICE" "$RESOURCES/licenses/litchi-download-NOTICE.txt"
cp "$PYDIR/lib/python${PYTHON_XY}/LICENSE.txt" "$RESOURCES/licenses/CPython-${PYTHON_VERSION}-LICENSE.txt"
YT_DLP_LICENSE="$(find "$RESOURCES/site-packages" -path '*/yt_dlp-*.dist-info/licenses/LICENSE' -print -quit)"
if [[ -z "$YT_DLP_LICENSE" || ! -f "$YT_DLP_LICENSE" ]]; then
  fail "yt-dlp LICENSE not found in installed metadata"
fi
cp "$YT_DLP_LICENSE" "$RESOURCES/licenses/yt-dlp-2026.12.12-UNLICENSE.txt"
cp "$DESKTOP_DIR/Cargo.lock" "$RESOURCES/licenses/Rust-Cargo.lock.txt"
CARGO_HOME_EFFECTIVE="${CARGO_HOME:-$HOME/.cargo}"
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
  crate_dir="$(find "$CARGO_HOME_EFFECTIVE/registry/src" -maxdepth 2 -type d -name "${name}-${version}" -print -quit 2>/dev/null || true)"
  if [[ -n "$crate_dir" ]]; then
    dest="$RUST_LICENSE_DIR/${name}-${version}"
    if find "$crate_dir" -maxdepth 1 -type f \( -iname 'LICEN[CS]E*' -o -iname 'COPYING*' -o -iname 'NOTICE*' -o -iname 'UNLICENSE*' \) -print -quit | grep -q .; then
      mkdir -p "$dest"
      find "$crate_dir" -maxdepth 1 -type f \( -iname 'LICEN[CS]E*' -o -iname 'COPYING*' -o -iname 'NOTICE*' -o -iname 'UNLICENSE*' \) -exec cp {} "$dest/" \;
    fi
  fi
done < "$RESOURCES/licenses/Rust-dependencies.txt"

SUPPLEMENTAL_LICENSES="$DESKTOP_DIR/packaging/licenses"
[[ -d "$SUPPLEMENTAL_LICENSES/rust" ]] || fail "missing supplemental Rust license directory: desktop/packaging/licenses/rust"
[[ -s "$SUPPLEMENTAL_LICENSES/PROVENANCE.md" && -s "$SUPPLEMENTAL_LICENSES/SOURCE-OFFERS.md" ]] || fail "missing supplemental license provenance/source-offer documents"
cp -R "$SUPPLEMENTAL_LICENSES/rust/." "$RUST_LICENSE_DIR/"
mkdir -p "$RESOURCES/licenses/python-build-standalone-20261026"
cp "$SUPPLEMENTAL_LICENSES"/cpython-3.12.16-python-build-standalone-20261026/* "$RESOURCES/licenses/python-build-standalone-20261026/"
cp "$SUPPLEMENTAL_LICENSES/PROVENANCE.md" "$SUPPLEMENTAL_LICENSES/SOURCE-OFFERS.md" "$RESOURCES/licenses/"

while IFS='|' read -r package_version license; do
  name="${package_version%% *}"
  rest="${package_version#* }"
  version="${rest%% *}"
  version="${version#v}"
  case "$name" in
    litchi-desktop-shell|litchi-desktop-host|litchi-desktop-model) continue ;;
  esac
  license_dir="$RUST_LICENSE_DIR/${name}-${version}"
  if ! find "$license_dir" -maxdepth 1 -type f -size +0c -print -quit 2>/dev/null | grep -q .; then
    fail "missing license text for Rust dependency ${name} ${version} (${license})"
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
  <key>CFBundleIconFile</key>
  <string>icon.icns</string>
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

echo "== static clean-macOS bundle check (pre-sign)"
"$DESKTOP_DIR/scripts/check-macos-bundle.sh" "$APP_DIR" "$CORE_VERSION"
if [[ "$STAGE_ONLY" == "1" ]]; then
  echo "== stage-only complete: app staged at $APP_DIR; no installer package emitted"
  exit 0
fi

WORK_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-release.XXXXXX")"
cleanup_work() {
  rm -rf "$WORK_DIR"
}
trap cleanup_work EXIT

if [[ "$UNSIGNED_PRERELEASE" == "1" ]]; then
  UNSIGNED_NAME="litchi-download-${CORE_VERSION}-macos-arm64-unsigned-unnotarized.dmg"
  UNSIGNED_TMP="$WORK_DIR/$UNSIGNED_NAME"
  DMG_ROOT="$WORK_DIR/dmgroot"
  mkdir -p "$DMG_ROOT"
  ditto "$APP_DIR" "$DMG_ROOT/litchi-download.app"
  echo "== build unsigned/unnotarized technical preview DMG (no signing, no notarization)"
  # shellcheck source=desktop/scripts/hdiutil-retry.sh
  source "$DESKTOP_DIR/scripts/hdiutil-retry.sh"
  if ! hdiutil_create_with_retry "$UNSIGNED_TMP" "litchi-download ${CORE_VERSION}" "$DMG_ROOT"; then
    fail "hdiutil create failed after bounded retries (validation not relaxed)"
  fi
  FINAL_PATH="$OUT_DIR/$UNSIGNED_NAME"
  rm -f "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt"
  cp "$UNSIGNED_TMP" "$FINAL_PATH"
  (cd "$OUT_DIR" && shasum -a 256 "$UNSIGNED_NAME" > SHA256SUMS.txt)
  if ! "$DESKTOP_DIR/scripts/verify-macos-prerelease.sh" "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt" "$CORE_VERSION"; then
    rm -f "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt"
    exit 1
  fi
  echo "== artifact (UNSIGNED / UNNOTARIZED technical preview DMG; macOS may block it; no Gatekeeper bypass instructions)"
  ls -lh "$FINAL_PATH"
  cat "$OUT_DIR/SHA256SUMS.txt"
  exit 0
fi

echo "== sign nested Mach-O files and app (hardened runtime + trusted timestamp)"
SIGN_FLAGS=(--force --options runtime --timestamp --sign "$APP_IDENTITY")
while IFS= read -r -d '' file; do
  if file -b "$file" 2>/dev/null | grep -q 'Mach-O'; then
    echo "  codesign ${file#"$APP_DIR"/}"
    codesign "${SIGN_FLAGS[@]}" "$file"
  fi
done < <(find "$RESOURCES/python" -type f -print0)
codesign "${SIGN_FLAGS[@]}" "$APP_DIR/Contents/MacOS/litchi-desktop"
codesign --force --options runtime --timestamp --sign "$APP_IDENTITY" "$APP_DIR"
codesign --verify --deep --strict --verbose=2 "$APP_DIR"
CODESIGN_INFO="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1)"
if ! printf '%s\n' "$CODESIGN_INFO" | grep -q '^Authority=Developer ID Application: '; then
  fail "app is not signed with a Developer ID Application certificate"
fi
if printf '%s\n' "$CODESIGN_INFO" | grep -q '^TeamIdentifier=not set$'; then
  fail "app signature has no TeamIdentifier"
fi

notarize() {
  local artifact="$1"
  local label="$2"
  local result="$WORK_DIR/notary-${label}.json"
  local status=""
  if [[ "$NOTARY_MODE" == "profile" ]]; then
    xcrun notarytool submit "$artifact" --keychain-profile "$LITCHI_NOTARY_KEYCHAIN_PROFILE" \
      --wait --output-format json > "$result" 2>/dev/null || true
  else
    xcrun notarytool submit "$artifact" --key "$LITCHI_NOTARY_KEY_PATH" \
      --key-id "$LITCHI_NOTARY_KEY_ID" --issuer "$LITCHI_NOTARY_ISSUER_ID" \
      --wait --output-format json > "$result" 2>/dev/null || true
  fi
  if [[ -s "$result" ]]; then
    status="$("$PYTHON_BIN" -c 'import json,sys; print(json.load(open(sys.argv[1], encoding="utf-8")).get("status", ""))' "$result" 2>/dev/null || true)"
  fi
  if [[ "$status" != "Accepted" ]]; then
    echo "notarization $label not accepted: status=${status:-unknown}" >&2
    return 1
  fi
  echo "  notarization accepted: $label"
}

echo "== notarize and staple app"
ditto -c -k --keepParent "$APP_DIR" "$WORK_DIR/app.zip"
notarize "$WORK_DIR/app.zip" "app"
xcrun stapler staple "$APP_DIR"
xcrun stapler validate "$APP_DIR"
spctl --assess --type execute --verbose=4 "$APP_DIR"

echo "== build, sign, notarize and staple installer package"
UNSIGNED_PKG="$WORK_DIR/component.pkg"
SIGNED_PKG="$WORK_DIR/litchi-download-${CORE_VERSION}-macos-arm64.pkg"
pkgbuild \
  --root "$STAGE_DIR" \
  --identifier "com.brath.litchidownload.pkg" \
  --version "$CORE_VERSION" \
  --install-location "/" \
  --ownership recommended \
  "$UNSIGNED_PKG"
productsign --sign "$INSTALLER_IDENTITY" --timestamp "$UNSIGNED_PKG" "$SIGNED_PKG"
PKG_SIG="$(pkgutil --check-signature "$SIGNED_PKG" 2>&1 || true)"
if ! printf '%s\n' "$PKG_SIG" | grep -q 'Developer ID Installer:'; then
  fail "installer package is not signed with a Developer ID Installer certificate"
fi
notarize "$SIGNED_PKG" "pkg"
xcrun stapler staple "$SIGNED_PKG"
xcrun stapler validate "$SIGNED_PKG"
spctl --assess --type install --verbose=4 "$SIGNED_PKG"

FINAL_NAME="litchi-download-${CORE_VERSION}-macos-arm64.pkg"
FINAL_PATH="$OUT_DIR/$FINAL_NAME"
rm -f "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt"
cp "$SIGNED_PKG" "$FINAL_PATH"
(cd "$OUT_DIR" && shasum -a 256 "$FINAL_NAME" > SHA256SUMS.txt)
if ! "$DESKTOP_DIR/scripts/verify-macos-release.sh" "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt" "$CORE_VERSION"; then
  rm -f "$FINAL_PATH" "$OUT_DIR/SHA256SUMS.txt"
  exit 1
fi
echo "== artifact"
ls -lh "$FINAL_PATH"
cat "$OUT_DIR/SHA256SUMS.txt"
