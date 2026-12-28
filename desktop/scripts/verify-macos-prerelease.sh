#!/usr/bin/env bash
# Verifies an explicitly labeled unsigned/unnotarized macOS arm64 technical
# preview DMG (or pkg): SHA-256, unsigned/unnotarized label, mounted/unpacked
# app bundle compatibility/licenses, architecture/minos. Does not run
# notarization, bypass Gatekeeper, or claim a signed status.
set -euo pipefail

DESKTOP_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
MEDIA_PATH="${1:?usage: verify-macos-prerelease.sh <dmg|pkg> [SHA256SUMS.txt] [expected-version]}"
SUMS_PATH="${2:-$(dirname "$MEDIA_PATH")/SHA256SUMS.txt}"
EXPECTED_VERSION="${3:-0.5.3}"
MEDIA_PATH="$(cd "$(dirname "$MEDIA_PATH")" && pwd)/$(basename "$MEDIA_PATH")"
SUMS_PATH="$(cd "$(dirname "$SUMS_PATH")" && pwd)/$(basename "$SUMS_PATH")"

fail() {
  echo "prerelease verification failed: $*" >&2
  exit 1
}

[[ -f "$MEDIA_PATH" ]] || fail "media file not found"
[[ -f "$SUMS_PATH" ]] || fail "SHA256SUMS.txt not found"
grep -Fq "  $(basename "$MEDIA_PATH")" "$SUMS_PATH" || fail "SHA256SUMS.txt does not list $(basename "$MEDIA_PATH")"
(
  cd "$(dirname "$MEDIA_PATH")"
  shasum -a 256 -c "$(basename "$SUMS_PATH")" >/dev/null
) || fail "SHA-256 verification failed"

TMP_DIR="$(mktemp -d "${TMPDIR:-/tmp}/litchi-verify-prerelease.XXXXXX")"
MOUNT_DIR=""
cleanup() {
  if [[ -n "$MOUNT_DIR" ]]; then
    hdiutil detach "$MOUNT_DIR" >/dev/null 2>&1 || true
  fi
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

MEDIA_LABEL=""
APP_DIR=""
case "$(basename "$MEDIA_PATH")" in
  *.dmg)
    expected_name="litchi-download-${EXPECTED_VERSION}-macos-arm64-unsigned-unnotarized.dmg"
    [[ "$(basename "$MEDIA_PATH")" == "$expected_name" ]] || fail "unexpected unsigned preview DMG name: $(basename "$MEDIA_PATH")"
    hdiutil verify "$MEDIA_PATH" >/dev/null 2>&1 || fail "hdiutil verify failed for DMG"
    if xcrun stapler validate "$MEDIA_PATH" >/dev/null 2>&1; then
      fail "expected no notarization ticket on unsigned technical preview DMG"
    fi
    MOUNT_DIR="$TMP_DIR/mnt"
    mkdir -p "$MOUNT_DIR"
    hdiutil attach -nobrowse -readonly -mountpoint "$MOUNT_DIR" "$MEDIA_PATH" >/dev/null 2>&1 || fail "hdiutil attach failed"
    APP_DIR="$MOUNT_DIR/litchi-download.app"
    [[ -d "$APP_DIR" ]] || fail "no litchi-download.app found at DMG root"
    MEDIA_LABEL="dmg"
    ;;
  *.pkg)
    expected_name="litchi-download-${EXPECTED_VERSION}-macos-arm64-unsigned-unnotarized.pkg"
    [[ "$(basename "$MEDIA_PATH")" == "$expected_name" ]] || fail "unexpected unsigned preview pkg name: $(basename "$MEDIA_PATH")"
    PKG_SIG="$(pkgutil --check-signature "$MEDIA_PATH" 2>&1 || true)"
    if printf '%s\n' "$PKG_SIG" | grep -q 'Developer ID Installer:'; then
      fail "expected an unsigned technical preview package, but it is Developer ID Installer signed"
    fi
    printf '%s\n' "$PKG_SIG" | grep -q 'Status: no signature' \
      || fail "expected package signature status 'no signature' for unsigned technical preview"
    if xcrun stapler validate "$MEDIA_PATH" >/dev/null 2>&1; then
      fail "expected no notarization ticket on unsigned technical preview package"
    fi
    pkgutil --expand-full "$MEDIA_PATH" "$TMP_DIR/expanded" >/dev/null 2>&1 || fail "pkgutil expand-full failed"
    APP_DIR="$(find "$TMP_DIR/expanded" -type d -name 'litchi-download.app' -print -quit)"
    [[ -n "$APP_DIR" && -d "$APP_DIR" ]] || fail "no litchi-download.app found in package payload"
    MEDIA_LABEL="pkg"
    ;;
  *)
    fail "unsupported media type: $(basename "$MEDIA_PATH")"
    ;;
esac

APP_SIG="$(codesign -dv --verbose=4 "$APP_DIR" 2>&1 || true)"
if printf '%s\n' "$APP_SIG" | grep -q '^Authority='; then
  fail "expected unsigned app bundle, but it has a certificate authority"
fi
printf '%s\n' "$APP_SIG" | grep -q 'Signature=adhoc' \
  || fail "expected linker ad-hoc signed app binary for unsigned technical preview"
if xcrun stapler validate "$APP_DIR" >/dev/null 2>&1; then
  fail "expected no notarization ticket on unsigned technical preview app"
fi
"$DESKTOP_DIR/scripts/check-macos-bundle.sh" "$APP_DIR" "$EXPECTED_VERSION"

license_manifest="$APP_DIR/Contents/Resources/licenses/Rust-dependencies.txt"
[[ -s "$license_manifest" ]] || fail "missing bundled Rust dependency license manifest"
if grep -Eqi '\b(GPL|AGPL|LGPL)-' "$license_manifest"; then
  fail "unexpected GPL/AGPL/LGPL identifier in bundled Rust dependency manifest"
fi

echo "prerelease_verification_ok media=${MEDIA_LABEL} path=$MEDIA_PATH version=$EXPECTED_VERSION sha256_verified=true signed=false notarized=false stapled=false unsigned_unnotarized_label=true bundle_checked=true license_manifest_checked=true"
