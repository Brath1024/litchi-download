#!/usr/bin/env bash
# Credential-free static bundle check for clean-macOS compatibility and layout.
set -euo pipefail

APP_DIR="${1:?usage: check-macos-bundle.sh <path-to-litchi-download.app> [expected-version]}"
EXPECTED_VERSION="${2:-0.5.3}"
fail() {
  echo "bundle check failed: $*" >&2
  exit 1
}

[[ -d "$APP_DIR" ]] || fail "app bundle not found: $APP_DIR"
PLIST="$APP_DIR/Contents/Info.plist"
BIN="$APP_DIR/Contents/MacOS/litchi-desktop"
RESOURCES="$APP_DIR/Contents/Resources"
[[ -f "$PLIST" ]] || fail "missing Info.plist"
[[ -x "$BIN" ]] || fail "missing executable"
[[ "$(plutil -extract CFBundleShortVersionString raw -o - "$PLIST")" == "$EXPECTED_VERSION" ]] || fail "version mismatch"
[[ "$(plutil -extract CFBundleIdentifier raw -o - "$PLIST")" == "com.brath.litchidownload" ]] || fail "bundle identifier mismatch"
[[ "$(plutil -extract LSMinimumSystemVersion raw -o - "$PLIST")" == "11.0" ]] || fail "LSMinimumSystemVersion must be 11.0"
[[ "$(plutil -extract CFBundleIconFile raw -o - "$PLIST" 2>/dev/null || true)" == "icon.icns" ]] || fail "CFBundleIconFile must be icon.icns"
[[ -s "$RESOURCES/icon.icns" ]] || fail "missing or empty: Contents/Resources/icon.icns"
file "$RESOURCES/icon.icns" | grep -q 'Mac OS X icon' || fail "Contents/Resources/icon.icns is not a valid icns file"

for required in \
  "$RESOURCES/python/bin/python3.12" \
  "$RESOURCES/site-packages/yt_dlp/__init__.py" \
  "$RESOURCES/core/src/litchi_download/__main__.py" \
  "$RESOURCES/core/plugins/litchi_douyin/yt_dlp_plugins/extractor/litchi_douyin.py" \
  "$RESOURCES/contracts/openapi.json" \
  "$RESOURCES/licenses/litchi-download-LICENSE.txt" \
  "$RESOURCES/licenses/litchi-download-NOTICE.txt" \
  "$RESOURCES/licenses/yt-dlp-2026.12.12-UNLICENSE.txt" \
  "$RESOURCES/licenses/CPython-3.12.16-LICENSE.txt" \
  "$RESOURCES/licenses/Rust-dependencies.txt" \
  "$RESOURCES/licenses/Rust-Cargo.lock.txt" \
  "$RESOURCES/licenses/PROVENANCE.md" \
  "$RESOURCES/licenses/SOURCE-OFFERS.md" \
  "$RESOURCES/licenses/python-build-standalone-20261026/python-licenses.rst" \
  "$RESOURCES/licenses/python-build-standalone-20261026/LICENSE.openssl-3.txt" \
  "$RESOURCES/licenses/python-build-standalone-20261026/LICENSE.cpython.txt" \
  "$RESOURCES/licenses/python-build-standalone-20261026/LICENSE.sqlite.txt" \
  "$RESOURCES/licenses/rust-dependencies/selectors-0.41.0/LICENSE-MPL-2.0.txt"; do
  [[ -s "$required" ]] || fail "missing or empty: ${required#"$APP_DIR"/}"
done
while IFS='|' read -r package_version license; do
  name="${package_version%% *}"
  rest="${package_version#* }"
  version="${rest%% *}"
  version="${version#v}"
  case "$name" in
    litchi-desktop-shell|litchi-desktop-host|litchi-desktop-model) continue ;;
  esac
  license_dir="$RESOURCES/licenses/rust-dependencies/${name}-${version}"
  if ! find "$license_dir" -maxdepth 1 -type f -size +0c -print -quit 2>/dev/null | grep -q .; then
    fail "missing bundled license text for Rust dependency ${name} ${version} (${license})"
  fi
done < "$RESOURCES/licenses/Rust-dependencies.txt"
if grep -Eqi '\b(GPL|AGPL|LGPL)-' "$RESOURCES/licenses/Rust-dependencies.txt"; then
  fail "unexpected GPL/AGPL/LGPL identifier in Rust dependency license manifest"
fi
[[ -f "$RESOURCES/python/lib/python3.12/LICENSE.txt" ]] || fail "missing bundled Python LICENSE.txt"
if [[ -f "$RESOURCES/python/lib/libpython3.12.dylib" || -d "$RESOURCES/python/lib/tk9.0" || -f "$RESOURCES/python/lib/libtcl9.0.dylib" ]]; then
  fail "unexpected unpruned Tk/libpython runtime files"
fi
if [[ -d "$RESOURCES/python/lib/python3.12/site-packages" ]]; then
  fail "unexpected bundled Python site-packages (dependency must live in Resources/site-packages)"
fi

MACHO_LIST="$(mktemp "${TMPDIR:-/tmp}/litchi-macho.XXXXXX")"
FILE_LIST="$(mktemp "${TMPDIR:-/tmp}/litchi-files.XXXXXX")"
cleanup() {
  rm -f "$MACHO_LIST" "$FILE_LIST"
}
trap cleanup EXIT
find "$APP_DIR" -type f -print0 > "$FILE_LIST"
while IFS= read -r -d '' file; do
  if file -b "$file" 2>/dev/null | grep -q 'Mach-O'; then
    printf '%s\n' "$file" >> "$MACHO_LIST"
  fi
done < "$FILE_LIST"
macho_count="$(wc -l < "$MACHO_LIST" | tr -d ' ')"
[[ "$macho_count" -ge 1 ]] || fail "no Mach-O files found"

while IFS= read -r file; do
  archs="$(lipo -archs "$file" 2>/dev/null || true)"
  [[ "$archs" == "arm64" ]] || fail "expected thin arm64 Mach-O, got '$archs': ${file#"$APP_DIR"/}"
  minos="$(otool -l "$file" | awk '/LC_BUILD_VERSION/{found=1} found && /minos/{print $2; exit}')"
  if [[ -z "$minos" ]]; then
    minos="$(otool -l "$file" | awk '/LC_VERSION_MIN_MACOSX/{found=1} found && /version/{print $2; exit}')"
  fi
  [[ -n "$minos" ]] || fail "missing minimum macOS version: ${file#"$APP_DIR"/}"
  if ! awk -v v="$minos" 'BEGIN { split(v, p, "."); if ((p[1] * 100 + p[2]) > 1100) exit 1; exit 0 }'; then
    fail "minimum macOS $minos exceeds 11.0: ${file#"$APP_DIR"/}"
  fi
  while IFS= read -r dep; do
    [[ -n "$dep" ]] || continue
    case "$dep" in
      /System/Library/*|/usr/lib/*|/Library/Apple/*|@rpath/*|@executable_path/*|@loader_path/*) ;;
      *) fail "non-system dependency '$dep' in ${file#"$APP_DIR"/}" ;;
    esac
  done < <(otool -L "$file" | tail -n +2 | awk '{print $1}')
done < "$MACHO_LIST"

echo "bundle_check_ok app=$APP_DIR version=$EXPECTED_VERSION macho=$macho_count arch=arm64 minos<=11.0 deps=system-only"
